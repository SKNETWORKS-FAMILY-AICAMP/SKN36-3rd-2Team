"""Issue #330 - 시각 근거 및 생성 응답 검증."""

import json
from types import SimpleNamespace

import pytest

from crimescene.chat.npc_generative_synthesis import (
    SYNTHESIS_PROMPT,
)
from crimescene.chat.npc_generative_validator import (
    _build_validation_payload,
)
from crimescene.chat.npc_temporal_grounding import (
    clock_claims_supported,
    explicit_clock_times,
)


@pytest.mark.parametrize(
    "text, expected",
    [
        ("20시 28분", {(20, 28)}),
        ("20:28", {(20, 28)}),
        ("오후 8시 28분", {(20, 28)}),
        ("오전 12시 30분", {(0, 30)}),
        ("오후 12시 30분", {(12, 30)}),
        ("09:15 및 20:28", {(9, 15), (20, 28)}),
        ("기억나지 않습니다.", set()),
    ],
)
def test_clock_normalization(text, expected):
    assert explicit_clock_times(text) == frozenset(expected)


@pytest.mark.parametrize(
    "answer, sources, expected",
    [
        (
            "20시 28분에 이동했습니다.",
            ("시각에 관한 기록이 없습니다.",),
            False,
        ),
        (
            "오후 8시 28분입니다.",
            ("기록된 시각은 20:28입니다.",),
            True,
        ),
        (
            "20시 29분입니다.",
            ("기록된 시각은 20:28입니다.",),
            False,
        ),
        (
            "20:28과 21:35입니다.",
            ("기록된 시각은 20:28입니다.",),
            False,
        ),
        (
            "확인 가능한 기록이 없습니다.",
            (),
            True,
        ),
    ],
)
def test_clock_claim_support(answer, sources, expected):
    assert clock_claims_supported(
        answer, sources
    ) is expected


def build_candidate(answer, evidence):
    item = SimpleNamespace(
        source_id="TEST-SOURCE",
        content=evidence,
        truth_status=None,
    )

    plan = SimpleNamespace(
        authorized_context=SimpleNamespace(
            items=(item,),
        ),
        messages=[
            {"role": "system", "content": "test"},
            {
                "role": "user",
                "content": json.dumps({
                    "player_question": "당시 어디에 있었나요?"
                }),
            },
        ],
    )

    candidate = SimpleNamespace(
        segments=(
            SimpleNamespace(
                text=answer,
                quotes=(
                    SimpleNamespace(
                        source_id="TEST-SOURCE",
                        quote=evidence,
                    ),
                ),
            ),
        ),
    )

    return plan, candidate


def test_validator_rejects_unsupported_time():
    plan, candidate = build_candidate(
        "20시 28분에 이동했습니다.",
        "이동 시각은 기록되지 않았습니다.",
    )

    result = _build_validation_payload(
        plan,
        candidate,
        (),
        0,
    )

    assert result is None


def test_validator_accepts_supported_time_for_review():
    plan, candidate = build_candidate(
        "오후 8시 28분에 이동했습니다.",
        "20:28에 이동했습니다.",
    )

    result = _build_validation_payload(
        plan,
        candidate,
        (),
        0,
    )

    # 결정론적 검사를 통과하더라도
    # 기존 의미 검증 LLM의 최종 판정은 필요하다.
    assert result is not None
    assert len(result["segments"]) == 1


def test_validator_rejects_a_different_requested_year():
    plan, candidate = build_candidate(
        "2026년 컨디션을 확인했습니다.",
        "2026년 신기범 컨디션 확인 기록",
    )
    payload = json.loads(plan.messages[1]["content"])
    payload["game_time"] = {"requested_year": 2016}
    plan.messages[1]["content"] = json.dumps(payload)

    assert _build_validation_payload(
        plan,
        candidate,
        (),
        0,
    ) is None


def test_validator_accepts_a_matching_requested_year():
    plan, candidate = build_candidate(
        "2016년 학생 상담 기록입니다.",
        "2016년 학생 상담 기록",
    )
    payload = json.loads(plan.messages[1]["content"])
    payload["game_time"] = {"requested_year": 2016}
    plan.messages[1]["content"] = json.dumps(payload)

    assert _build_validation_payload(
        plan,
        candidate,
        (),
        0,
    ) is not None


def test_validator_preserves_non_temporal_response():
    plan, candidate = build_candidate(
        "당시 그곳에 있었습니다.",
        "당시 그곳에 있었습니다.",
    )

    assert _build_validation_payload(
        plan,
        candidate,
        (),
        0,
    ) is not None


def test_synthesis_prompt_temporal_contract():
    assert "승인된 게임 내부 기준 시점" in SYNTHESIS_PROMPT
    assert "실제 시스템 날짜" in SYNTHESIS_PROMPT
    assert "문서 서명 시각" in SYNTHESIS_PROMPT
    assert "출처에 없는 시간" in SYNTHESIS_PROMPT
