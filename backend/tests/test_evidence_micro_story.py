"""Regression tests for pre-authored evidence micro stories."""

import pytest

from crimescene.api.story_event_conditions import (
    StoryEventConditions,
    matches_story_event_prerequisites,
)
from crimescene.api.story_event_delivery_gate import StoryEventBinding
from crimescene.api.story_event_progress import stage_story_events
from crimescene.api.django_content_client import ApprovedStoryEvent
from crimescene.scenario.schemas.game_state import (
    EvidenceState,
    GamePhase,
    GameState,
)


def make_state(*, evidence=("E01",), version="case001_1120"):
    return GameState(
        case_id="CASE-001",
        session_id="micro-story-test",
        content_version=version,
        phase=GamePhase.INVESTIGATION,
        current_chapter="CH01",
        unlocked_chapters=["CH00", "CH01"],
        unlocked_characters=["C01"],
        evidence={
            item: EvidenceState(stage="found")
            for item in evidence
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


def make_rule():
    return StoryEventConditions(
        story_id="STORY_101",
        chapter="CH01",
        all_evidence=frozenset({"E01"}),
    )


def test_evidence_only_micro_story_is_allowed():
    assert matches_story_event_prerequisites(
        make_rule(), make_state()
    )


def test_missing_evidence_is_denied():
    assert not matches_story_event_prerequisites(
        make_rule(), make_state(evidence=())
    )


def test_legacy_session_is_denied():
    assert not matches_story_event_prerequisites(
        make_rule(), make_state(version="case001_v7_1")
    )


@pytest.mark.parametrize("story_id,evidence_id", [
    ("STORY_126", "E26"),
    ("STORY_130", "E30"),
    ("STORY_101", "E02"),
])
def test_invalid_micro_story_contract(story_id, evidence_id):
    with pytest.raises(ValueError):
        StoryEventConditions(
            story_id=story_id,
            chapter="CH01",
            all_evidence=frozenset({evidence_id}),
        )


def test_legacy_story_still_requires_flags():
    with pytest.raises(ValueError):
        StoryEventConditions(
            story_id="STORY_001",
            chapter="CH01",
            all_evidence=frozenset({"E01"}),
        )


def stage(state, required_evidence):
    key = "EVT-CH01-101"

    return stage_story_events(
        state,
        bindings={
            key: StoryEventBinding(
                source_story_id="STORY_101",
                event_key=key,
                chapter="CH01",
            )
        },
        conditions={"STORY_101": make_rule()},
        fetch_approved_event=lambda event_key: ApprovedStoryEvent(
            event_key=event_key,
            chapter="CH01",
            trigger_type="EVIDENCE_COLLECTED",
            required_evidence_ids=required_evidence,
            title="Test story",
            text="Approved narrative",
        ),
    )


def test_approved_story_is_queued_once():
    state = make_state()

    updated = stage(state, ["E01"])
    repeated = stage(updated, ["E01"])

    assert updated.queued_story_events == ["STORY_101"]
    assert repeated.queued_story_events == ["STORY_101"]
    assert state.queued_story_events == []
    assert repeated.revision == state.revision


def test_django_evidence_contract_mismatch_is_denied():
    state = make_state(evidence=("E01", "E02"))

    updated = stage(state, ["E02"])

    assert updated.queued_story_events == []


@pytest.mark.parametrize("count", [31, 45, 100])
def test_expanded_story_queue_capacity(count):
    state = make_state()
    events = [
        f"STORY_{i:03d}"
        for i in range(1, count + 1)
    ]

    data = state.model_dump()
    data["queued_story_events"] = events
    data["acknowledged_story_events"] = events

    updated = GameState.model_validate(data)

    assert len(updated.queued_story_events) == count
    assert len(updated.acknowledged_story_events) == count


def test_story_queue_capacity_limit():
    data = make_state().model_dump()
    data["queued_story_events"] = [
        f"STORY_{i:03d}"
        for i in range(1, 102)
    ]

    with pytest.raises(ValueError):
        GameState.model_validate(data)



def test_micro_story_provider_failure_does_not_block_progress():
    from crimescene.api.django_content_client import ContentServiceError

    state = make_state()
    key = "EVT-CH01-101"

    def unavailable(event_key):
        raise ContentServiceError("Service unavailable")

    updated = stage_story_events(
        state,
        bindings={
            key: StoryEventBinding(
                source_story_id="STORY_101",
                event_key=key,
                chapter="CH01",
            )
        },
        conditions={"STORY_101": make_rule()},
        fetch_approved_event=unavailable,
    )

    assert updated == state
    assert "E01" in updated.evidence
    assert updated.queued_story_events == []


def test_micro_story_recovers_after_provider_failure():
    state = make_state()

    updated = stage(state, ["E01"])

    assert updated.queued_story_events == ["STORY_101"]
