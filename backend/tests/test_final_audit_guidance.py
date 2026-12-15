
"""Owner-scoped display guidance cannot bypass the actual audit inference."""
import pytest

from crimescene.scenario.investigation_progress import InferenceRule
from crimescene.scenario.schemas.game_state import GameState
from test_inference_http import runtime, infer

PAIR = frozenset({"E20", "E26"})
FLAG = "INF_POST_EVENT_DELETE"
AUDIT = "ACT_AUDIT_LOG_ACCESS_VERIFIED"
GUIDE = "GUIDANCE_CH03_AUDIT_COMPARE"
FOLLOWUP = "GUIDANCE_CH03_RECORDS_COMPARE"
RULE = InferenceRule("LINK-099", FLAG, "CH03", PAIR, frozenset({AUDIT}))


def prepare(runtime, *, collected=PAIR | {"E17"}, flags=(AUDIT,)):
    app, _, repo, sid = runtime
    app.state.approved_inference_rules = (RULE,)
    app.state.approved_investigation_actions = frozenset({"inspect-e27-a"})
    app.state.e26_section_a_approved = True
    before = repo.load_state(sid)
    state = GameState.model_validate({
        **before.model_dump(),
        "unlocked_chapters": ["CH00", "CH01", "CH02", "CH03"],
        "evidence": {eid: {"stage": "found"} for eid in collected},
        "flags": list(flags),
        "revision": before.revision + 1,
    })
    return repo.commit_state(expected_state=before, updated_state=state)


def goals(runtime):
    _, client, repo, sid = runtime
    before = repo.load_state(sid)
    response = client.get(f"/api/games/{sid}/objectives")
    assert response.status_code == 200, response.text
    assert response.headers["Cache-Control"] == "private, no-store"
    assert repo.load_state(sid) == before
    return response.json()["items"]


def test_missing_audit_inference_guidance_then_records(runtime):
    before = prepare(runtime)
    _, _, repo, sid = runtime
    item = goals(runtime)[0]
    assert item["objectiveId"] == GUIDE
    assert "일정 알림·미발송 메일" in item["description"]
    assert "파일 삭제 감사 로그" in item["description"]
    assert "보관 문서" not in item["description"]
    assert FLAG not in before.flags
    assert "E27" not in before.evidence
    response = infer(runtime, sorted(PAIR))
    assert response.status_code == 200, response.text
    assert response.json()["accepted"] and response.json()["created"]
    after = repo.load_state(sid)
    assert after.evidence == before.evidence
    assert FLAG in after.flags
    assert goals(runtime)[0]["objectiveId"] == FOLLOWUP
    assert not any(item["objectiveId"] == GUIDE for item in goals(runtime))
    assert infer(runtime, sorted(PAIR)).json()["created"] is False
    assert repo.load_state(sid) == after


@pytest.mark.parametrize("blocked", ["evidence", "flag", "section", "action", "rule"])
def test_no_audit_guidance_without_approval_or_evidence(runtime, blocked):
    app, _, _, _ = runtime
    prepare(runtime, collected={"E17", "E20"} if blocked == "evidence" else PAIR | {"E17"},
            flags=() if blocked == "flag" else (AUDIT,))
    if blocked == "section":
        app.state.e26_section_a_approved = False
    elif blocked == "action":
        app.state.approved_investigation_actions = frozenset()
    elif blocked == "rule":
        app.state.approved_inference_rules = ()
    assert not any(item["objectiveId"] in {GUIDE, FOLLOWUP} for item in goals(runtime))


def test_records_guidance_does_not_skip_e17(runtime):
    prepare(runtime, collected=PAIR, flags=(AUDIT, FLAG))
    assert not any(item["objectiveId"] in {GUIDE, FOLLOWUP} for item in goals(runtime))


def test_records_guidance_stops_after_acquisition(runtime):
    prepare(runtime, collected=PAIR | {"E17", "E27"}, flags=(AUDIT, FLAG, "ACT_ACCOUNTING_VERSIONS_COMPARED"))
    assert not any(item["objectiveId"] in {GUIDE, FOLLOWUP} for item in goals(runtime))


def test_missing_scholarship_has_actionable_revisit_guidance(runtime):
    from crimescene.api.expanded_chapter_runtime import (
        build_expanded_chapter_rules,
    )
    from crimescene.scenario.chapter_progress import (
        CH03_SCHOLARSHIP_REVISIT_GUIDANCE,
        chapter_blocked_detail,
        advanceable_chapters,
    )

    collected = PAIR | {"E11", "E19"}
    state = prepare(
        runtime,
        collected=collected,
        flags=(AUDIT, FLAG),
    )

    rules = build_expanded_chapter_rules()

    assert "CH02" in advanceable_chapters(state, rules=rules)
    assert "CH04" not in advanceable_chapters(state, rules=rules)

    assert chapter_blocked_detail(state, rules["CH04"]) == (
        CH03_SCHOLARSHIP_REVISIT_GUIDANCE
    )

    items = goals(runtime)
    recovery = [
        item for item in items
        if item["objectiveId"] == "GUIDANCE_CH03_SCHOLARSHIP_REVISIT"
    ]

    assert len(recovery) == 1
    assert recovery[0]["status"] == "ACTIVE"
    assert recovery[0]["chapter"] == "CH03"
    assert recovery[0]["description"] == CH03_SCHOLARSHIP_REVISIT_GUIDANCE
    assert "E17" not in recovery[0]["description"]
    assert not any(item["objectiveId"] == FOLLOWUP for item in items)

    prepare(
        runtime,
        collected=collected | {"E17"},
        flags=(AUDIT, FLAG),
    )

    items = goals(runtime)

    assert not any(
        item["objectiveId"] == "GUIDANCE_CH03_SCHOLARSHIP_REVISIT"
        for item in items
    )
    assert any(item["objectiveId"] == FOLLOWUP for item in items)

@pytest.mark.parametrize("already_visited", [False, True])
def test_scholarship_recovery_before_audit(runtime, already_visited):
    state = prepare(runtime, collected=set(), flags=())
    _, _, repo, sid = runtime
    if not already_visited:
        state = repo.commit_state(
            expected_state=state,
            updated_state=GameState.model_validate({
                **state.model_dump(),
                "unlocked_chapters": ["CH00", "CH01", "CH03"],
                "revision": state.revision + 1,
            }),
        )
    items = goals(runtime)
    recovery = [item for item in items
                if item["objectiveId"] == "GUIDANCE_CH03_SCHOLARSHIP_REVISIT"]
    assert len(recovery) == 1
    assert recovery[0]["status"] == "ACTIVE"
    assert "CH02" in recovery[0]["description"]
    assert "E17" not in recovery[0]["description"]
    assert not any(item["objectiveId"] in {GUIDE, FOLLOWUP} for item in items)
    assert repo.load_state(sid) == state


def test_early_scholarship_recovery_requires_approved_action(runtime):
    app, _, _, _ = runtime
    prepare(runtime, collected=set(), flags=())
    app.state.approved_investigation_actions = frozenset()
    assert not any(item["objectiveId"] == "GUIDANCE_CH03_SCHOLARSHIP_REVISIT"
                   for item in goals(runtime))
