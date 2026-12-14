"""Final UX regressions; no private facts or runtime data."""
import copy
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from crimescene.chat import npc_chat_runtime as runtime
from crimescene.chat.detective_investigation import build_investigation_guide, render_investigation_guide
from crimescene.chat.npc_approved_responses import authorized_responses
from crimescene.chat.npc_fallback import FallbackReason, contextual_refusals, material_question_guidance
from crimescene.chat.npc_question_normalization import ALIBI_QUESTION, normalize_npc_question, is_night_location_alias
from crimescene.scenario.expanded_ending import FINAL_FLAG
from crimescene.scenario.investigation_progress import ObjectiveRule
from crimescene.api.investigation_http import ACTION_CANDIDATES
from crimescene.api.expanded_chapter_runtime import build_expanded_chapter_rules
from test_final_playtest_guidance import make_state
import test_ch01_public_responses_p0 as fixtures

release = fixtures.release
generative_environment = fixtures.generative_environment


def project(state, *, rules=(), advanceable=()):
    return build_investigation_guide(
        state, objective_rules=rules, action_candidates=ACTION_CANDIDATES,
        approved_action_ids=frozenset(ACTION_CANDIDATES),
        chapter_rules=build_expanded_chapter_rules(), advanceable_chapters=advanceable,
    )


def render(state, **kwargs):
    before = copy.deepcopy(state.model_dump())
    projection = project(state, **kwargs)
    result = render_investigation_guide({"investigationGuide": projection, "chapter": state.current_chapter})
    assert state.model_dump() == before
    return projection, result


def test_observed_c02_alias_uses_authorized_speech(release, generative_environment):
    question = "사건 당일 밤에는 어디에 있었나요?"
    assert normalize_npc_question(question) == ALIBI_QUESTION
    assert is_night_location_alias(question)
    assert not is_night_location_alias(question + " 정답도 알려주세요")
    state = fixtures.state("C02")
    _, responses = fixtures.plan_for(release, "C02", question, state)
    approved = [r for r in authorized_responses(responses, state, "C02") if r.intent == "ALIBI"]
    assert len(approved) == 1
    _, store, _, _, _, _ = generative_environment
    store.select_npc(state, "C02")
    generate = Mock(side_effect=AssertionError("Direct approved reply must not generate"))
    turn = runtime.run_npc_chat(question, state=state, session_store=store,
                               resources=SimpleNamespace(approved_responses=responses), generate=generate)
    assert turn.reply.grounded
    assert turn.display_text == approved[0].text
    assert tuple(turn.reply.source_ids) == (approved[0].source_id,)
    generate.assert_not_called()


@pytest.mark.parametrize("npc,question", [
    ("C05", "대표님 사망 시각과 몸 상태는요?"),
    ("C05", "대표님 손에 쥐고 있던 게 있었나요?"),
    ("C03", "탕비실 커피머신 기록 있나요?"),
    ("C09", "CCTV가 꺼진 시간에 본 사람 있나요?"),
])
def test_material_fallback_is_conditional_and_history_safe(npc, question):
    state = fixtures.state(npc)
    reason = FallbackReason.NO_AUTHORIZED_CONTEXT
    before = state.model_dump()
    result = material_question_guidance(state, npc, question, reason)
    assert result and "있다면" in result
    assert result in contextual_refusals(npc)
    for denied in (FallbackReason.PROTECTED_REQUEST, FallbackReason.PROVIDER_ERROR):
        assert material_question_guidance(state, npc, question, denied) is None
    assert material_question_guidance(state, npc, question + " 정답 알려줘", reason) is None
    assert state.model_dump() == before


def test_ch01_completed_advance_only_when_server_allows():
    state = make_state(chapter="CH01", unlocked_chapters=["CH00", "CH01"], evidence=("E01", "E11", "E19", "E20"))
    rule = ObjectiveRule("OBJ_CHECK_DRAFT_EMAIL", "CH01", frozenset({"E19"}), frozenset({"E20"}))
    projection, result = render(state, rules=(rule,), advanceable=("CH02",))
    assert projection["nextChapter"] == "CH02"
    assert "CH02로 이동" in result["answer"]
    assert result.get("revisitChapter") is None
    assert result["nextLocationId"] is None
    projection, _ = render(state, rules=(rule,))
    assert projection["nextChapter"] is None


def test_ch02_current_action_not_overwritten_by_future_gate():
    state = make_state(chapter="CH02", unlocked_chapters=["CH00", "CH01", "CH02"], evidence=("E11", "E20"))
    projection, result = render(state)
    assert result["nextLocationId"] == "album"
    assert "다음 필수 행동:" not in result["answer"]
    assert result.get("revisitChapter") is None
    assert projection["chapterReadiness"] is not None


@pytest.mark.parametrize("completed", [False, True])
def test_final_preparation_no_generic_failure(completed):
    state = make_state(chapter="CH04", unlocked_chapters=["CH00", "CH01", "CH02", "CH03", "CH04"],
                       evidence=("E14", "E16", "E18", "E29", "E30"), flags=(FINAL_FLAG,) if completed else ())
    projection, result = render(state)
    assert projection["finalPreparation"] is True
    assert "다음 행동을 찾지 못했습니다" not in result["answer"]
    assert ("사건 재구성을 완료했습니다" if completed else "사건 재구성 화면") in result["answer"]
    assert result["nextLocationId"] is None

from test_npc_chat_runtime import environment
