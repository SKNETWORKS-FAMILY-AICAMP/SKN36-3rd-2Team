"""Issue #305 - pair presentation HTTP and transaction tests."""

import sqlite3
from unittest.mock import Mock

import pytest
import test_expanded_ending_http as ending_fixtures
from fastapi.testclient import TestClient
from pydantic import ValidationError
from test_expanded_ending_http import prepare

runtime = ending_fixtures.runtime

import crimescene.agents.npc_agent as agent_module
import crimescene.trigger.case001_dialogue as dialogue_module
from crimescene.api.app import ChatRequest
from crimescene.chat.npc_chat_runtime import NPCChatTurn
from crimescene.chat.npc_rag_service import NPCRAGResources
from crimescene.retriever.npc_output_guard import NPCGroundedReply
from crimescene.retriever.npc_response_gate import FALLBACK_REPLY
from crimescene.scenario.policy_evaluator import PolicyEvaluator
from crimescene.scenario.schemas.game_state import GameState


@pytest.mark.parametrize(
    "payload, expected",
    [
        ({"question": "Compare"}, ()),
        (
            {"question": "Compare", "presentedEvidenceId": "E01"},
            ("E01",),
        ),
        (
            {"question": "Compare", "evidenceIds": ["E01"]},
            ("E01",),
        ),
        (
            {"question": "Compare", "evidenceIds": ["E01", "E02"]},
            ("E01", "E02"),
        ),
    ],
)
def test_valid_http_contract(payload, expected):
    body = ChatRequest.model_validate(payload)

    assert body.normalized_evidence_ids == expected


@pytest.mark.parametrize(
    "fields",
    [
        {"evidenceIds": []},
        {"evidenceIds": ["E01", "E01"]},
        {"evidenceIds": ["E01", "E99"]},
        {"evidenceIds": ["E01", "E02", "E03"]},
        {"evidenceIds": "E01"},
        {
            "presentedEvidenceId": "E01",
            "evidenceIds": ["E02"],
        },
        {"note": "Unattached note"},
        {
            "evidenceIds": ["E01", "E02"],
            "note": "x" * 200,
        },
    ],
)
def test_invalid_http_contract(fields):
    with pytest.raises(ValidationError):
        ChatRequest(
            question="Compare",
            **fields,
        )


def test_note_is_untrusted_dialogue_text():
    body = ChatRequest(
        question="Compare",
        evidenceIds=["E01", "E02"],
        note="Check these records",
    )

    assert body.dialogue_question == (
        "Compare\\nNote: Check these records"
    )


@pytest.mark.parametrize("selected", [
    ("E11",),
    ("E11", "E19"),
])
def test_reported_ch01_e11_e19_comparison(
    runtime, monkeypatch, selected,
):
    app, client, repository, sid, rules = runtime
    before = repository.load_state(sid)
    current = GameState.model_validate({
        **before.model_dump(), "unlocked_characters": list(dict.fromkeys([
            *before.unlocked_characters, "C07",
        ])),
        "current_chapter": "CH01", "unlocked_chapters": ["CH00", "CH01"],
        "evidence": {eid: {"stage": "found"} for eid in ("E01", "E11", "E19")},
        "score": sum(rules[eid].score for eid in ("E01", "E11", "E19")),
        "revision": before.revision + 1,
    })
    repository.commit_state(expected_state=before, updated_state=current)
    resources = Mock(spec=NPCRAGResources)
    resources.npc_cards = []
    resources.evidence_rules = rules
    resources.evaluator = PolicyEvaluator({})
    app.state.dialogue_resources = resources
    app.state.dialogue_policies = {}
    app.state.dialogue_triggers = ()
    app.state.dialogue_flag_config = Mock()
    for module in (agent_module, dialogue_module):
        monkeypatch.setattr(module, "build_case001_recipients", lambda **kw: {})
    seen = []

    def chat(question, *, state, session_store, evidence_dialogue, **kwargs):
        evidence_dialogue.validate(state, "C07")
        assert evidence_dialogue.comparison_only
        assert evidence_dialogue.evidence_ids == selected
        assert state.current_chapter == "CH01"
        assert not state.presented
        seen.append(question)
        reply = NPCGroundedReply(FALLBACK_REPLY, (), False)
        exchange = session_store.append_verified_exchange(
            state, "C07", user_message=question, reply=reply,
        )
        return NPCChatTurn("C07", reply, exchange, FALLBACK_REPLY)

    monkeypatch.setattr(dialogue_module, "run_npc_chat", chat)
    from crimescene.chat.npc_session import NPCSessionStore
    NPCSessionStore(repository=repository).select_npc(current, "C07")
    response = client.post(f"/api/games/{sid}/chat", json={
        "question": "두 자료에 대해 설명해 주세요.", "evidenceIds": list(selected),
    })
    assert response.status_code == 200, response.text
    saved = repository.load_state(sid)
    assert saved.presented == current.presented
    assert saved.flags == current.flags
    assert saved.evidence == current.evidence
    assert saved.disclosed_cards == current.disclosed_cards
    assert seen == ["두 자료에 대해 설명해 주세요."]

    history = repository.load_history(sid, "C07")

    assert len(history) == 1
    assert history[0].user_message == "두 자료에 대해 설명해 주세요."


@pytest.fixture
def pair_runtime(runtime, monkeypatch):
    app, client, repository, sid, rules = runtime

    prepare(runtime)

    resources = Mock(spec=NPCRAGResources)
    resources.npc_cards = []
    resources.evidence_rules = rules
    resources.evaluator = PolicyEvaluator({})

    app.state.dialogue_resources = resources
    app.state.dialogue_policies = {}
    app.state.dialogue_triggers = ()
    app.state.dialogue_flag_config = None

    recipients = {
        "E01": frozenset({"C01"}),
        "E02": frozenset({"C01"}),
    }

    # Replace only the approved recipient source for this fixture.
    # Presentation and transaction authorization remain real.
    monkeypatch.setattr(
        agent_module,
        "build_case001_recipients",
        lambda **kwargs: recipients,
    )

    monkeypatch.setattr(
        dialogue_module,
        "build_case001_recipients",
        lambda **kwargs: recipients,
    )

    calls = []

    def fake_chat(question, *, state, session_store, **kwargs):
        calls.append(question)

        if all(
            "C01" in recipients.get(eid, ())
            for eid in ("E01", "E02")
        ):
            assert set(state.presented["C01"]) == {"E01", "E02"}
        else:
            assert state.presented == {}

            comparison = kwargs["evidence_dialogue"]

            assert comparison.comparison_only is True
            assert comparison.first_presentation is False
            assert set(comparison.evidence_ids) == {"E01", "E02"}

            comparison.validate(state, "C01")

        # Both presentations must still be uncommitted here.
        assert repository.load_state(sid).presented == {} or (
            len(repository.load_history(sid, "C01")) > 0
        )

        reply = NPCGroundedReply(
            text=FALLBACK_REPLY,
            source_ids=(),
            grounded=False,
        )

        exchange = session_store.append_verified_exchange(
            state,
            "C01",
            user_message=question,
            reply=reply,
        )

        return NPCChatTurn(
            character_id="C01",
            reply=reply,
            exchange=exchange,
            display_text=FALLBACK_REPLY,
        )

    monkeypatch.setattr(
        dialogue_module,
        "run_npc_chat",
        fake_chat,
    )

    return app, client, repository, sid, recipients, calls


def submit(client, sid):
    return client.post(
        f"/api/games/{sid}/chat",
        json={
            "question": "Compare these records",
            "evidenceIds": ["E01", "E02"],
            "note": "Check their relationship",
        },
    )


def test_pair_commits_one_dialogue(pair_runtime):
    _, client, repository, sid, _, calls = pair_runtime

    response = submit(client, sid)

    assert response.status_code == 200, response.text

    saved = repository.load_state(sid)

    assert saved.presented["C01"] == ["E01", "E02"]
    assert len(calls) == 1

    from crimescene.api.app import ChatRequest

    expected_question = ChatRequest(
        question="Compare these records",
        evidenceIds=["E01", "E02"],
        note="Check their relationship",
    ).dialogue_question

    assert calls[0] == expected_question

    history = repository.load_history(sid, "C01")

    assert len(history) == 1
    assert history[0].user_message == expected_question

    events = response.json()["game"]["events"]

    assert {
        item["evidenceId"]
        for item in events
        if item["type"] == "EVIDENCE_PRESENTED"
    } == {"E01", "E02"}

    assert repository.load_selection(sid) == (
        "C01",
        saved.revision,
    )


def test_unauthorized_second_rolls_back(pair_runtime):
    _, client, repository, sid, recipients, calls = pair_runtime

    recipients["E02"] = frozenset({"C02"})

    before = repository.load_state(sid)

    response = client.post(
        f"/api/games/{sid}/chat",
        json={"question": "Compare", "evidenceIds": ["E01", "E02"],
              "allowUnrelatedEvidence": False},
    )

    assert response.status_code == 403
    assert repository.load_state(sid) == before
    assert repository.load_history(sid, "C01") == ()
    assert calls == []


def test_uncollected_second_rolls_back(pair_runtime):
    _, client, repository, sid, _, calls = pair_runtime

    original = repository.load_state(sid)

    updated = GameState.model_validate({
        **original.model_dump(),
        "evidence": {
            eid: value
            for eid, value in original.evidence.items()
            if eid != "E02"
        },
        "revision": original.revision + 1,
    })

    repository.commit_state(
        expected_state=original,
        updated_state=updated,
    )

    before = repository.load_state(sid)

    response = submit(client, sid)

    assert response.status_code == 403
    assert repository.load_state(sid) == before
    assert repository.load_history(sid, "C01") == ()
    assert calls == []


def test_sqlite_failure_rolls_back_pair(pair_runtime, tmp_path):
    app, client, repository, sid, _, calls = pair_runtime

    before = repository.load_state(sid)

    with sqlite3.connect(tmp_path / "ending.sqlite3") as db:
        db.execute("""
            CREATE TRIGGER fail_pair_exchange
            BEFORE INSERT ON npc_exchanges
            BEGIN
                SELECT RAISE(ABORT, 'Injected pair failure');
            END
        """)

    with TestClient(
        app,
        cookies=client.cookies,
        raise_server_exceptions=False,
    ) as failing_client:
        response = submit(failing_client, sid)

    assert response.status_code == 500
    assert len(calls) == 1
    assert repository.load_state(sid) == before
    assert repository.load_history(sid, "C01") == ()
    assert repository.load_selection(sid) == (
        "C01",
        before.revision,
    )



@pytest.mark.parametrize("both_unrelated", [False, True])
@pytest.mark.parametrize("configured_flags", [False, True])
def test_unrelated_pair_comparison_without_presentation(
    pair_runtime, both_unrelated, configured_flags
):
    app, client, repository, sid, recipients, calls = pair_runtime
    if configured_flags:
        # A production progression configuration is not a presentation grant.
        app.state.dialogue_flag_config = Mock()

    recipients["E02"] = frozenset({"C02"})

    if both_unrelated:
        recipients["E01"] = frozenset({"C02"})

    response = client.post(
        f"/api/games/{sid}/chat",
        json={
            "question": "Compare these records",
            "evidenceIds": ["E01", "E02"],
        },
    )

    assert response.status_code == 200, response.text
    assert repository.load_state(sid).presented == {}
    assert len(calls) == 1
    # Evidence IDs are carried by EvidenceDialogueContext,
    # not injected into the player's stored question.
    assert calls[0] == "Compare these records"

    history = repository.load_history(sid, "C01")

    assert len(history) == 1
    assert history[0].user_message == "Compare these records"

    assert not any(
        event["type"] == "EVIDENCE_PRESENTED"
        for event in response.json()["game"]["events"]
    )


def test_authorized_pair_with_comparison_option(pair_runtime):
    _, client, repository, sid, _, calls = pair_runtime

    response = client.post(
        f"/api/games/{sid}/chat",
        json={
            "question": "Compare these records",
            "evidenceIds": ["E01", "E02"],
            "allowUnrelatedEvidence": True,
        },
    )

    assert response.status_code == 200, response.text

    assert set(
        repository.load_state(sid).presented["C01"]
    ) == {"E01", "E02"}

    assert len(calls) == 1


def test_comparison_uncollected_evidence_denied(pair_runtime):
    _, client, repository, sid, recipients, calls = pair_runtime

    original = repository.load_state(sid)

    # Explicitly construct an uncollected evidence state.
    updated = GameState.model_validate({
        **original.model_dump(),
        "evidence": {
            eid: value
            for eid, value in original.evidence.items()
            if eid != "E02"
        },
        "revision": original.revision + 1,
    })

    repository.commit_state(
        expected_state=original,
        updated_state=updated,
    )

    before = repository.load_state(sid)
    selection_before = repository.load_selection(sid)

    assert "E02" not in before.evidence
    assert "C01" in recipients["E02"]

    response = client.post(
        f"/api/games/{sid}/chat",
        json={
            "question": "Compare these records",
            "evidenceIds": ["E01", "E02"],
            "allowUnrelatedEvidence": True,
        },
    )

    assert response.status_code == 403, response.text
    assert response.json()["detail"] == "Evidence not collected"
    assert repository.load_state(sid) == before
    assert repository.load_selection(sid) == selection_before
    assert repository.load_history(sid, "C01") == ()
    assert calls == []


@pytest.mark.parametrize("protected", ["E26", "E30"])
def test_comparison_protected_evidence_denied(
    pair_runtime, protected
):
    app, client, repository, sid, recipients, calls = pair_runtime

    rules = app.state.dialogue_resources.evidence_rules
    rules[protected] = rules["E01"].model_copy()

    recipients[protected] = frozenset({"C01"})

    original = repository.load_state(sid)

    updated = GameState.model_validate({
        **original.model_dump(),
        "evidence": {
            **original.evidence,
            protected: {"stage": "found"},
        },
        "revision": original.revision + 1,
    })

    repository.commit_state(
        expected_state=original,
        updated_state=updated,
    )

    before = repository.load_state(sid)

    response = client.post(
        f"/api/games/{sid}/chat",
        json={
            "question": "Compare these records",
            "evidenceIds": ["E01", protected],
            "allowUnrelatedEvidence": True,
        },
    )

    assert response.status_code == 403
    assert repository.load_state(sid) == before
    assert repository.load_history(sid, "C01") == ()
    assert calls == []


@pytest.mark.parametrize(
    "fields",
    [
        {"allowUnrelatedEvidence": True},
        {
            "presentedEvidenceId": "E01",
            "allowUnrelatedEvidence": True,
        },
        {
            "evidenceIds": ["E01"],
            "allowUnrelatedEvidence": True,
        },
        {
            "evidenceIds": ["E01", "E02"],
            "allowUnrelatedEvidence": "true",
        },
    ],
)
def test_comparison_requires_valid_pair(fields):
    with pytest.raises(ValidationError):
        ChatRequest(question="Compare", **fields)
