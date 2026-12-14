import pytest

from crimescene.api.investigation_http import ACTION_CANDIDATES
from crimescene.chat.detective_investigation import (
    build_investigation_guide,
    rule_based_guidance,
)
from crimescene.scenario.game_progress import create_initial_state
from crimescene.scenario.investigation_progress import (
    InferenceRule,
    ObjectiveRule,
)
from crimescene.scenario.schemas.game_state import GamePhase, GameState


PHOTO_RULE = ObjectiveRule(
    objective_id="OBJ_CHECK_REFLECTION",
    chapter="CH03",
    required_evidence=frozenset({"E24"}),
    target_evidence=frozenset({"E28"}),
)

ALIBI_INFERENCE = InferenceRule(
    rule_id="LINK-999",
    inference_id="INF_TEST_ALIBI_COMPARE",
    chapter="CH03",
    evidence_ids=frozenset({"E24", "E28"}),
)


def make_state(*evidence, unlocked=("C01", "C06"), presented=None, cards=()):
    initial = create_initial_state(
        "phase3-photo-guide",
        content_version="case001_1120",
    )
    return GameState.model_validate({
        **initial.model_dump(),
        "phase": GamePhase.INVESTIGATION,
        "current_chapter": "CH03",
        "unlocked_chapters": ["CH00", "CH01", "CH02", "CH03"],
        "unlocked_characters": list(unlocked),
        "evidence": {
            eid: {"stage": "found"}
            for eid in evidence
        },
        "presented": presented or {},
        "disclosed_cards": list(cards),
    })


def guide(state, *, dialogue=False):
    return build_investigation_guide(
        state,
        objective_rules=(PHOTO_RULE,),
        inference_rules=(ALIBI_INFERENCE,),
        action_candidates=ACTION_CANDIDATES,
        approved_action_ids=frozenset(ACTION_CANDIDATES),
        dialogue_only_actions=frozenset({"inspect-e28-a"}),
        dialogue_mode=dialogue,
        npc_names={"C06": "주청"},
        objective_labels={"OBJ_CHECK_REFLECTION": "사진 속 인물 조사"},
    )


@pytest.mark.parametrize(
    ("evidence", "expected"),
    [
        ((), "출입카드 기록 조사"),
        (("E23",), "행사 촬영본 확인"),
            (("E23", "E24"), "통합 관제 기록 조회"),
    ],
)
def test_photo_goal_resolves_public_field_prerequisites(evidence, expected):
    result = guide(make_state(*evidence))

    assert result["objectiveStatus"] in {"LOCKED", "ACTIVE"}
    assert result["step"]["actionLabel"] == expected
    assert result["step"]["kind"] == "FIELD"


def test_photo_goal_routes_to_c06_dialogue_after_e24_e25():
    result = guide(make_state("E23", "E24", "E25"), dialogue=True)

    assert result["step"]["kind"] == "NPC_DIALOGUE"
    assert result["step"]["characterName"] == "주청"
    assert result["step"]["location"] == "면담실"

    response = rule_based_guidance(
        {"investigationGuide": result},
        "사진을 찾았는데 왜 목표가 안 끝나?",
    )

    assert "주청" in response["answer"]
    assert "질문" in response["answer"]
    assert "E28" not in response["answer"]
    assert response["evidenceIds"] == ["E24", "E25"]


def test_locked_c06_is_not_recommended_as_an_available_action():
    result = guide(make_state(
        "E23", "E24", "E25", unlocked=("C01",)
    ))

    assert result["step"]["kind"] == "BLOCKED"
    assert "관련 인물" in result["step"]["reason"]


def test_non_dialogue_mode_keeps_the_approved_npc_action_path():
    result = guide(make_state("E23", "E24", "E25"), dialogue=False)

    assert result["step"]["kind"] == "NPC_ACTION"
    assert result["step"]["characterId"] == "C06"


def test_photo_goal_completion_is_separate_from_followup_interview():
    pending = guide(make_state("E23", "E24", "E25", "E28"))
    assert pending["objectiveStatus"] == "COMPLETED"
    assert pending["followupInterview"] is True

    response = rule_based_guidance(
        {"investigationGuide": pending},
        "주청에게 이미 물어봤는데?",
    )
    assert "후속 진술" in response["answer"]

    completed = guide(make_state(
        "E23", "E24", "E25", "E28",
        presented={"C06": ["E28"]},
        cards=("K-C06-02",),
    ))
    assert completed["objectiveStatus"] == "COMPLETED"
    assert completed["followupInterview"] is False


def test_approved_comparison_only_uses_collected_evidence():
    result = guide(make_state("E23", "E24", "E25", "E28"))

    assert result["comparisons"] == [("E24", "E28")]

    response = rule_based_guidance(
        {"investigationGuide": result},
        "어떤 자료를 비교해야 해?",
    )
    assert "행사 촬영본 + 알리바이 기록" in response["answer"]
    assert "출입카드 기록" not in response["answer"]

    invalid_shape = rule_based_guidance(
        {"investigationGuide": result},
        "E21, E23, E24를 왜 비교해도 새로운 결과가 없어?",
    )
    assert "행사 촬영본 + 알리바이 기록" in invalid_shape["answer"]
    assert invalid_shape["evidenceIds"] == ["E24", "E28"]


def test_completed_comparison_is_not_recommended_again():
    state = make_state("E23", "E24", "E25", "E28")
    state = GameState.model_validate({
        **state.model_dump(),
        "flags": ["INF_TEST_ALIBI_COMPARE"],
    })

    result = guide(state)

    assert result["comparisons"] == []


def test_comparison_requires_its_approved_flags():
    gated = InferenceRule(
        rule_id="LINK-998",
        inference_id="INF_TEST_GATED_COMPARE",
        chapter="CH03",
        evidence_ids=frozenset({"E24", "E28"}),
        required_flags=frozenset({"ACT_APPROVED_COMPARE"}),
    )
    state = make_state("E23", "E24", "E25", "E28")

    result = build_investigation_guide(
        state,
        objective_rules=(PHOTO_RULE,),
        inference_rules=(gated,),
        action_candidates=ACTION_CANDIDATES,
        approved_action_ids=frozenset(ACTION_CANDIDATES),
    )

    assert result["comparisons"] == []


def test_e29_guide_navigates_to_existing_office_hotspot():
    rule = ObjectiveRule(
        objective_id="OBJ_E29_FOLLOWUP",
        chapter="CH04",
        required_evidence=frozenset({"E26", "E28"}),
        target_evidence=frozenset({"E29"}),
    )
    state = make_state("E20", "E26", "E28", unlocked=("C01", "C06"))
    state = GameState.model_validate({
        **state.model_dump(),
        "current_chapter": "CH04",
        "unlocked_chapters": ["CH00", "CH01", "CH02", "CH03", "CH04"],
        "flags": ["ACT_AUDIT_LOG_ACCESS_VERIFIED", "INF_POST_EVENT_DELETE"],
    })

    result = build_investigation_guide(
        state,
        objective_rules=(rule,),
        inference_rules=(),
        action_candidates=ACTION_CANDIDATES,
        approved_action_ids=frozenset({"inspect-e29-a"}),
        objective_labels={"OBJ_E29_FOLLOWUP": "보존 자료 확인"},
    )

    assert result["step"]["actionLabel"] == "보존 자료 확인"
    assert result["step"]["location"] == "2층 신기범 사무실"
    assert result["step"]["locationId"] == "office"
