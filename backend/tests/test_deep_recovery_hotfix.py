"""Regression tests for the late CH02 recovery path."""
import pytest

from crimescene.api.expanded_chapter_runtime import (
    BRANCH_REQUIREMENTS, FINAL_FLAGS, FINAL_REQUIREMENTS, build_expanded_chapter_rules,
)
from crimescene.scenario.chapter_progress import advance_chapter, advanceable_chapters
from crimescene.scenario.investigation_progress import InferenceRule, submit_inference
from crimescene.scenario.schemas.game_state import GameState
from test_inference_http import runtime, infer

IDS = frozenset({"E14", "E16", "E18"})
FLAG = "INF_2016_FORCED_DEPARTURE"
RULE = InferenceRule("LINK-099", FLAG, "CH02", IDS)


def prepare(runtime, *, current="CH04", collected=IDS):
    app, _, repo, sid = runtime
    app.state.approved_inference_rules = (RULE,)
    before = repo.load_state(sid)
    chapters = ["CH00", "CH01", "CH02", "CH03", "CH04"]
    if current == "CH03":
        chapters.remove("CH04")
    updated = GameState.model_validate({
        **before.model_dump(),
        "current_chapter": current,
        "unlocked_chapters": chapters,
        "evidence": {eid: {"stage": "found"} for eid in (BRANCH_REQUIREMENTS | FINAL_REQUIREMENTS | collected)},
        "flags": list(set(before.flags) | FINAL_FLAGS),
        "revision": before.revision + 1,
    })
    return repo.commit_state(expected_state=before, updated_state=updated)


@pytest.mark.parametrize("chapter", ["CH02", "CH03", "CH04"])
def test_departure_http_recovery(runtime, chapter):
    before = prepare(runtime, current=chapter)
    _, _, repo, sid = runtime
    response = infer(runtime, sorted(IDS))
    assert response.status_code == 200, response.text
    assert response.json()["accepted"] is True
    assert response.json()["created"] is True
    after = repo.load_state(sid)
    assert FLAG in after.flags
    assert after.current_chapter == chapter
    assert after.unlocked_chapters == before.unlocked_chapters
    assert after.evidence == before.evidence
    assert after.score == before.score
    assert infer(runtime, sorted(IDS)).json()["created"] is False
    assert repo.load_state(sid) == after


def test_missing_evidence_denied(runtime):
    prepare(runtime, collected=IDS - {"E16"})
    assert infer(runtime, sorted(IDS)).status_code == 403


def test_unvisited_ch02_denied(runtime):
    before = prepare(runtime, current="CH03")
    state = before.model_copy(update={"unlocked_chapters": ["CH00", "CH01", "CH03"]})
    result = submit_inference(state, evidence_ids=IDS, rules=(RULE,))
    assert not result.accepted
    assert result.state == state


def test_final_chapter_round_trip(runtime):
    before = prepare(runtime, collected=IDS - {"E16"})
    rules = build_expanded_chapter_rules()
    assert "CH02" in advanceable_chapters(before, rules=rules)
    review = advance_chapter(before, rule=rules["CH02"])
    assert review.current_chapter == "CH02"
    assert review.unlocked_chapters == before.unlocked_chapters
    assert review.evidence == before.evidence
    assert review.flags == before.flags
    assert "CH04" in advanceable_chapters(review, rules=rules)
    final = advance_chapter(review, rule=rules["CH04"])
    assert final.current_chapter == "CH04"
    assert final.unlocked_chapters == before.unlocked_chapters
    assert final.evidence == before.evidence
    assert final.revision == before.revision + 2


def test_recovery_guidance_only_reveals_collected_ids(runtime):
    _, client, _, sid = runtime
    prepare(runtime, collected=IDS - {"E16"})
    items = client.get(f"/api/games/{sid}/objectives").json()["items"]
    item = next(i for i in items if i["objectiveId"] == "GUIDANCE_CH02_REVIEW")
    assert "영상 원본" not in item["description"]
    prepare(runtime)
    items = client.get(f"/api/games/{sid}/objectives").json()["items"]
    item = next(i for i in items if i["objectiveId"] == "GUIDANCE_CH02_REVIEW")
    assert all(label in item["description"] for label in ("학적 변경 승인서", "영상 원본", "우편 접수 기록"))
    assert infer(runtime, sorted(IDS)).json()["accepted"]
    items = client.get(f"/api/games/{sid}/objectives").json()["items"]
    assert not any(i["objectiveId"] == "GUIDANCE_CH02_REVIEW" for i in items)
