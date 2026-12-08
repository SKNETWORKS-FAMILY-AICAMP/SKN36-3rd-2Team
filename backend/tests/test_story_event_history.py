import pytest

from fastapi.testclient import TestClient

from crimescene.scenario.schemas.game_state import GameState

from test_investigation_http import runtime, perform
from test_story_event_acquisition_flow import story_runtime


KEY = "EVT-CH03-123"
SID = "STORY_123"


def history(runtime):
    _, client, _, sid, _ = runtime

    response = client.get(
        f"/api/games/{sid}/story-events/history"
    )

    assert response.status_code == 200, response.text

    return response.json()["items"]


def acknowledge(runtime):
    _, client, _, sid, _ = runtime

    assert perform(runtime).status_code == 200

    response = client.post(
        f"/api/games/{sid}/story-events/{KEY}/ack"
    )

    assert response.status_code == 200, response.text


def test_unread_story_not_in_history(story_runtime):
    runtime, _ = story_runtime
    _, client, _, sid, _ = runtime

    assert perform(runtime).status_code == 200
    assert history(runtime) == []

    response = client.get(
        f"/api/games/{sid}/story-events/history/{KEY}/image"
    )

    assert response.status_code == 404


def test_acknowledged_story_in_history(story_runtime):
    runtime, _ = story_runtime

    acknowledge(runtime)

    items = history(runtime)

    assert len(items) == 1
    assert items[0]["eventKey"] == KEY
    assert items[0]["text"] == "Test narrative"


def test_history_preserves_game_state(story_runtime):
    runtime, _ = story_runtime
    _, _, repo, sid, _ = runtime

    acknowledge(runtime)

    before = repo.load_state(sid)

    assert history(runtime) == history(runtime)

    after = repo.load_state(sid)

    assert before == after
    assert after.acknowledged_story_events.count(SID) == 1


def test_history_available_across_chapters(story_runtime):
    runtime, _ = story_runtime
    _, _, repo, sid, _ = runtime

    acknowledge(runtime)

    before = repo.load_state(sid)

    updated = GameState.model_validate({
        **before.model_dump(mode="python"),
        "current_chapter": "CH02",
        "unlocked_chapters": [
            "CH00", "CH01", "CH02", "CH03",
        ],
        "revision": before.revision + 1,
    })

    repo.commit_state(
        expected_state=before,
        updated_state=updated,
    )

    assert history(runtime)[0]["eventKey"] == KEY
    assert repo.load_state(sid) == updated


def test_revoked_story_hidden(story_runtime):
    runtime, approved = story_runtime

    acknowledge(runtime)

    approved.pop(KEY)

    assert history(runtime) == []


def test_history_owner_required(story_runtime):
    runtime, _ = story_runtime
    app, _, _, sid, _ = runtime

    acknowledge(runtime)

    with TestClient(app) as outsider:
        response = outsider.get(
            f"/api/games/{sid}/story-events/history"
        )

        assert response.status_code == 404


def test_history_image_access(
    story_runtime,
    tmp_path,
    monkeypatch,
):
    runtime, _ = story_runtime
    app, client, repo, sid, _ = runtime

    acknowledge(runtime)

    # Isolate the HTTP authorization and byte-delivery contract.
    image = tmp_path / f"{KEY}.webp"
    image.write_bytes(b"RIFF-test-image-WEBP")

    monkeypatch.setattr(
        "crimescene.api.story_event_http.resolve_story_event_image",
        lambda binding: image,
    )

    before = repo.load_state(sid)

    path = (
        f"/api/games/{sid}/story-events"
        f"/history/{KEY}/image"
    )

    response = client.get(path)

    assert response.status_code == 200
    assert response.content == image.read_bytes()
    assert response.headers["cache-control"] == "private, no-store"
    assert repo.load_state(sid) == before

    with TestClient(app) as outsider:
        assert outsider.get(path).status_code == 404

    # Existing first-view image policy remains unchanged.
    assert client.get(
        f"/api/games/{sid}/story-events/{KEY}/image"
    ).status_code == 404
