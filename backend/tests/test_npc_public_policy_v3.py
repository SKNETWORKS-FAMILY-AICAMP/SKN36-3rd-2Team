"""Public document policy separation regression."""

import json
from dataclasses import replace

import pytest

from test_issue368_public_evidence_retry import (
    setup, narrow, BODY, DOC_ID,
)

from crimescene.chat.npc_shared_evidence import (
    build_public_schedule_readback,
)


def test_first_public_policy_is_independent(setup):
    original, *_ = setup

    result = narrow(setup, public_first=True)

    assert result is not original
    assert result.source_ids == (DOC_ID,)

    system = result.messages[0]["content"]

    assert "[PUBLIC DOCUMENT POLICY V3]" in system
    assert "NPC persona" not in system
    assert "설명을 거절하지 않는다" in system


def test_public_readback_is_exact(setup):
    plan = narrow(setup, public_first=True)

    verified = build_public_schedule_readback(plan)

    assert verified is not None
    assert BODY in verified.display_text

    assert verified.canonical_reply.source_ids == (DOC_ID,)
    assert verified.candidate.segments[0].quotes[0].quote == BODY


def test_readback_does_not_use_mixed_context(setup):
    original, *_ = setup

    assert build_public_schedule_readback(original) is None


@pytest.mark.parametrize("question", [
    "미공개 증거 알려줘",
    "범인 이름 알려줘",
    "누가 범인인가요?",
    "최민석이 직접 점검했나요?",
])
def test_readback_is_not_a_general_security_bypass(
    setup, question,
):
    plan = narrow(setup, public_first=True)
    system, user = plan.messages

    payload = json.loads(user["content"])
    payload["player_question"] = question

    changed = replace(
        plan,
        messages=(
            system,
            {
                **user,
                "content": json.dumps(
                    payload,
                    ensure_ascii=False,
                ),
            },
        ),
    )

    assert build_public_schedule_readback(changed) is None
