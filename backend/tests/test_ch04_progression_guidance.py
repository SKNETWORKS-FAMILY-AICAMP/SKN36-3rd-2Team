from crimescene.api.expanded_chapter_runtime import build_expanded_chapter_rules
from crimescene.api.inference_http import derive_public_inference_state
from crimescene.api.investigation_http import ACTION_CANDIDATES
from crimescene.chat.detective_investigation import (
    build_investigation_guide,
    rule_based_guidance,
)
from crimescene.scenario.game_progress import create_initial_state
from crimescene.scenario.investigation_progress import InferenceRule
from crimescene.scenario.schemas.game_state import GamePhase, GameState


AUDIT = "ACT_AUDIT_LOG_ACCESS_VERIFIED"
POST_EVENT = "INF_POST_EVENT_DELETE"


def make_state(*evidence, flags=()):
    initial = create_initial_state(
        "ch04-progression-guide",
        content_version="case001_1120",
    )
    return GameState.model_validate({
        **initial.model_dump(),
        "phase": GamePhase.INVESTIGATION,
        "current_chapter": "CH03",
        "unlocked_chapters": ["CH00", "CH01", "CH02", "CH03"],
        "unlocked_characters": ["C01", "C04", "C05", "C06", "C08", "C09"],
        "evidence": {eid: {"stage": "found"} for eid in evidence},
        "flags": list(flags),
    })


def guide(state, *, inference_rules=()):
    return build_investigation_guide(
        state,
        objective_rules=(),
        inference_rules=inference_rules,
        action_candidates=ACTION_CANDIDATES,
        approved_action_ids=frozenset(ACTION_CANDIDATES),
        chapter_rules=build_expanded_chapter_rules(),
        chapter_blockers={"CH04": ["다음 챕터 진행에 필요한 단서가 남았습니다."]},
        npc_names={"C06": "주청"},
    )


def test_missing_final_evidence_points_to_revisitable_chapter():
    result = guide(
        make_state(
            "E11", "E12", "E13", "E14", "E16", "E18", "E20", "E26", "E28",
            flags=("ACT_FUND_GAP_PUZZLE_VERIFIED", AUDIT, POST_EVENT),
        )
    )

    readiness = result["chapterReadiness"]
    assert readiness["targetChapter"] == "CH04"
    assert readiness["ready"] is False
    assert readiness["revisitChapter"] == "CH02"
    assert readiness["nextAction"]["actionLabel"] == "회계 자료 조사"

    rendered = rule_based_guidance(
        {"chapter": "CH03", "investigationGuide": result},
        "다음에 뭘 해야 해?",
    )
    assert "CH02" in rendered["answer"]
    assert rendered["revisitChapter"] == "CH02"
    assert "E17" not in rendered["answer"]


def test_ready_final_gate_is_distinguished_from_estimated_accusation():
    result = guide(
        make_state(
            "E17", "E20", "E26", "E27", "E28",
            flags=(AUDIT, POST_EVENT, "ACT_ACCOUNTING_VERSIONS_COMPARED"),
        )
    )

    readiness = result["chapterReadiness"]
    assert readiness["ready"] is False
    assert readiness["missingEvidenceCount"] == 0
    assert readiness["blockers"]


def test_cross_chapter_approved_comparison_is_publicly_actionable():
    rule = InferenceRule(
        "LINK-099", "INF_2016_FORCED_DEPARTURE", "CH02",
        frozenset({"E14", "E16", "E18"}),
    )
    result = guide(
        make_state(
            "E14", "E16", "E18", "E17", "E20", "E26", "E27", "E28",
            flags=(AUDIT,),
        ),
        inference_rules=(rule,),
    )

    assert result["chapterReadiness"]["nextAction"]["kind"] == "COMPARISON"
    assert result["chapterReadiness"]["nextAction"]["sourceEvidenceIds"] == [
        "E14", "E16", "E18"
    ]
    rendered = rule_based_guidance(
        {"chapter": "CH03", "investigationGuide": result},
        "어떤 자료를 비교해야 해?",
    )
    assert rendered["nextToolId"] == "evidence"


def test_public_inference_states_keep_acceptance_and_progress_independent():
    base = make_state("E20", "E26")

    status, _, ready = derive_public_inference_state(
        accepted=True, created=True, state=base,
        ready_chapters=set(), blockers=[],
    )
    assert (status, ready) == ("accepted", False)

    status, _, _ = derive_public_inference_state(
        accepted=True, created=False, state=base,
        ready_chapters=set(), blockers=[],
    )
    assert status == "already_known"

    status, _, _ = derive_public_inference_state(
        accepted=False, created=False, state=base,
        ready_chapters=set(), blockers=[],
    )
    assert status == "no_new"

    status, _, _ = derive_public_inference_state(
        accepted=False, created=False, state=base,
        ready_chapters=set(), blockers=["필수 조사가 남았습니다."],
    )
    assert status == "needs_more_investigation"

    followup = make_state("E20", "E26", "E28")
    status, _, _ = derive_public_inference_state(
        accepted=True, created=True, state=followup,
        ready_chapters=set(), blockers=["후속 면담이 남았습니다."],
    )
    assert status == "follow_up_required"

    status, _, ready = derive_public_inference_state(
        accepted=True, created=True, state=base,
        ready_chapters={"CH04"}, blockers=[],
    )
    assert (status, ready) == ("chapter_ready", True)
