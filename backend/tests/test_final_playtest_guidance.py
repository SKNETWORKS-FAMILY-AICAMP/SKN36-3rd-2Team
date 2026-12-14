import copy
from types import SimpleNamespace

from crimescene.api.expanded_chapter_runtime import build_expanded_chapter_rules
from crimescene.api.investigation_http import ACTION_CANDIDATES
from crimescene.chat.detective_investigation import (
    build_investigation_guide,
    rule_based_guidance,
)
from crimescene.chat.npc_fallback import (
    COMBINATION_REFUSAL,
    VIDEO_PRESENTATION_REQUIRED,
    academic_combination_refusal,
)
from crimescene.scenario.chapter_progress import chapter_blocked_detail
from crimescene.scenario.game_progress import create_initial_state
from crimescene.scenario.investigation_progress import InferenceRule, ObjectiveRule
from crimescene.scenario.schemas.game_state import GamePhase, GameState


AUDIT = "ACT_AUDIT_LOG_ACCESS_VERIFIED"
POST_EVENT = "INF_POST_EVENT_DELETE"
ACCOUNTING = "ACT_ACCOUNTING_VERSIONS_COMPARED"


def make_state(
    *,
    chapter="CH03",
    evidence=(),
    flags=(),
    unlocked_chapters=None,
    unlocked_characters=("C01", "C04", "C05", "C06", "C08", "C09"),
    presented=None,
    npc_stages=None,
):
    initial = create_initial_state(
        "final-playtest-guidance",
        content_version="case001_1120",
    )
    chapters = unlocked_chapters or ["CH00", "CH01", "CH02", "CH03"]
    return GameState.model_validate({
        **initial.model_dump(),
        "phase": GamePhase.INVESTIGATION,
        "current_chapter": chapter,
        "unlocked_chapters": chapters,
        "unlocked_characters": list(unlocked_characters),
        "evidence": {eid: {"stage": "found"} for eid in evidence},
        "flags": list(flags),
        "presented": presented or {},
        "npc_stages": npc_stages or {},
    })


def guide(state, *, objective_rules=(), inference_rules=()):
    return build_investigation_guide(
        state,
        objective_rules=objective_rules,
        inference_rules=inference_rules,
        action_candidates=ACTION_CANDIDATES,
        approved_action_ids=frozenset(ACTION_CANDIDATES),
        chapter_rules=build_expanded_chapter_rules(),
        chapter_blockers={"CH04": ["다음 챕터 진행 조건이 충족되지 않았습니다."]},
        evidence_labels={
            "E14": "학적 변경 승인서",
            "E16": "영상 원본",
            "E18": "우편 접수 기록",
            "E20": "일정 알림·미발송 메일",
            "E26": "파일 삭제 감사 로그",
            "E27": "보관 문서",
            "E28": "알리바이 기록",
        },
    )


def test_ch01_student_record_guide_resolves_available_prerequisite():
    rule = ObjectiveRule(
        objective_id="OBJ_STUDENT_RECORD",
        chapter="CH01",
        required_evidence=frozenset(),
        target_evidence=frozenset({"E20"}),
    )
    result = guide(
        make_state(chapter="CH01", unlocked_chapters=["CH00", "CH01"]),
        objective_rules=(rule,),
    )

    assert result["step"]["kind"] == "FIELD"
    assert result["step"]["actionLabel"] == "접수 기록 조사"
    assert result["step"]["locationId"] == "lobby"


def test_ch03_e26_missing_points_to_the_office_computer():
    result = guide(make_state(evidence=("E17", "E20", "E28")))

    assert result["step"]["actionLabel"] == "파일 기록 조회"
    assert result["step"]["locationId"] == "office"
    assert result["step"]["location"] == "2층 신기범 사무실"
    assert "신기범 사무실" in rule_based_guidance(
        {"investigationGuide": result}, "지금 뭘 해야 할지 모르겠어요"
    )["answer"]


def test_ch03_audit_compare_is_actionable_before_post_event_inference():
    inference = InferenceRule(
        "LINK-099",
        POST_EVENT,
        "CH03",
        frozenset({"E20", "E26"}),
        frozenset({AUDIT}),
    )
    result = guide(
        make_state(evidence=("E17", "E20", "E26", "E28"), flags=(AUDIT,)),
        inference_rules=(inference,),
    )

    assert result["step"]["kind"] == "COMPARISON"
    rendered = rule_based_guidance(
        {"investigationGuide": result}, "다음에 뭘 해야 해?"
    )
    assert "일정 알림·미발송 메일" in rendered["answer"]
    assert "파일 삭제 감사 로그" in rendered["answer"]
    assert "E20" not in rendered["answer"] and "E26" not in rendered["answer"]


def test_ch03_post_event_inference_points_to_records_for_e27():
    inference = InferenceRule(
        "LINK-099",
        POST_EVENT,
        "CH03",
        frozenset({"E20", "E26"}),
        frozenset({AUDIT}),
    )
    result = guide(
        make_state(
            evidence=("E17", "E20", "E26", "E28"),
            flags=(AUDIT, POST_EVENT),
        ),
        inference_rules=(inference,),
    )

    assert result["step"]["actionLabel"] == "보관 문서 대조"
    assert result["step"]["locationId"] == "records"


def test_ch02_official_interview_is_before_postal_record_action():
    result = guide(
        make_state(
            chapter="CH02",
            evidence=("E13", "E14"),
            unlocked_chapters=["CH00", "CH01", "CH02"],
            unlocked_characters=("C08",),
        )
    )

    assert result["step"]["kind"] == "NPC_DIALOGUE"
    assert result["step"]["characterId"] == "C08"
    assert result["step"]["actionLabel"] == "학적 변경 경위 공식 면담"


def test_ch02_collected_video_is_presented_before_deep_statement():
    result = guide(
        make_state(
            chapter="CH02",
            evidence=("E13", "E14", "E16"),
            flags=("ACT_SC0203_COMPLETED",),
            unlocked_chapters=["CH00", "CH01", "CH02"],
            unlocked_characters=("C08",),
            presented={"C08": ["E14"]},
            npc_stages={"C08": 2},
        )
    )

    assert result["step"]["kind"] == "NPC_DIALOGUE"
    assert result["step"]["actionLabel"] == "영상 원본 제시"
    assert result["step"]["characterId"] == "C08"


def test_e18_postal_action_keeps_published_contract():
    # The interview gate is enforced by the approved acquisition route. Keep
    # the separate investigation-action contract compatible with old manifests.
    assert ACTION_CANDIDATES["inspect-e18-a"].required_flags == frozenset()


def test_seomiran_pair_refusal_points_to_unpresented_video():
    state = make_state(
        chapter="CH02",
        evidence=("E14", "E16", "E18"),
        unlocked_chapters=["CH00", "CH01", "CH02"],
        unlocked_characters=("C08",),
        presented={"C08": ["E14"]},
    )
    dialogue = SimpleNamespace(character_id="C08", evidence_ids=("E14", "E18"))

    assert academic_combination_refusal(state, dialogue) == VIDEO_PRESENTATION_REQUIRED

    presented = state.model_copy(update={"presented": {"C08": ["E14", "E16"]}})
    assert academic_combination_refusal(presented, dialogue) == COMBINATION_REFUSAL


def test_ch03_blocker_text_describes_each_approved_stage():
    rule = build_expanded_chapter_rules()["CH04"]
    assert "파일 기록을 조회" in chapter_blocked_detail(
        make_state(evidence=("E17", "E20", "E28")), rule
    )
    assert "승인된 추론" in chapter_blocked_detail(
        make_state(evidence=("E17", "E20", "E26", "E28"), flags=(AUDIT,)), rule
    )
    assert "보관 문서를 대조" in chapter_blocked_detail(
        make_state(
            evidence=("E17", "E20", "E26", "E28"),
            flags=(AUDIT, POST_EVENT),
        ), rule,
    )


def test_guidance_projection_does_not_mutate_state():
    state = make_state(evidence=("E17", "E20", "E26", "E28"), flags=(AUDIT,))
    before = copy.deepcopy(state.model_dump())
    guide(state)
    assert state.model_dump() == before
