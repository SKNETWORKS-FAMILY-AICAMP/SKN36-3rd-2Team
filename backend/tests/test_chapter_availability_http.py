"""Chapter readiness and approved objective display regression."""
import pytest
from fastapi.testclient import TestClient

from crimescene.scenario.chapter_progress import advanceable_chapters
from crimescene.api.expanded_chapter_runtime import build_expanded_chapter_rules, FINAL_FLAGS, FINAL_REQUIREMENTS
from crimescene.scenario.dialogue_driven_policy import MODE_FLAG
from crimescene.scenario.schemas.game_state import GameState
from crimescene.scenario.investigation_progress import ObjectiveRule
from test_day9_investigation_progression import (
    runtime, get_game, get_state, advance, start_ch01, collect_action, CH01_ACTIONS,
)


def test_readiness_tracks_real_http_acquisition(runtime):
    app, client, repo, sid, _ = runtime
    assert get_game(runtime)["advanceableChapters"] == []
    done = client.post(f"/api/games/{sid}/prologue/complete")
    assert done.status_code == 200
    assert done.json()["advanceableChapters"] == ["CH01"]
    assert advance(runtime, "CH01").json()["advanceableChapters"] == []
    for action, evidence in CH01_ACTIONS[:-1]:
        collect_action(runtime, action, evidence)
        assert get_game(runtime)["advanceableChapters"] == []
    collect_action(runtime, *CH01_ACTIONS[-1])
    before = get_state(runtime)
    assert get_game(runtime)["advanceableChapters"] == ["CH02", "CH03"]
    assert get_state(runtime) == before
    with TestClient(app) as stranger:
        assert stranger.get(f"/api/games/{sid}").status_code == 404


@pytest.mark.parametrize("first,second", [("CH02", "CH03"), ("CH03", "CH02")])
def test_branch_readiness_and_revisit(runtime, first, second):
    start_ch01(runtime)
    for action, evidence in CH01_ACTIONS:
        collect_action(runtime, action, evidence)
    response = advance(runtime, first)
    assert response.status_code == 200
    assert response.json()["advanceableChapters"] == [second]
    response = advance(runtime, second)
    assert response.status_code == 200
    assert response.json()["advanceableChapters"] == [first]
    assert advance(runtime, "CH04").status_code == 409


def test_final_interview_is_required(runtime):
    start_ch01(runtime)
    for action, evidence in CH01_ACTIONS:
        collect_action(runtime, action, evidence)
    assert advance(runtime, "CH02").status_code == 200
    assert advance(runtime, "CH03").status_code == 200
    before = get_state(runtime)
    # Pure policy test: no actual state or repository modification.
    payload = before.model_dump()
    payload["evidence"].update({eid: {"stage": "found"} for eid in FINAL_REQUIREMENTS})
    payload["flags"] = list(set(before.flags) | FINAL_FLAGS | {MODE_FLAG})
    state = GameState.model_validate(payload)
    rules = build_expanded_chapter_rules()
    assert "CH04" not in advanceable_chapters(state, rules=rules, dialogue_enabled=True, interview_approved=True)
    assert "CH04" in advanceable_chapters(state, rules=rules, dialogue_enabled=False, interview_approved=True)
    verified = state.model_copy(update={
        "presented": {**state.presented, "C06": ["E28"]},
        "disclosed_cards": [*state.disclosed_cards, "K-C06-02"],
    })
    assert "CH04" in advanceable_chapters(verified, rules=rules, dialogue_enabled=True, interview_approved=True)
    assert advanceable_chapters(state, rules=None) == ()
    assert get_state(runtime) == before


def test_student_record_hidden_until_ch02(runtime):
    app, client, repo, sid, _ = runtime
    app.state.approved_objective_rules = (ObjectiveRule(
        objective_id="OBJ_FIND_STUDENT_RECORD", chapter="CH01",
        required_evidence=frozenset({"E11"}), target_evidence=frozenset({"E12"}),
    ),)
    start_ch01(runtime)
    for action, evidence in CH01_ACTIONS:
        collect_action(runtime, action, evidence)
    url = f"/api/games/{sid}/objectives"
    assert all(item["objectiveId"] != "OBJ_FIND_STUDENT_RECORD" for item in client.get(url).json()["items"])
    assert advance(runtime, "CH03").status_code == 200
    assert all(item["objectiveId"] != "OBJ_FIND_STUDENT_RECORD" for item in client.get(url).json()["items"])
    assert advance(runtime, "CH02").status_code == 200
    before = get_state(runtime)
    item = next(item for item in client.get(url).json()["items"] if item["objectiveId"] == "OBJ_FIND_STUDENT_RECORD")
    assert item["chapter"] == "CH02" and item["status"] == "ACTIVE"
    assert get_state(runtime) == before
    assert app.state.approved_objective_rules[0].chapter == "CH01"
    collect_action(runtime, "inspect-e12-a", "E12")
    item = next(item for item in client.get(url).json()["items"] if item["objectiveId"] == "OBJ_FIND_STUDENT_RECORD")
    assert item["chapter"] == "CH02" and item["status"] == "COMPLETED"
