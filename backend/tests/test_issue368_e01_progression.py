"""Issue #368: approved acquisition and presentation consistency."""

from unittest.mock import Mock

import pytest

import test_expanded_ending_http as ending_fixtures

from crimescene.api.expanded_acquisition_runtime import (
    build_legacy_acquisition_candidate,
)
from crimescene.chat.npc_chat_runtime import NPCChatTurn
from crimescene.chat.npc_rag_service import NPCRAGResources
from crimescene.retriever.npc_output_guard import NPCGroundedReply
from crimescene.retriever.npc_response_gate import FALLBACK_REPLY
from crimescene.scenario.acquisition_policy import (
    AcquisitionPolicy,
    allows_acquisition,
)
from crimescene.scenario.policy_evaluator import PolicyEvaluator
from crimescene.scenario.schemas.game_state import GameState
from crimescene.trigger.case001_dialogue import build_case001_recipients
from crimescene.trigger.evidence_presentation import (
    record_evidence_presentation,
)

runtime = ending_fixtures.runtime


def approved_e04():
    candidate = build_legacy_acquisition_candidate(
        "E04",
        {
            "origin": "case001_v7_1",
            "legacy_rule": {
                "holder": "C04",
                "prerequisites": ["E01"],
                "presentation": ["C04:E01"],
            },
        },
    )

    return AcquisitionPolicy.model_validate(candidate)


def test_no_implicit_recipient_without_release():
    recipients = build_case001_recipients(
        policies={},
        npc_cards=(),
        evidence_rules={"E01": object(), "E04": object()},
    )

    assert "C04" not in recipients.get("E01", ())


def test_approved_e04_grants_only_c04_e01_presentation():
    recipients = build_case001_recipients(
        policies={},
        npc_cards=(),
        evidence_rules={"E01": object(), "E04": object()},
        approved_acquisition_routes={"E04": approved_e04()},
    )

    assert recipients == {"E01": frozenset({"C04"})}


@pytest.mark.parametrize(
    "invalid",
    ["holder", "route", "chapter", "flag", "presentation", "target"],
)
def test_invalid_acquisition_binding_does_not_grant_recipient(invalid):
    contract = approved_e04().model_dump(mode="json")
    route = contract["routes"][0]

    if invalid == "holder":
        route["policy"]["required_character"] = "C03"
    elif invalid == "route":
        route["route_id"] = "UNREVIEWED"
    elif invalid == "chapter":
        route["chapter"] = "CH02"
    elif invalid == "flag":
        route["action_flag"] = "ACT_UNREVIEWED"
    elif invalid == "presentation":
        route["policy"]["required_presentations"] = ["C03:E01"]
    else:
        contract["evidence_id"] = "E05"

    recipients = build_case001_recipients(
        policies={},
        npc_cards=(),
        evidence_rules={"E01": object(), "E04": object()},
        approved_acquisition_routes={
            "E04": AcquisitionPolicy.model_validate(contract),
        },
    )

    assert "C04" not in recipients.get("E01", ())


@pytest.fixture
def progression_runtime(runtime, monkeypatch):
    app, client, repository, sid, rules = runtime

    before = repository.load_state(sid)

    updated = GameState.model_validate({
        **before.model_dump(),
        "current_chapter": "CH01",
        "unlocked_chapters": ["CH00", "CH01"],
        "unlocked_characters": ["C01", "C03", "C04"],
        "evidence": {"E01": {"stage": "found"}},
        "score": rules["E01"].score,
        "revision": before.revision + 1,
    })

    repository.commit_state(
        expected_state=before,
        updated_state=updated,
    )

    resources = Mock(spec=NPCRAGResources)
    resources.npc_cards = []
    resources.evidence_rules = rules
    resources.evaluator = PolicyEvaluator({})

    app.state.dialogue_resources = resources
    app.state.dialogue_policies = {}
    app.state.dialogue_triggers = ()
    app.state.dialogue_flag_config = None
    app.state.approved_acquisition_routes = {
        "E04": approved_e04(),
    }

    def fake_chat(
        question, *, state, session_store, **kwargs
    ):
        npc = session_store.get_active_npc(state)

        context = kwargs["evidence_dialogue"]
        context.validate(state, npc)

        if npc == "C04":
            assert context.comparison_only is False
            assert "E01" in state.presented["C04"]
        else:
            assert context.comparison_only is True

        reply = NPCGroundedReply(
            text=FALLBACK_REPLY,
            source_ids=(),
            grounded=False,
        )

        exchange = session_store.append_verified_exchange(
            state,
            npc,
            user_message=question,
            reply=reply,
        )

        return NPCChatTurn(
            character_id=npc,
            reply=reply,
            exchange=exchange,
            display_text=FALLBACK_REPLY,
        )

    monkeypatch.setattr(
        "crimescene.trigger.case001_dialogue.run_npc_chat",
        fake_chat,
    )

    return runtime


def test_c04_single_e01_authorizes_followup_inspection(
    progression_runtime,
):
    _, client, repository, sid, _ = progression_runtime

    root = f"/api/games/{sid}"

    assert client.post(
        root + "/characters/C04/select"
    ).status_code == 200

    response = client.post(
        root + "/chat",
        json={
            "question": "Please explain this schedule.",
            "presentedEvidenceId": "E01",
        },
    )

    assert response.status_code == 200, response.text

    state = repository.load_state(sid)

    assert state.presented["C04"] == ["E01"]
    assert "E04" not in state.evidence
    assert "ACT_LEGACY_E04_INSPECTED" not in state.flags

    assert any(
        event["type"] == "EVIDENCE_PRESENTED"
        and event.get("evidenceId") == "E01"
        for event in response.json()["game"]["events"]
    )

    # A presentation alone cannot grant the evidence.
    policy = approved_e04()

    assert not allows_acquisition(
        policy, state, active_character_id="C04",
    )

    # The inspection endpoint stages this trusted action flag.
    inspection = GameState.model_validate({
        **state.model_dump(),
        "flags": [
            *state.flags,
            "ACT_LEGACY_E04_INSPECTED",
        ],
    })

    assert allows_acquisition(
        policy, inspection, active_character_id="C04",
    )

    repeated = client.post(
        root + "/chat",
        json={
            "question": "Explain it again.",
            "presentedEvidenceId": "E01",
        },
    )

    assert repeated.status_code == 200, repeated.text

    latest = repository.load_state(sid)

    assert latest.presented["C04"] == ["E01"]
    assert "E04" not in latest.evidence

    history = repository.load_history(sid, "C04")

    assert [turn.user_message for turn in history] == [
        "Please explain this schedule.",
        "Explain it again.",
    ]

    assert not any(
        event["type"] == "EVIDENCE_PRESENTED"
        for event in repeated.json()["game"]["events"]
    )


def test_unrelated_c03_stays_read_only(progression_runtime):
    _, client, repository, sid, _ = progression_runtime

    root = f"/api/games/{sid}"

    assert client.post(
        root + "/characters/C03/select"
    ).status_code == 200

    before = repository.load_state(sid)

    response = client.post(
        root + "/chat",
        json={
            "question": "Please explain this schedule.",
            "presentedEvidenceId": "E01",
        },
    )

    assert response.status_code == 200, response.text

    after = repository.load_state(sid)

    assert after.presented == before.presented
    assert after.evidence == before.evidence
    assert after.flags == before.flags
    assert after.disclosed_cards == before.disclosed_cards

    history = repository.load_history(sid, "C03")

    assert len(history) == 1
    assert history[0].user_message == "Please explain this schedule."


def test_uncollected_evidence_still_denied(progression_runtime):
    _, client, repository, sid, _ = progression_runtime

    root = f"/api/games/{sid}"

    assert client.post(
        root + "/characters/C04/select"
    ).status_code == 200

    before = repository.load_state(sid)

    response = client.post(
        root + "/chat",
        json={
            "question": "Explain this document.",
            "presentedEvidenceId": "E04",
        },
    )

    assert response.status_code == 403
    assert repository.load_state(sid) == before


@pytest.mark.parametrize("eid", ["E26", "E30"])
def test_protected_evidence_presentation_not_relaxed(
    progression_runtime, eid,
):
    _, _, repository, sid, rules = progression_runtime

    before = repository.load_state(sid)

    with pytest.raises(PermissionError):
        record_evidence_presentation(
            state=before,
            active_character_id="C04",
            evidence_id=eid,
            evidence_rules=rules,
            allowed_recipients={
                eid: frozenset({"C04"}),
            },
        )
