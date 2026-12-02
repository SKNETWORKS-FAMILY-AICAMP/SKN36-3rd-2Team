import json

import pytest
from pydantic import ValidationError

from crimescene.scenario.expanded_ending import (
    FINAL_FLAG,
    ExpandedCaseTruth,
    verify_reconstruction,
)
from crimescene.scenario.schemas.game_state import (
    EvidenceState,
    GamePhase,
    GameState,
)


OPTIONS = {
    "motive": ["E01", "E02"],
    "access": ["E03", "E04"],
    "timeline": ["E04", "E05"],
    "coverup": ["E06", "E08"],
}


def truth_payload():
    ids = {
        eid
        for option in OPTIONS.values()
        for eid in option
    }

    return {
        "case_id": "CASE-001",
        "content_version": "case001_1120",
        "access_scope": "ENGINE_ONLY",
        "perpetrator_character_id": "C01",
        "motive": "Synthetic test motive",
        "cause_of_death": "Synthetic test cause",
        "crime_method": "Synthetic test method",
        "crime_event_id": "TEST_EVENT",
        "proof_policy": "four_axes_v2",
        "proof_axes": [
            {
                "axis": axis,
                "evidence_options": [option],
            }
            for axis, option in OPTIONS.items()
        ],
        "proof_sources": {
            eid: {
                "holder": "TEST_HOLDER",
                "acquisition_route": f"TEST_ROUTE_{eid}",
                "source_type": "TEST_DOCUMENT",
            }
            for eid in ids
        },
    }


def make_truth(payload=None):
    return ExpandedCaseTruth.model_validate_json(
        json.dumps(
            payload if payload is not None
            else truth_payload()
        )
    )


def make_state():
    ids = {
        eid
        for option in OPTIONS.values()
        for eid in option
    }

    return GameState(
        case_id="CASE-001",
        session_id="four-axis-test",
        content_version="case001_1120",
        phase=GamePhase.INVESTIGATION,
        current_chapter="CH04",
        unlocked_chapters=[
            "CH00", "CH01", "CH02", "CH03", "CH04"
        ],
        unlocked_characters=["C01"],
        evidence={
            eid: EvidenceState(stage="found")
            for eid in ids
        },
        flags=[],
        presented={},
        attempts_left=3,
        score=0,
        outcome=None,
        deep_eligible=False,
        revision=1,
        disclosed_cards=[],
        document_grants=[],
    )


def test_four_axes_accept_shared_evidence():
    state = make_state()

    updated = verify_reconstruction(
        state,
        selections=OPTIONS,
        truth=make_truth(),
    )

    assert FINAL_FLAG in updated.flags
    assert updated.revision == state.revision + 1
    assert FINAL_FLAG not in state.flags


@pytest.mark.parametrize("missing", list(OPTIONS))
def test_missing_axis_denied(missing):
    state = make_state()

    selections = {
        axis: option
        for axis, option in OPTIONS.items()
        if axis != missing
    }

    updated = verify_reconstruction(
        state,
        selections=selections,
        truth=make_truth(),
    )

    assert updated == state
    assert FINAL_FLAG not in updated.flags


def test_dependent_sources_rejected():
    payload = truth_payload()

    payload["proof_sources"]["E02"] = dict(
        payload["proof_sources"]["E01"]
    )

    with pytest.raises(ValidationError):
        make_truth(payload)


def test_missing_source_rejected():
    payload = truth_payload()

    del payload["proof_sources"]["E01"]

    with pytest.raises(ValidationError):
        make_truth(payload)


def test_wrong_combination_rejected():
    state = make_state()

    selections = {
        **OPTIONS,
        "motive": ["E01", "E03"],
    }

    assert verify_reconstruction(
        state,
        selections=selections,
        truth=make_truth(),
    ) == state


def test_uncollected_evidence_rejected():
    state = make_state()

    state = state.model_copy(update={
        "evidence": {
            eid: item
            for eid, item in state.evidence.items()
            if eid != "E01"
        }
    })

    with pytest.raises(PermissionError):
        verify_reconstruction(
            state,
            selections=OPTIONS,
            truth=make_truth(),
        )


def test_repeated_reconstruction_is_idempotent():
    truth = make_truth()

    updated = verify_reconstruction(
        make_state(),
        selections=OPTIONS,
        truth=truth,
    )

    repeated = verify_reconstruction(
        updated,
        selections=OPTIONS,
        truth=truth,
    )

    assert repeated == updated
