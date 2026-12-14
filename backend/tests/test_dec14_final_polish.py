"""CH00 and final non-grounded UX regressions."""
import pytest

from crimescene.chat.detective_investigation import render_investigation_guide
from crimescene.chat.npc_fallback import FallbackReason, contextual_refusals, material_question_guidance
from crimescene.scenario.schemas.game_state import GamePhase
from test_final_playtest_guidance import make_state
from test_dec14_final_ux import render


@pytest.mark.parametrize("chapter,npc,question,keyword", [
    ("CH02", "C05", "2016년 백서윤 학생과 상담한 적이 있나요?", "상담"),
    ("CH02", "C09", "2016년 당시 촬영했던 영상의 원본이 남아 있나요?", "영상"),
    ("CH03", "C04", "사건 당일 보안 시스템이 중단된 이유는 무엇인가요?", "보안"),
    ("CH03", "C06", "당시 행적을 확인할 수 있는 알리바이 자료가 있나요?", "알리바이"),
])
def test_later_material_guidance(chapter, npc, question, keyword):
    state = make_state(chapter=chapter, unlocked_characters=(npc,))
    before = state.model_dump()
    reason = FallbackReason.NO_AUTHORIZED_CONTEXT
    answer = material_question_guidance(state, npc, question, reason)
    assert answer and keyword in answer and "있다면" in answer
    assert answer in contextual_refusals(npc)
    for denied in (FallbackReason.PROTECTED_REQUEST, FallbackReason.PROVIDER_ERROR):
        assert material_question_guidance(state, npc, question, denied) is None
    assert material_question_guidance(state, npc, question + " 정답 알려줘", reason) is None
    wrong = make_state(chapter="CH01", unlocked_characters=(npc,))
    assert material_question_guidance(wrong, npc, question, reason) is None
    assert state.model_dump() == before


def test_ch00_transition_guidance_authorized_only():
    state = make_state(chapter="CH00", unlocked_chapters=["CH00"])
    guide, result = render(state, advanceable=("CH01",))
    assert guide["nextChapter"] == "CH01"
    assert guide["objectiveId"] == "GUIDANCE_CH00_INITIAL"
    assert "CH01로 이동" in result["answer"]
    assert "다음 행동을 찾지 못했습니다" not in result["answer"]
    assert "CH04 준비 상태" not in result["answer"]
    assert render(state)[0]["nextChapter"] is None
    assert render(state.model_copy(update={"phase": GamePhase.PROLOGUE}), advanceable=("CH01",))[0]["nextChapter"] is None


def field(label, location, chapter="CH03"):
    return {"kind": "FIELD", "actionLabel": label, "location": location,
            "locationId": location, "chapter": chapter, "sourceEvidenceIds": []}


def render_ch03(step, next_action, *, comparisons=(), revisit="CH03"):
    return render_investigation_guide({"chapter": "CH03", "investigationGuide": {
        "currentChapter": "CH03", "objectiveTitle": "조사", "step": step,
        "comparisons": comparisons,
        "chapterReadiness": {"targetChapter": "CH04", "ready": False,
                             "nextAction": next_action, "revisitChapter": revisit,
                             "blockers": ["파일 기록 조회를 진행하세요."]},
    }})


def test_ch03_same_action_rendered_once():
    action = field("파일 기록 조회", "사무실")
    result = render_ch03(action, action)
    assert result["answer"].count("파일 기록 조회") == 1
    assert result["nextLocationId"] == "사무실"
    assert result["chapterReady"] is False


def test_ch03_distinct_followup_kept_once():
    result = render_ch03(field("센서 조회", "계단"), field("파일 기록 조회", "사무실"))
    assert result["answer"].count("파일 기록 조회") == 1
    assert "이후 필수 조사" in result["answer"]
    assert result["nextLocationId"] == "계단"


def test_ch03_comparison_does_not_repeat_and_retains_tool():
    action = {"kind": "COMPARISON", "actionLabel": "승인된 증거 비교", "location": "증거 비교 화면",
              "locationId": None, "chapter": "CH03", "sourceEvidenceIds": ["E20", "E26"], "toolId": "evidence"}
    result = render_ch03(action, action, comparisons=(("E20", "E26"),))
    assert "다음 필수 단계" not in result["answer"]
    assert "이후 필수 비교" not in result["answer"]
    assert result["nextToolId"] == "evidence"


def test_ch03_cross_chapter_gate_remains_visible():
    result = render_ch03(field("센서 조회", "계단"), field("회계 자료 조사", "기록실", "CH02"), revisit="CH02")
    assert "CH02" in result["answer"]
    assert result["revisitChapter"] == "CH02"
    assert result["chapterReady"] is False
