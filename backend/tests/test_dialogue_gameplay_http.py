"""Dialogue-driven gameplay HTTP integration tests."""

import pytest

from crimescene.scenario.dialogue_driven_policy import MODE_FLAG
from crimescene.scenario.content_compiler import proposed_routes
from crimescene.scenario.schemas.game_state import GameState

from test_investigation_http import runtime, perform


def prepare_counseling(
    runtime,
    *,
    pinned=True,
    presented=False,
    disclosed=False,
    enabled=True,
    approved=True,
):
    app, client, repository, sid, settings = runtime

    app.state.dialogue_driven_enabled = enabled
    app.state.dialogue_counseling_gate = approved

    app.state.approved_investigation_actions = (
        frozenset({"inspect-e16-a"})
    )

    app.state.approved_acquisition_routes = {
        "E16": proposed_routes("E16", "CH02"),
    }

    settings["scene_chapter"] = "CH02"
    settings["django_prerequisites"] = ["E11", "E15"]

    before = repository.load_state(sid)
    rules = app.state.dialogue_resources.evidence_rules

    state = GameState.model_validate({
        **before.model_dump(),
        "current_chapter": "CH02",
        "unlocked_chapters": [
            "CH00", "CH01", "CH02"
        ],
        "unlocked_characters": [
            f"C{i:02d}" for i in range(1, 11)
        ],
        "evidence": {
            eid: {"stage": "found"}
            for eid in ("E11", "E14", "E15")
        },
        "score": sum(
            rules[eid].score
            for eid in ("E11", "E14", "E15")
        ),
        "flags": [MODE_FLAG] if pinned else [],
        "presented": (
            {"C05": ["E15"]} if presented else {}
        ),
        "disclosed_cards": (
            ["K-C05-05"] if disclosed else []
        ),
        "revision": before.revision + 1,
    })

    repository.commit_state(
        expected_state=before,
        updated_state=state,
    )

    response = client.post(
        f"/api/games/{sid}/characters/C09/select"
    )

    assert response.status_code == 200, response.text

    return repository.load_state(sid)


@pytest.mark.parametrize("presented,disclosed", [
    (False, False),
    (True, False),
    (False, True),
])
def test_e16_requires_verified_counseling(
    runtime, presented, disclosed
):
    before = prepare_counseling(
        runtime,
        presented=presented,
        disclosed=disclosed,
    )

    response = perform(runtime, "inspect-e16-a")

    assert response.status_code == 403, response.text
    assert "정유라" in response.json()["detail"]

    _, _, repository, sid, _ = runtime

    assert repository.load_state(sid) == before


def test_verified_counseling_unlocks_e16(runtime):
    before = prepare_counseling(
        runtime,
        presented=True,
        disclosed=True,
    )

    response = perform(runtime, "inspect-e16-a")

    assert response.status_code == 200, response.text

    app, _, repository, sid, _ = runtime
    after = repository.load_state(sid)

    assert "E16" in after.evidence
    assert after.score == (
        before.score
        + app.state.dialogue_resources.evidence_rules["E16"].score
    )


@pytest.mark.parametrize("options", [
    {"pinned": False},
    {"enabled": False},
    {"approved": False},
])
def test_existing_and_disabled_paths_preserved(
    runtime, options
):
    prepare_counseling(runtime, **options)

    response = perform(runtime, "inspect-e16-a")

    assert response.status_code == 200, response.text


def test_emergency_feature_disable_restores_progress(runtime):
    prepare_counseling(runtime)

    response = perform(runtime, "inspect-e16-a")

    assert response.status_code == 403

    app, _, repository, sid, _ = runtime

    before = repository.load_state(sid)

    # Runtime rollback, not an approval bypass.
    app.state.dialogue_driven_enabled = False

    assert repository.load_state(sid) == before

    response = perform(runtime, "inspect-e16-a")

    assert response.status_code == 200, response.text
    assert "E16" in repository.load_state(sid).evidence


@pytest.mark.parametrize("enabled,approved,expected", [
    (True, True, True),
    (False, True, False),
    (True, False, False),
])
def test_new_session_mode_survives_prologue(
    runtime, enabled, approved, expected
):
    app, client, repository, _, _ = runtime

    app.state.dialogue_driven_enabled = enabled
    app.state.dialogue_interview_gate = approved
    app.state.dialogue_only_actions = frozenset()

    response = client.post("/api/games")

    assert response.status_code == 201, response.text

    sid = response.json()["sessionId"]

    initial = repository.load_state(sid)

    assert (MODE_FLAG in initial.flags) is expected

    response = client.post(
        f"/api/games/{sid}/prologue/complete"
    )

    assert response.status_code == 200, response.text

    after = repository.load_state(sid)

    assert (MODE_FLAG in after.flags) is expected
    # Prologue completion changes the phase, not the chapter.
    assert after.phase == "INVESTIGATION"
    assert after.current_chapter == "CH00"

    from crimescene.api.expanded_chapter_runtime import (
        build_expanded_chapter_rules,
    )

    app.state.chapter_unlock_rules = build_expanded_chapter_rules()

    response = client.post(
        f"/api/games/{sid}/chapter/advance",
        json={
            "targetChapter": "CH01",
            "expectedRevision": after.revision,
        },
    )

    assert response.status_code == 200, response.text

    advanced = repository.load_state(sid)

    assert advanced.current_chapter == "CH01"
    assert advanced.phase == "INVESTIGATION"
    assert "CH01" in advanced.unlocked_chapters
    assert (MODE_FLAG in advanced.flags) is expected
    assert advanced.revision == after.revision + 1