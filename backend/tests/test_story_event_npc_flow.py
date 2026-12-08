import httpx

import pytest

from crimescene.api.django_content_client import (
    ApprovedStoryEvent,
    DjangoContentClient,
    ContentServiceNotFoundError,
    ContentServiceError,
)
from crimescene.api.story_event_conditions import StoryEventConditions
from crimescene.api.story_event_delivery_gate import StoryEventBinding
from crimescene.scenario.schemas.game_state import GameState

from test_expanded_ending_http import runtime
from test_final_npc_acquisition_events import (
    acquisition_runtime,
    submit,
)


KEY = "EVT-CH02-112"
SID = "STORY_112"


@pytest.fixture
def npc_story_runtime(acquisition_runtime):
    app, client, repo, sid, rules = acquisition_runtime

    before = repo.load_state(sid)

    updated = GameState.model_validate({
        **before.model_dump(mode="python"),
        "current_chapter": "CH02",
        "unlocked_chapters": [
            "CH00", "CH01", "CH02",
        ],
        "revision": before.revision + 1,
    })

    repo.commit_state(
        expected_state=before,
        updated_state=updated,
    )

    selected = client.post(
        f"/api/games/{sid}/characters/C01/select"
    )

    assert selected.status_code == 200, selected.text

    app.state.story_event_bindings = {
        KEY: StoryEventBinding(
            source_story_id=SID,
            event_key=KEY,
            chapter="CH02",
        ),
    }

    app.state.story_event_conditions = {
        SID: StoryEventConditions(
            story_id=SID,
            chapter="CH02",
            all_evidence=frozenset({"E12"}),
        ),
    }

    def approved(case_id, event_key):
        assert case_id == "CASE-001"
        assert event_key == KEY

        return ApprovedStoryEvent(
            event_key=KEY,
            chapter="CH02",
            trigger_type="EVIDENCE_COLLECTED",
            required_evidence_ids=["E12"],
            title="Test NPC story",
            text="Test evidence narrative",
        )

    def handler(request):
        assert request.url.path == (
            f"/api/content/internal/cases/CASE-001/events/{KEY}/"
        )

        event = approved("CASE-001", KEY)

        return httpx.Response(
            200,
            json=event.model_dump(mode="json"),
        )

    with DjangoContentClient(
        base_url="http://127.0.0.1:18004",
        token="x" * 40,
        transport=httpx.MockTransport(handler),
    ) as django_client:
        app.state.django_content_client = django_client

        yield app, client, repo, sid


def test_npc_acquisition_queues_story(npc_story_runtime):
    _, client, repo, sid = npc_story_runtime

    assert "E12" not in repo.load_state(sid).evidence

    response = submit(client, sid)
    assert response.status_code == 200, response.text

    state = repo.load_state(sid)

    assert "E12" in state.evidence
    assert state.queued_story_events.count(SID) == 1

    pending = client.get(
        f"/api/games/{sid}/story-events/pending"
    )

    assert pending.status_code == 200
    assert KEY in {
        row["eventKey"]
        for row in pending.json()["items"]
    }


def test_repeated_npc_question_no_duplicate_story(
    npc_story_runtime,
):
    _, client, repo, sid = npc_story_runtime

    assert submit(client, sid).status_code == 200

    before = repo.load_state(sid)

    assert submit(client, sid).status_code == 200

    after = repo.load_state(sid)

    assert after.queued_story_events.count(SID) == 1
    assert before.score == after.score


@pytest.mark.parametrize(
    "error",
    [ContentServiceNotFoundError, ContentServiceError],
)
def test_optional_story_failure_preserves_evidence(
    npc_story_runtime,
    error,
    monkeypatch,
):
    app, client, repo, sid = npc_story_runtime

    calls = []

    def unavailable(*args, **kwargs):
        calls.append((args, kwargs))
        raise error("Story unavailable")

    monkeypatch.setattr(
        app.state.django_content_client,
        "get_approved_story_event",
        unavailable,
    )

    response = submit(client, sid)

    assert len(calls) == 1

    assert response.status_code == 200, response.text

    state = repo.load_state(sid)

    assert "E12" in state.evidence
    assert SID not in state.queued_story_events
