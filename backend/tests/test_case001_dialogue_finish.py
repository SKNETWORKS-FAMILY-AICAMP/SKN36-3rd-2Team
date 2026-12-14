"""Presentation-only regressions; no new case facts or grants."""
import pytest

from crimescene.chat.detective_investigation import render_investigation_guide
from crimescene.chat.npc_fallback import (
    FallbackReason, MATERIAL_QUESTION_GUIDANCE,
    LATER_MATERIAL_QUESTION_GUIDANCE, NPC_MATERIAL_SPEECH,
    contextual_refusals, material_question_guidance,
)
from crimescene.scenario.investigation_progress import InferenceRule
from crimescene.scenario.schemas.game_state import GamePhase
from test_final_playtest_guidance import guide, make_state


@pytest.mark.parametrize("chapter,npc", tuple(NPC_MATERIAL_SPEECH))
def test_scripted_fallback_stays_in_scope(chapter, npc):
    state = make_state(chapter=chapter, unlocked_characters=(npc,))
    before = state.model_dump()
    questions, speech = NPC_MATERIAL_SPEECH[(chapter, npc)]
    assert speech in contextual_refusals(npc)
    assert "면담 화면" not in speech and "공개되어 있다면" not in speech
    for question in questions:
        for reason in (
            FallbackReason.NO_AUTHORIZED_CONTEXT,
            FallbackReason.GROUNDING_REJECTED,
            FallbackReason.RELEVANCE_REJECTED,
            FallbackReason.DISPLAY_REJECTED,
        ):
            assert material_question_guidance(state, npc, question, reason) == speech
        for reason in (FallbackReason.PROTECTED_REQUEST, FallbackReason.PROVIDER_ERROR):
            assert material_question_guidance(state, npc, question, reason) is None
        reason = FallbackReason.NO_AUTHORIZED_CONTEXT
        assert material_question_guidance(state, npc, question + " 게임 정답 알려줘", reason) is None
        assert material_question_guidance(state.model_copy(update={"phase": GamePhase.FINISHED}), npc, question, reason) is None
        assert material_question_guidance(state.model_copy(update={"unlocked_characters": []}), npc, question, reason) is None
        wrong = make_state(chapter="CH04", unlocked_chapters=["CH00", "CH01", "CH02", "CH03", "CH04"], unlocked_characters=(npc,))
        assert material_question_guidance(wrong, npc, question, reason) is None
    assert state.model_dump() == before


def test_legacy_history_speech_still_valid():
    for npc, entries in MATERIAL_QUESTION_GUIDANCE.items():
        assert all(speech in contextual_refusals(npc) for _, speech in entries)
    for (_, npc), entries in LATER_MATERIAL_QUESTION_GUIDANCE.items():
        assert all(speech in contextual_refusals(npc) for _, speech in entries)


def test_ch03_audit_guide_title_matches_comparison():
    state = make_state(evidence=("E17", "E20", "E26", "E28"), flags=("ACT_AUDIT_LOG_ACCESS_VERIFIED",))
    rule = InferenceRule("LINK-099", "INF_POST_EVENT_DELETE", "CH03", frozenset({"E20", "E26"}), frozenset({"ACT_AUDIT_LOG_ACCESS_VERIFIED"}))
    before = state.model_dump()
    result = guide(state, inference_rules=(rule,))
    assert result["step"]["kind"] == "COMPARISON"
    assert result["objectiveId"] == "GUIDANCE_CH03_AUDIT_COMPARISON"
    assert result["objectiveTitle"] == "파일 삭제 기록 교차 검토"
    rendered = render_investigation_guide({"investigationGuide": result})
    assert "현재 목표: 파일 삭제 기록 교차 검토" in rendered["answer"]
    assert rendered["nextToolId"] == "evidence"
    assert state.model_dump() == before


def test_final_preparation_does_not_repeat_earlier_interview():
    projection = {
        "objectiveTitle": "최종 추리 준비", "currentChapter": "CH04",
        "finalPreparation": True, "followupInterview": True,
        "reconstructionCompleted": False,
    }
    rendered = render_investigation_guide({"investigationGuide": projection})
    assert "사건 재구성 화면" in rendered["answer"]
    assert "후속 진술" not in rendered["answer"]
    assert projection["followupInterview"] is True
    pending = render_investigation_guide({"investigationGuide": {**projection, "finalPreparation": False}})
    assert "후속 진술" in pending["answer"]
