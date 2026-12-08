import pytest

from crimescene.api.django_content_client import (
    ApprovedStoryEvent,
    ContentServiceNotFoundError,
)
from crimescene.api.story_event_conditions import StoryEventConditions
from crimescene.api.story_event_delivery_gate import StoryEventBinding
from crimescene.scenario.investigation_progress import InferenceRule

from test_investigation_http import runtime, perform


@pytest.fixture
def story_runtime(runtime, monkeypatch):
    app, client, repo, sid, settings = runtime

    definitions = (
        ("123", {"E23"}, set(), set()),
        ("125", {"E25"}, set(), set()),
        (
            "023",
            {"E23"},
            {"E21", "E22"},
            {"INF_ACCESS_WINDOW"},
        ),
    )

    bindings = {}
    conditions = {}
    approved = {}

    for suffix, required, alternative, flags in definitions:
        story_id = f"STORY_{suffix}"
        key = f"EVT-CH03-{suffix}"

        bindings[key] = StoryEventBinding(
            source_story_id=story_id,
            event_key=key,
            chapter="CH03",
        )

        conditions[story_id] = StoryEventConditions(
            story_id=story_id,
            chapter="CH03",
            all_evidence=frozenset(required),
            any_evidence=frozenset(alternative),
            required_flags=frozenset(flags),
        )

        approved[key] = ApprovedStoryEvent(
            event_key=key,
            chapter="CH03",
            trigger_type="EVIDENCE_COLLECTED",
            required_evidence_ids=sorted(required),
            title=f"Test {story_id}",
            text="Test narrative",
        )

    app.state.story_event_bindings = bindings
    app.state.story_event_conditions = conditions

    app.state.approved_inference_rules = tuple(
        InferenceRule(
            rule_id=f"LINK-{i:03d}",
            inference_id="INF_ACCESS_WINDOW",
            chapter="CH03",
            evidence_ids=frozenset({eid, "E23"}),
        )
        for i, eid in enumerate(
            ("E21", "E22"), start=1
        )
    )

    def fetch(case_id, event_key):
        assert case_id == "CASE-001"

        if event_key not in approved:
            raise ContentServiceNotFoundError(
                "Story not approved"
            )

        return approved[event_key]

    monkeypatch.setattr(
        app.state.django_content_client,
        "get_approved_story_event",
        fetch,
    )

    return runtime, approved


def pending_keys(runtime):
    _, client, _, sid, _ = runtime

    response = client.get(
        f"/api/games/{sid}/story-events/pending"
    )

    assert response.status_code == 200

    return {
        item["eventKey"]
        for item in response.json()["items"]
    }


def test_investigation_collects_evidence_and_story(story_runtime):
    runtime, _ = story_runtime
    _, _, repo, sid, _ = runtime

    assert pending_keys(runtime) == set()

    response = perform(runtime)

    assert response.status_code == 200, response.text

    state = repo.load_state(sid)

    assert "E23" in state.evidence
    assert state.queued_story_events.count("STORY_123") == 1
    assert "STORY_023" not in state.queued_story_events

    assert pending_keys(runtime) == {
        "EVT-CH03-123",
    }


def test_inference_unlocks_combined_story(story_runtime):
    runtime, _ = story_runtime
    _, client, repo, sid, _ = runtime

    assert perform(runtime).status_code == 200

    def infer():
        state = repo.load_state(sid)

        return client.post(
            f"/api/games/{sid}/inferences",
            json={
                "evidenceIds": ["E21", "E23"],
                "expectedRevision": state.revision,
            },
        )

    response = infer()

    assert response.status_code == 200, response.text
    assert response.json()["accepted"] is True

    state = repo.load_state(sid)

    assert "INF_ACCESS_WINDOW" in state.flags
    assert state.queued_story_events.count("STORY_023") == 1

    assert pending_keys(runtime) == {
        "EVT-CH03-123",
        "EVT-CH03-023",
    }

    assert infer().status_code == 200

    state = repo.load_state(sid)

    assert state.queued_story_events.count("STORY_023") == 1


def test_locked_evidence_does_not_trigger_story(story_runtime):
    runtime, _ = story_runtime
    _, _, repo, sid, _ = runtime

    response = perform(
        runtime,
        "inspect-emergency-door-record",
    )

    assert response.status_code == 403

    state = repo.load_state(sid)

    assert "E25" not in state.evidence
    assert "STORY_125" not in state.queued_story_events
    assert pending_keys(runtime) == set()


def test_sequential_investigation_stories(story_runtime):
    runtime, _ = story_runtime
    _, _, repo, sid, _ = runtime

    assert perform(runtime).status_code == 200

    response = perform(
        runtime,
        "inspect-emergency-door-record",
    )

    assert response.status_code == 200, response.text

    state = repo.load_state(sid)

    assert {"E23", "E25"}.issubset(state.evidence)
    assert state.queued_story_events.count("STORY_123") == 1
    assert state.queued_story_events.count("STORY_125") == 1

    assert pending_keys(runtime) == {
        "EVT-CH03-123",
        "EVT-CH03-125",
    }


def test_unapproved_story_never_blocks_acquisition(story_runtime):
    runtime, approved = story_runtime
    _, _, repo, sid, _ = runtime

    approved.pop("EVT-CH03-123")

    response = perform(runtime)

    assert response.status_code == 200, response.text

    state = repo.load_state(sid)

    assert "E23" in state.evidence
    assert "STORY_123" not in state.queued_story_events
    assert pending_keys(runtime) == set()
