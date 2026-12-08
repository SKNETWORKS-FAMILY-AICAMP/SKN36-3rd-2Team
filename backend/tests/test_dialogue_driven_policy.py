"""Dialogue-first acquisition regression tests."""

import pytest

from crimescene.api.investigation_http import ACTION_CANDIDATES
from crimescene.scenario.dialogue_driven_policy import (
    MODE_FLAG,
    DENIAL_DETAIL,
    build_dialogue_only_actions,
    dialogue_mode_enabled,
    pin_dialogue_mode,
    requires_npc_dialogue,
)
from crimescene.scenario.schemas.game_state import (
    EvidenceState,
    GamePhase,
    GameState,
)

ACTION = "inspect-e15-a"
ACTIONS = frozenset({ACTION})

CONTRACT = {
    "character_id": "C05",
    "chapter": "CH02",
    "evidence_id": "E15",
    "action_flag": "ACT_C05_INTERVIEW_COMPLETED",
    "requires_grounded_reply": True,
    # Synthetic card for isolated policy testing.
    "card_id": "TEST-APPROVED-CARD",
}


def make_state(*, flags=None, evidence=None, initial=False):
    return GameState(
        case_id="CASE-001",
        session_id="dialogue-test-session",
        content_version="case001_1120",
        phase=(
            GamePhase.PROLOGUE
            if initial else GamePhase.INVESTIGATION
        ),
        current_chapter="CH00" if initial else "CH02",
        unlocked_chapters=(
            ["CH00"] if initial
            else ["CH00", "CH01", "CH02"]
        ),
        unlocked_characters=["C01", "C05"],
        evidence=evidence or {},
        flags=flags or [],
        presented={},
        attempts_left=3,
        score=0,
        outcome="ONGOING",
        deep_eligible=False,
        revision=0 if initial else 10,
        disclosed_cards=[],
        document_grants=[],
    )


def candidates(contract=CONTRACT, approved=ACTIONS):
    return build_dialogue_only_actions(
        contracts={"E15-A": contract},
        actions=ACTION_CANDIDATES,
        approved_actions=approved,
    )


def blocked(state, enabled=True, actions=ACTIONS):
    return requires_npc_dialogue(
        state,
        action_id=ACTION,
        evidence_id="E15",
        actions=actions,
        enabled=enabled,
    )


def test_exact_approved_route_selected():
    assert candidates() == ACTIONS


@pytest.mark.parametrize(
    "key,value",
    [
        ("character_id", "C01"),
        ("chapter", "CH03"),
        ("evidence_id", "E16"),
        ("action_flag", "ACT_WRONG"),
        ("requires_grounded_reply", False),
        ("card_id", ""),
        ("card_id", None),
    ],
)
def test_mismatched_contract_not_selected(key, value):
    assert not candidates({**CONTRACT, key: value})


def test_unpublished_action_not_selected():
    assert not candidates(approved=frozenset())


def test_new_session_can_pin_mode():
    state = make_state(initial=True)
    result = pin_dialogue_mode(
        state, enabled=True, actions=ACTIONS
    )
    assert MODE_FLAG in result.flags
    assert result.revision == state.revision


def test_existing_session_not_migrated():
    state = make_state()
    assert pin_dialogue_mode(
        state, enabled=True, actions=ACTIONS
    ) == state


def test_mode_disabled_by_default(monkeypatch):
    monkeypatch.delenv(
        "CRIMESCENE_ENABLE_DIALOGUE_DRIVEN",
        raising=False,
    )
    assert not dialogue_mode_enabled()


def test_mode_enabled_explicitly(monkeypatch):
    monkeypatch.setenv(
        "CRIMESCENE_ENABLE_DIALOGUE_DRIVEN", "true"
    )
    assert dialogue_mode_enabled()


def test_no_contract_does_not_pin_mode():
    state = make_state(initial=True)
    assert pin_dialogue_mode(
        state, enabled=True, actions=frozenset()
    ) == state


def test_direct_acquisition_denied_in_pilot():
    assert blocked(make_state(flags=[MODE_FLAG]))


def test_legacy_session_not_blocked():
    assert not blocked(make_state())


def test_disabled_mode_not_blocked():
    assert not blocked(
        make_state(flags=[MODE_FLAG]), enabled=False
    )


def test_unconfigured_action_not_blocked():
    assert not blocked(
        make_state(flags=[MODE_FLAG]),
        actions=frozenset(),
    )


def test_acquired_evidence_remains_accessible():
    state = make_state(
        flags=[MODE_FLAG],
        evidence={
            "E15": EvidenceState(
                stage="found",
                acquired_by="question",
            ),
        },
    )

    assert not blocked(state)


@pytest.mark.parametrize(
    "eid", ["E17", "E26", "E27", "E29", "E30"]
)
def test_protected_evidence_not_affected(eid):
    assert not requires_npc_dialogue(
        make_state(flags=[MODE_FLAG]),
        action_id=ACTION,
        evidence_id=eid,
        enabled=True,
        actions=ACTIONS,
    )


def test_http_denial_guidance():
    assert "질문" in DENIAL_DETAIL
