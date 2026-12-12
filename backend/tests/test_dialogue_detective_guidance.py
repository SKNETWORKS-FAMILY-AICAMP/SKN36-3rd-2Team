import pytest

from crimescene.chat.detective_investigation import (
    rule_based_guidance,
    try_verified_dialogue_reply,
)
from crimescene.scenario.dialogue_driven_policy import (
    ALIBI_CONFLICT_FLAG,
    detective_dialogue_progress,
)

from test_dialogue_alibi_conflict import (
    conflict_state,
    state_at,
)


def progress(state, protected=False, enabled=True):
    return detective_dialogue_progress(
        state,
        enabled=enabled,
        approved=True,
        transcripts_excluded=protected,
    )


def context(status, *, protected=False, evidence=True):
    return {
        "chapter": "CH03",
        "dialogueProgress": status,
        "testimonies": [],
        "transcriptsExcluded": protected,
        "evidence": [
            {
                "id": "E28",
                "title": "Test interview evidence",
                "body": "Test record",
                "relations": [],
            }
        ] if evidence else [],
    }


def test_initial_alibi_task():
    assert progress(state_at()) == "INITIAL_ALIBI_PENDING"


def test_no_task_for_legacy_session():
    assert progress(state_at(flags=[])) is None


def test_disabled_feature():
    assert progress(state_at(), enabled=False) is None


def test_missing_evidence_does_not_reveal_task():
    assert progress(conflict_state(acquired=False)) is None


def test_pending_witness_interview():
    state = conflict_state(presented=False, disclosed=False)

    assert progress(state) == "WITNESS_INTERVIEW_PENDING"


def test_presentation_without_disclosure_is_pending():
    assert progress(
        conflict_state(disclosed=False)
    ) == "WITNESS_INTERVIEW_PENDING"


def test_verified_interview():
    assert progress(
        conflict_state()
    ) == "WITNESS_INTERVIEW_VERIFIED"


def test_verified_conflict():
    state = conflict_state()
    state = state.model_copy(update={
        "flags": [*state.flags, ALIBI_CONFLICT_FLAG]
    })

    assert progress(state) == "ALIBI_CONFLICT_VERIFIED"


def test_protected_context_excludes_verified_testimony():
    state = conflict_state()
    state = state.model_copy(update={
        "flags": [*state.flags, ALIBI_CONFLICT_FLAG]
    })

    assert progress(state, protected=True) is None


def test_protected_context_can_show_pending_task():
    state = conflict_state(presented=False, disclosed=False)

    assert progress(
        state, protected=True
    ) == "WITNESS_INTERVIEW_PENDING"


def test_guidance_cites_only_collected_evidence():
    result = try_verified_dialogue_reply(
        context("WITNESS_INTERVIEW_PENDING"),
        "수사 계획",
    )

    assert "주청" in result["answer"]
    assert result["evidenceIds"] == ["E28"]


def test_conflict_is_not_guilt():
    result = try_verified_dialogue_reply(
        context("ALIBI_CONFLICT_VERIFIED"),
        "진술 모순 분석",
    )

    assert "일치하지 않습니다" in result["answer"]
    assert "범행을 확정할 수는 없습니다" in result["answer"]


@pytest.mark.parametrize(
    "status",
    [
        "WITNESS_INTERVIEW_VERIFIED",
        "ALIBI_CONFLICT_VERIFIED",
        "INITIAL_ALIBI_PENDING",
    ],
)
def test_protected_context_does_not_reveal_statements(status):
    assert try_verified_dialogue_reply(
        context(status, protected=True),
        "수사 계획",
    ) is None


def test_missing_evidence_cannot_be_cited():
    assert try_verified_dialogue_reply(
        context("ALIBI_CONFLICT_VERIFIED", evidence=False),
        "모순 확인",
    ) is None


def test_unrelated_questions_preserve_existing_pipeline():
    assert try_verified_dialogue_reply(
        context("WITNESS_INTERVIEW_PENDING"),
        "다른 질문입니다.",
    ) is None


def test_explicit_evidence_requests_preserved():
    assert try_verified_dialogue_reply(
        context("WITNESS_INTERVIEW_PENDING"),
        "E28 분석해 주세요.",
    ) is None


def test_conflict_counts_are_distinguished():
    result = try_verified_dialogue_reply(
        context("ALIBI_CONFLICT_VERIFIED"),
        "진술 모순 분석",
    )

    answer = result["answer"]

    assert "검증된 교차 면담 불일치: 1건" in answer
    assert "별도 분석: 일정 기록과 면담 이력" in answer
    assert "아래 집계에 포함하지 않습니다" in answer
    assert "직접 확인된 동일 명제 진술 상충: 0건" in answer
    assert "범행을 확정할 수는 없습니다" in answer
    assert result["evidenceIds"] == ["E28"]


def test_plan_does_not_add_conflict_report_heading():
    result = try_verified_dialogue_reply(
        context("ALIBI_CONFLICT_VERIFIED"),
        "수사 계획",
    )

    assert "검증된 교차 면담 불일치: 1건" in result["answer"]
    assert "별도 분석:" not in result["answer"]


def test_rule_based_guidance_handles_player_wording_without_llm():
    result = rule_based_guidance(
        context("WITNESS_INTERVIEW_PENDING"),
        "사진 속 인물 조사 어떻게 완료해?",
    )

    assert "주청" in result["answer"]
    assert result["evidenceIds"] == ["E28"]
