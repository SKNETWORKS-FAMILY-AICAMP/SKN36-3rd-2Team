"""Issue #305 - atomic pair presentation security."""

import pytest

from crimescene.scenario.schemas.evidence import EvidenceRule
from crimescene.scenario.schemas.game_state import (
    EvidenceState,
    GamePhase,
    GameState,
)
from crimescene.scenario.schemas.access_policy import AccessPolicy
from crimescene.scenario.policy_evaluator import PolicyEvaluator
from crimescene.trigger.evidence_presentation import (
    record_evidence_pair,
    process_npc_dialogue_event,
)
from crimescene.trigger.npc_trigger import NPCTriggerRule


@pytest.fixture
def state():
    return GameState(
        case_id="CASE-001",
        session_id="pair-presentation-test",
        content_version="case001_1120",
        phase=GamePhase.INVESTIGATION,
        current_chapter="CH01",
        unlocked_chapters=["CH00", "CH01"],
        unlocked_characters=["C01"],
        evidence={
            eid: EvidenceState(stage="found")
            for eid in ("E01", "E02", "E26", "E30")
        },
        flags=[],
        presented={},
        attempts_left=3,
        score=0,
        outcome=None,
        deep_eligible=False,
        revision=0,
        disclosed_cards=[],
        document_grants=[],
    )


@pytest.fixture
def rules():
    return {
        eid: EvidenceRule(
            name=f"Synthetic evidence {eid}",
            score=1,
            holder="C01",
            prerequisites=[],
            presentation=[],
            q=[],
        )
        for eid in ("E01", "E02", "E03", "E26", "E30")
    }


@pytest.fixture
def recipients(rules):
    return {
        eid: frozenset({"C01"})
        for eid in rules
    }


def present(state, rules, recipients, ids=("E01", "E02")):
    return record_evidence_pair(
        state=state,
        active_character_id="C01",
        evidence_ids=ids,
        evidence_rules=rules,
        allowed_recipients=recipients,
    )


def test_pair_success(state, rules, recipients):
    before = state.model_dump(mode="json")

    result = present(state, rules, recipients)

    assert result.created is True
    assert result.state.presented == {
        "C01": ["E01", "E02"]
    }
    assert result.state.revision == 2
    assert state.model_dump(mode="json") == before


@pytest.mark.parametrize(
    "ids",
    [
        (),
        ("E01",),
        ("E01", "E01"),
        ("E01", "E02", "E03"),
    ],
)
def test_invalid_pair_denied(state, rules, recipients, ids):
    with pytest.raises(ValueError):
        present(state, rules, recipients, ids)

    assert state.presented == {}
    assert state.revision == 0


def test_uncollected_second_evidence(state, rules, recipients):
    before = state.model_dump(mode="json")

    with pytest.raises(PermissionError):
        present(state, rules, recipients, ("E01", "E03"))

    assert state.model_dump(mode="json") == before


def test_unauthorized_second_evidence(state, rules, recipients):
    recipients["E02"] = frozenset({"C02"})

    with pytest.raises(PermissionError):
        present(state, rules, recipients)

    assert state.presented == {}
    assert state.revision == 0


@pytest.mark.parametrize("protected", ["E26", "E30"])
def test_protected_evidence_denied(
    state, rules, recipients, protected
):
    with pytest.raises(PermissionError):
        present(
            state, rules, recipients,
            ("E01", protected),
        )

    assert state.presented == {}
    assert state.revision == 0


def test_repeated_pair_is_idempotent(state, rules, recipients):
    first = present(state, rules, recipients)

    second = present(
        first.state,
        rules,
        recipients,
    )

    assert second.created is False
    assert second.state == first.state


def test_existing_single_presentation_preserved(
    state, rules, recipients
):
    state = state.model_copy(update={
        "presented": {"C01": ["E01"]},
        "revision": 1,
    })

    result = present(state, rules, recipients)

    assert result.created is True
    assert result.state.presented == {
        "C01": ["E01", "E02"]
    }
    assert result.state.revision == 2


def test_combination_trigger_requires_both(
    state, rules, recipients
):
    evaluator = PolicyEvaluator({
        "POL-PAIR-TEST": AccessPolicy(
            required_evidence=["E01", "E02"],
            required_presentations=["C01:E01", "C01:E02"],
            required_flags=[],
            required_ending=None,
            required_topics=["audit"],
            required_disclosed_cards=[],
            required_character="C01",
        )
    })

    trigger = NPCTriggerRule(
        trigger_id="TRG-PAIR-TEST",
        character_id="C01",
        policy_id="POL-PAIR-TEST",
        topic="audit",
        phrases=("ledger",),
        grant_flags=("TEST_PAIR_VERIFIED",),
    )

    kwargs = dict(
        state=state,
        active_character_id="C01",
        trigger_rules=[trigger],
        evaluator=evaluator,
        evidence_rules=rules,
        allowed_recipients=recipients,
    )

    single = process_npc_dialogue_event(
        "ledger",
        presented_evidence_id="E01",
        **kwargs,
    )

    assert "TEST_PAIR_VERIFIED" not in single.state.flags

    pair = process_npc_dialogue_event(
        "ledger",
        presented_evidence_ids=("E01", "E02"),
        **kwargs,
    )

    assert "TEST_PAIR_VERIFIED" in pair.state.flags
    assert pair.trigger_ids == ("TRG-PAIR-TEST",)
    assert state.flags == []
    assert state.presented == {}


def test_ambiguous_request_denied(state, rules, recipients):
    with pytest.raises(ValueError):
        process_npc_dialogue_event(
            "ledger",
            state=state,
            active_character_id="C01",
            trigger_rules=[],
            evaluator=PolicyEvaluator({}),
            evidence_rules=rules,
            allowed_recipients=recipients,
            presented_evidence_id="E01",
            presented_evidence_ids=("E01", "E02"),
        )

    assert state.presented == {}
