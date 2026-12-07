"""Protected testimony contact prerequisite tests."""

import pytest

from crimescene.scenario.e30_contact import (
    CONTACT_REQUEST_FLAG,
    REQUIRED_INFERENCE,
    record_contact_request,
)
from crimescene.api.e30_consent_service import (
    e30_consent_available,
    grant_e30_player_consent,
)
from crimescene.scenario.schemas.game_state import (
    GameState,
    GamePhase,
    EvidenceState,
)


@pytest.fixture
def state():
    return GameState(
        case_id="CASE-001",
        session_id="test-protected-contact",
        content_version="case001_1120",
        phase=GamePhase.INVESTIGATION,
        current_chapter="CH04",
        unlocked_chapters=[
            "CH00", "CH01", "CH02", "CH03", "CH04"
        ],
        unlocked_characters=["C01", "C08"],
        evidence={
            eid: EvidenceState(stage="found")
            for eid in ("E14", "E16", "E18")
        },
        flags=[REQUIRED_INFERENCE],
        presented={"C08": ["E14", "E18"]},
        attempts_left=3,
        score=0,
        outcome=None,
        deep_eligible=False,
        revision=10,
        disclosed_cards=[],
        document_grants=[],
    )


def request_contact(state, npc="C08", ids=("E14", "E18")):
    return record_contact_request(
        state,
        active_character_id=npc,
        presented_evidence_ids=ids,
    )


def test_same_turn_pair_records_request(state):
    updated = request_contact(state)

    assert CONTACT_REQUEST_FLAG in updated.flags
    assert updated.revision == state.revision + 1
    assert CONTACT_REQUEST_FLAG not in state.flags

    assert "E30" not in updated.evidence
    assert not updated.e30_player_consent
    assert "consent_and_safety_verified" not in updated.flags


@pytest.mark.parametrize(
    "ids",
    [
        (),
        ("E14",),
        ("E18",),
        ("E14", "E14"),
        ("E14", "E16"),
        ("E14", "E16", "E18"),
    ],
)
def test_invalid_same_turn_pair_denied(state, ids):
    assert request_contact(state, ids=ids) == state


def test_reverse_order_accepted(state):
    updated = request_contact(
        state,
        ids=("E18", "E14"),
    )

    assert CONTACT_REQUEST_FLAG in updated.flags


def test_wrong_npc_denied(state):
    assert request_contact(
        state,
        npc="C01",
    ) == state


def test_previous_separate_presentations_denied(state):
    assert request_contact(
        state, ids=("E14",)
    ) == state

    assert request_contact(
        state, ids=("E18",)
    ) == state

    assert not e30_consent_available(
        state,
        lambda _: True,
    )


def test_prior_inference_required(state):
    state = state.model_copy(update={"flags": []})

    assert request_contact(state) == state


def test_chapter_required(state):
    state = state.model_copy(update={
        "current_chapter": "CH02"
    })

    assert request_contact(state) == state


def test_evidence_required(state):
    state = state.model_copy(update={
        "evidence": {
            "E14": EvidenceState(stage="found"),
            "E18": EvidenceState(stage="found"),
        }
    })

    assert request_contact(state) == state


def test_verified_presentation_required(state):
    state = state.model_copy(update={
        "presented": {"C08": ["E14"]}
    })

    assert request_contact(state) == state


def test_request_idempotent(state):
    updated = request_contact(state)

    assert request_contact(updated) == updated


def test_independent_approval_required(state):
    updated = request_contact(state)

    assert not e30_consent_available(updated)
    assert not e30_consent_available(updated, lambda _: False)
    assert e30_consent_available(updated, lambda _: True)


def test_player_consent_does_not_grant_subject_consent(state):
    updated = request_contact(state)

    consented = grant_e30_player_consent(
        updated,
        expected_revision=updated.revision,
        consent=True,
        approval_check=lambda _: True,
    )

    assert consented.e30_player_consent is True
    assert "E30" not in consented.evidence
    assert "consent_and_safety_verified" not in consented.flags
    assert consented.disclosed_cards == []
    assert consented.document_grants == []



def test_approved_contact_route(state):
    from crimescene.scenario.e30_contact import (
        approve_contact_route,
        contact_pair_recipients,
    )

    ids = ("E14", "E18")

    approved = approve_contact_route(
        state,
        character_id="C08",
        evidence_ids=ids,
        approval_check=lambda _: True,
    )

    original = {}

    result = contact_pair_recipients(
        state,
        character_id="C08",
        evidence_ids=ids,
        recipients=original,
        approved=approved,
    )

    assert approved is True
    assert result == {
        "E14": frozenset({"C08"}),
        "E18": frozenset({"C08"}),
    }

    assert original == {}
    assert "E30" not in result
    assert "E30" not in state.evidence
    assert "K-C08-08" not in state.disclosed_cards


@pytest.mark.parametrize(
    "npc, ids",
    [
        ("C01", ("E14", "E18")),
        ("C08", ("E14",)),
        ("C08", ("E18",)),
        ("C08", ("E14", "E19")),
        ("C08", ("E14", "E30")),
    ],
)
def test_contact_permission_cannot_be_reused(
    state, npc, ids,
):
    from crimescene.scenario.e30_contact import (
        approve_contact_route,
        contact_pair_recipients,
    )

    assert not approve_contact_route(
        state,
        character_id=npc,
        evidence_ids=ids,
        approval_check=lambda _: True,
    )

    assert contact_pair_recipients(
        state,
        character_id=npc,
        evidence_ids=ids,
        recipients={},
        approved=True,
    ) == {}


@pytest.mark.parametrize(
    "approval",
    [None, False, 1, "true"],
)
def test_contact_requires_explicit_approval(state, approval):
    from crimescene.scenario.e30_contact import (
        approve_contact_route,
    )

    assert not approve_contact_route(
        state,
        character_id="C08",
        evidence_ids=("E14", "E18"),
        approval_check=lambda _: approval,
    )


def test_contact_approval_failure(state):
    from crimescene.scenario.e30_contact import (
        approve_contact_route,
    )

    def unavailable(_):
        raise RuntimeError("Approval unavailable")

    assert not approve_contact_route(
        state,
        character_id="C08",
        evidence_ids=("E14", "E18"),
        approval_check=unavailable,
    )


def test_contact_approval_does_not_bypass_inference(state):
    from crimescene.scenario.e30_contact import (
        contact_pair_recipients,
    )

    incomplete = state.model_copy(update={"flags": []})

    assert contact_pair_recipients(
        incomplete,
        character_id="C08",
        evidence_ids=("E14", "E18"),
        recipients={},
        approved=True,
    ) == {}


from test_expanded_ending_http import (
    runtime,
    prepare_e30_contact,
)


@pytest.mark.parametrize("approved", [True, False])
@pytest.mark.parametrize("release", ["v0.20.0", "v0.21.0"])
@pytest.mark.parametrize("missing", [None, "CH04", "E14", "E16", "E18", "inference"])
def test_contact_route_http(runtime, monkeypatch, approved, release, missing):
    from unittest.mock import Mock

    import crimescene.agents.npc_agent as agent_module
    import crimescene.trigger.case001_dialogue as dialogue_module

    from crimescene.chat.npc_chat_runtime import NPCChatTurn
    from crimescene.chat.npc_rag_service import NPCRAGResources
    from crimescene.retriever.npc_output_guard import NPCGroundedReply
    from crimescene.retriever.npc_response_gate import FALLBACK_REPLY
    from crimescene.scenario.policy_evaluator import PolicyEvaluator

    app, client, repository, sid, rules = runtime
    app.state.investigation_release_version = release

    prepare_e30_contact(runtime, contact=False)

    before = repository.load_state(sid)

    ready_data = {
        **before.model_dump(),
        "presented": {},
        "revision": before.revision + 1,
    }
    if missing == "CH04":
        ready_data["current_chapter"] = "CH02"
    elif missing in {"E14", "E16", "E18"}:
        ready_data["evidence"].pop(missing)
    elif missing == "inference":
        ready_data["flags"].remove(REQUIRED_INFERENCE)
    ready = GameState.model_validate(ready_data)

    repository.commit_state(
        expected_state=before,
        updated_state=ready,
    )

    repository.save_selection(
        sid, "C08", ready.revision
    )

    resources = Mock(spec=NPCRAGResources)
    resources.npc_cards = []
    resources.evidence_rules = rules
    resources.evaluator = PolicyEvaluator({})

    app.state.dialogue_resources = resources
    app.state.dialogue_policies = {}
    app.state.dialogue_triggers = ()
    app.state.dialogue_flag_config = None
    app.state.e30_approval_check = lambda _: approved

    # Ordinary presentation permissions are absent.
    monkeypatch.setattr(
        agent_module,
        "build_case001_recipients",
        lambda **kwargs: {},
    )

    monkeypatch.setattr(
        dialogue_module,
        "build_case001_recipients",
        lambda **kwargs: {},
    )

    calls = []

    def fake_chat(question, *, state, session_store, **kwargs):
        calls.append(question)

        assert set(state.presented["C08"]) == {"E14", "E18"}
        assert repository.load_state(sid) == ready

        reply = NPCGroundedReply(
            text=FALLBACK_REPLY,
            source_ids=(),
            grounded=False,
        )

        exchange = session_store.append_verified_exchange(
            state,
            "C08",
            user_message=question,
            reply=reply,
        )

        return NPCChatTurn(
            character_id="C08",
            reply=reply,
            exchange=exchange,
            display_text=FALLBACK_REPLY,
        )

    monkeypatch.setattr(
        dialogue_module,
        "run_npc_chat",
        fake_chat,
    )

    response = client.post(
        f"/api/games/{sid}/chat",
        json={
            "question": "Please compare these records.",
            "evidenceIds": ["E14", "E18"],
        },
    )

    saved = repository.load_state(sid)

    if approved and missing is None:
        assert response.status_code == 200, response.text
        assert len(calls) == 1

        assert CONTACT_REQUEST_FLAG in saved.flags
        assert saved.presented["C08"] == ["E14", "E18"]

        assert response.json()["game"]["e30ConsentAvailable"] is True

        assert len(
            repository.load_history(sid, "C08")
        ) == 1
    else:
        assert response.status_code == 403
        assert saved == ready
        assert not calls
        assert repository.load_history(sid, "C08") == ()

    assert "E30" not in saved.evidence
    assert not saved.e30_player_consent
    assert "consent_and_safety_verified" not in saved.flags
    assert "K-C08-08" not in saved.disclosed_cards
