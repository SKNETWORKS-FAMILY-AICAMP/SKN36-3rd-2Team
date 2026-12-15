"""Regression: E22 speech on E21/E25 pairs without widening disclosure."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import test_expanded_ending_http as ending_fixtures
import crimescene.agents.npc_agent as agent_module
import crimescene.trigger.case001_dialogue as dialogue_module
import crimescene.chat.npc_chat_runtime as chat_runtime

from crimescene.chat.npc_approved_responses import (
    ApprovedResponse, authorized_responses, evidence_response_intent,
    has_reviewed_security_interview, is_security_interview_pair,
)
from crimescene.chat.npc_evidence_dialogue import EvidenceDialogueContext
from crimescene.chat.npc_rag_service import NPCRAGResources
from crimescene.chat.npc_session import NPCSessionStore
from crimescene.scenario.policy_evaluator import PolicyEvaluator
from crimescene.scenario.schemas.access_policy import AccessPolicy
from crimescene.scenario.schemas.game_state import GameState
from crimescene.trigger.npc_stage_rules import PresentationStageRule

runtime = ending_fixtures.runtime
SOURCE = "PUBLIC-TRG-1120-069-E22"
# Synthetic fixture only: production dialogue is loaded from the reviewed release.
SPEECH = "Synthetic approved security interview response."


def approved_speech():
    return ApprovedResponse(
        source_id=SOURCE, card_id="K-C04-02", character_id="C04",
        intent="E22_ACK", text=SPEECH,
        policy=AccessPolicy(
            required_character="C04", required_npc_stage=3,
            required_evidence=["E22"], required_presentations=["C04:E22"],
            required_flags=[], required_ending=None, required_topics=[],
            required_disclosed_cards=[],
        ),
        chapters=("CH01", "CH02", "CH03", "CH04"), max_stage=3,
        mandatory=True,
    )


@pytest.fixture
def security_runtime(runtime, monkeypatch):
    app, client, repository, sid, rules = runtime
    before = repository.load_state(sid)
    state = GameState.model_validate({
        **before.model_dump(),
        "current_chapter": "CH03",
        "unlocked_chapters": ["CH00", "CH01", "CH02", "CH03"],
        "unlocked_characters": list(dict.fromkeys([*before.unlocked_characters, "C04"])),
        "evidence": {eid: {"stage": "found"} for eid in ("E21", "E22", "E25")},
        "score": sum(rules[eid].score for eid in ("E21", "E22", "E25")),
        "presented": {}, "npc_stages": {"C04": 1},
        "revision": before.revision + 1,
    })
    repository.commit_state(expected_state=before, updated_state=state)
    resources = Mock(spec=NPCRAGResources)
    resources.npc_cards = []
    resources.evidence_rules = rules
    resources.evaluator = PolicyEvaluator({})
    resources.approved_responses = (approved_speech(),)
    app.state.dialogue_resources = resources
    app.state.dialogue_policies = {}
    app.state.dialogue_triggers = ()
    app.state.dialogue_flag_config = None
    app.state.presentation_stage_rules = (PresentationStageRule(
        source_id="TRG-1120-069", source_sha256="a" * 64,
        character_id="C04", target_stage=3, evidence_ids=frozenset({"E22"}),
    ),)
    monkeypatch.setenv("CRIMESCENE_NPC_DISPLAY_SIGNING_KEY", "a" * 64)
    prepare = Mock(side_effect=AssertionError("Approved E22 speech must not use RAG"))
    monkeypatch.setattr(chat_runtime, "prepare_npc_chat_rag", prepare)
    NPCSessionStore(repository=repository).select_npc(state, "C04")
    return app, client, repository, sid, state, prepare


@pytest.mark.parametrize("ids", [("E22", "E21"), ("E21", "E22"), ("E22", "E25"), ("E25", "E22")])
def test_mixed_pair_applies_only_approved_e22(security_runtime, ids):
    app, client, repository, sid, before, prepare = security_runtime
    # Real recipient construction authorizes E22 via its reviewed stage rule.
    result = client.post(f"/api/games/{sid}/chat", json={
        "question": "Who ordered it?", "evidenceIds": list(ids),
        "allowUnrelatedEvidence": True,
    })
    assert result.status_code == 200, result.text
    assert result.json()["display_text"] == SPEECH
    saved = repository.load_state(sid)
    assert saved.npc_stages["C04"] == 3
    assert saved.presented["C04"] == ["E22"]
    assert saved.evidence == before.evidence
    history = repository.load_history(sid, "C04")
    assert len(history) == 1
    assert history[0].source_ids == (SOURCE,)
    assert "K-C04-02" not in saved.disclosed_cards
    prepare.assert_not_called()
    # Re-presentation is idempotent for stage and evidence.
    again = client.post(f"/api/games/{sid}/chat", json={
        "question": "Who ordered it?", "evidenceIds": list(ids),
        "allowUnrelatedEvidence": True,
    })
    assert again.status_code == 200, again.text
    assert again.json()["display_text"] == SPEECH
    assert repository.load_state(sid).presented["C04"] == ["E22"]
    assert repository.load_state(sid).npc_stages["C04"] == 3


@pytest.mark.parametrize("other", ["E21", "E25"])
def test_both_authorized_pair_prefers_e22_speech(security_runtime, monkeypatch, other):
    _, client, repository, sid, _, prepare = security_runtime
    recipients = {eid: frozenset({"C04"}) for eid in ("E22", other)}
    for module in (agent_module, dialogue_module):
        monkeypatch.setattr(module, "build_case001_recipients", lambda **kw: recipients)
    result = client.post(f"/api/games/{sid}/chat", json={
        "question": "Who ordered it?", "evidenceIds": [other, "E22"],
        "allowUnrelatedEvidence": False,
    })
    assert result.status_code == 200, result.text
    assert result.json()["display_text"] == SPEECH
    saved = repository.load_state(sid)
    assert set(saved.presented["C04"]) == {other, "E22"}
    assert saved.npc_stages["C04"] == 3
    prepare.assert_not_called()


def test_mixed_strict_mode_still_denies(security_runtime):
    _, client, repository, sid, before, prepare = security_runtime
    result = client.post(f"/api/games/{sid}/chat", json={
        "question": "Who ordered it?", "evidenceIds": ["E22", "E25"],
        "allowUnrelatedEvidence": False,
    })
    assert result.status_code == 403
    assert repository.load_state(sid) == before
    assert repository.load_history(sid, "C04") == ()
    prepare.assert_not_called()


@pytest.mark.parametrize("other", ["E23", "E26", "E30"])
def test_uncollected_or_protected_companion_denied(security_runtime, other):
    _, client, repository, sid, before, prepare = security_runtime
    result = client.post(f"/api/games/{sid}/chat", json={
        "question": "Who ordered it?", "evidenceIds": ["E22", other],
        "allowUnrelatedEvidence": True,
    })
    assert result.status_code == 403
    assert repository.load_state(sid) == before
    prepare.assert_not_called()


def test_comparison_is_not_an_implicit_presentation():
    context = EvidenceDialogueContext(
        session_id="test", character_id="C04", evidence_id="E22",
        secondary_evidence_id="E25", revision=0, first_presentation=False,
        comparison_only=True,
    )
    assert evidence_response_intent(context, (approved_speech(),)) is None


def test_scope_and_approval_are_exact():
    assert has_reviewed_security_interview((approved_speech(),))
    assert not has_reviewed_security_interview(())
    assert not has_reviewed_security_interview((approved_speech(), approved_speech()))
    assert not is_security_interview_pair("C03", ("E22", "E25"))
    assert not is_security_interview_pair("C04", ("E22", "E26"))
    assert not is_security_interview_pair("C04", ("E21", "E25"))
