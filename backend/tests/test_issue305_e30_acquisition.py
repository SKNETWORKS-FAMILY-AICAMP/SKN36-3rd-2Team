"""Protected testimony acquisition tests."""

import pytest

from crimescene.scenario.e30_acquisition import (
    acquire_protected_testimony,
    SAFETY_FLAG,
)
from crimescene.scenario.e30_contact import (
    CONTACT_REQUEST_FLAG,
    REQUIRED_INFERENCE,
)
from crimescene.scenario.schemas.evidence import EvidenceRule
from crimescene.scenario.schemas.game_state import (
    EvidenceState,
    GamePhase,
    GameState,
)


@pytest.fixture
def rules():
    return {
        eid: EvidenceRule(
            name=f"Synthetic evidence {eid}",
            score=3 if eid == "E30" else 1,
            holder="C08",
            prerequisites=[],
            presentation=[],
            q=[],
        )
        for eid in ("E14", "E16", "E18", "E30")
    }


@pytest.fixture
def state():
    return GameState(
        case_id="CASE-001",
        session_id="protected-acquisition-test",
        content_version="case001_1120",
        phase=GamePhase.INVESTIGATION,
        current_chapter="CH04",
        unlocked_chapters=[
            "CH00", "CH01", "CH02", "CH03", "CH04"
        ],
        unlocked_characters=["C08"],
        evidence={
            eid: EvidenceState(stage="found")
            for eid in ("E14", "E16", "E18")
        },
        flags=[
            CONTACT_REQUEST_FLAG,
            REQUIRED_INFERENCE,
        ],
        presented={"C08": ["E14", "E18"]},
        e30_player_consent=True,
        attempts_left=3,
        score=3,
        outcome=None,
        deep_eligible=False,
        revision=10,
        disclosed_cards=[],
        document_grants=[],
    )


def acquire(state, rules, approval=None, revision=None):
    return acquire_protected_testimony(
        state,
        expected_revision=(
            state.revision if revision is None else revision
        ),
        evidence_rules=rules,
        subject_approval_check=approval,
    )


def test_acquire_after_independent_approval(state, rules):
    result = acquire(state, rules, lambda _: True)

    assert result.created
    assert result.state.evidence["E30"].stage == "found"
    assert result.state.evidence["E30"].acquired_by == "consent"
    assert result.state.score == state.score + 3
    assert result.state.revision == state.revision + 1
    assert SAFETY_FLAG in result.state.flags
    assert result.progress.collected_count == 4
    assert result.progress.score == 6

    # Original state must remain unchanged.
    assert "E30" not in state.evidence
    assert SAFETY_FLAG not in state.flags


@pytest.mark.parametrize(
    "approval",
    [None, False, 1, "true"],
)
def test_subject_approval_required(state, rules, approval):
    with pytest.raises(PermissionError):
        acquire(state, rules, lambda _: approval)

    assert "E30" not in state.evidence


def test_missing_approval_provider(state, rules):
    with pytest.raises(PermissionError):
        acquire(state, rules)


def test_approval_failure_is_fail_closed(state, rules):
    def unavailable(_):
        raise RuntimeError("Synthetic approval failure")

    with pytest.raises(PermissionError):
        acquire(state, rules, unavailable)


def test_player_consent_required(state, rules):
    state = state.model_copy(update={
        "e30_player_consent": False
    })

    with pytest.raises(PermissionError):
        acquire(state, rules, lambda _: True)


def test_contact_request_required(state, rules):
    state = state.model_copy(update={
        "flags": [REQUIRED_INFERENCE]
    })

    with pytest.raises(PermissionError):
        acquire(state, rules, lambda _: True)


def test_prior_inference_required(state, rules):
    state = state.model_copy(update={
        "flags": [CONTACT_REQUEST_FLAG]
    })

    with pytest.raises(PermissionError):
        acquire(state, rules, lambda _: True)


def test_chapter_required(state, rules):
    state = state.model_copy(update={
        "current_chapter": "CH03"
    })

    with pytest.raises(PermissionError):
        acquire(state, rules, lambda _: True)


def test_stale_revision_denied(state, rules):
    with pytest.raises(ValueError):
        acquire(
            state,
            rules,
            lambda _: True,
            revision=state.revision - 1,
        )


def test_incorrect_score_denied(state, rules):
    state = state.model_copy(update={"score": 999})

    with pytest.raises(ValueError):
        acquire(state, rules, lambda _: True)


def test_missing_evidence_rule_denied(state, rules):
    del rules["E30"]

    with pytest.raises(PermissionError):
        acquire(state, rules, lambda _: True)


def test_duplicate_acquisition_idempotent(state, rules):
    first = acquire(state, rules, lambda _: True)

    second = acquire(
        first.state,
        rules,
        lambda _: True,
    )

    assert not second.created
    assert second.state == first.state
    assert second.state.score == 6


def test_revoked_approval_denies_repeated_acquisition(state, rules):
    first = acquire(state, rules, lambda _: True)

    with pytest.raises(PermissionError):
        acquire(first.state, rules, lambda _: False)


def test_acquisition_does_not_grant_deep_ending(state, rules):
    result = acquire(state, rules, lambda _: True)

    assert not result.state.deep_eligible
    assert result.state.ending_code is None

    assert "INF_RESPONSIBILITY_2016" not in result.state.flags

    assert result.state.disclosed_cards == []
    assert result.state.document_grants == []


def test_protected_runtime_read_access(state, rules):
    from crimescene.api.e30_protected_runtime import (
        can_read_protected_testimony,
    )
    from crimescene.scenario.e30_acquisition import (
        acquire_protected_testimony,
    )

    def approved(_state):
        return True

    def unavailable(_state):
        raise RuntimeError("Approval provider unavailable")

    assert not can_read_protected_testimony(state, approved)

    result = acquire_protected_testimony(
        state,
        expected_revision=state.revision,
        evidence_rules=rules,
        subject_approval_check=approved,
    )

    acquired = result.state

    assert can_read_protected_testimony(acquired, approved)

    # Missing, rejected or failed approval must deny access.
    assert not can_read_protected_testimony(acquired)
    assert not can_read_protected_testimony(acquired, lambda _: False)
    assert not can_read_protected_testimony(acquired, lambda _: 1)
    assert not can_read_protected_testimony(acquired, unavailable)

    without_consent = acquired.model_copy(
        update={"e30_player_consent": False}
    )

    assert not can_read_protected_testimony(
        without_consent,
        approved,
    )

    without_safety = acquired.model_copy(
        update={
            "flags": [
                flag for flag in acquired.flags
                if flag != "consent_and_safety_verified"
            ]
        }
    )

    assert not can_read_protected_testimony(
        without_safety,
        approved,
    )
