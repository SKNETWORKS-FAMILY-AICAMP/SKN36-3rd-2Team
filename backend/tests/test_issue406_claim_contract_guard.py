"""Issue #406-G: deterministic public claim contract protection."""

import json
from dataclasses import replace
from types import SimpleNamespace

import pytest

import crimescene.chat.npc_chat_runtime as runtime
import test_ch01_public_responses_p0 as fixtures

from crimescene.chat.npc_approved_responses import (
    authorized_responses,
    bind_approved_responses,
    load_approved_responses,
)
from crimescene.chat.npc_claim_contract_guard import (
    validate_direct_claims,
)
from crimescene.chat.npc_rag_service import NPCChatRAGResult
from crimescene.retriever.npc_response_gate import NPCReplyPlan


release = fixtures.release
environment = fixtures.environment
generative_environment = fixtures.generative_environment


CASES = [
    (
        "C01",
        "K-C01-07",
        "ALIBI",
        "저는 1층 행사장에 있었습니다.",
        "20:28 이후 1층 행사장에 있었습니다.",
    ),
    (
        "C01",
        "K-C01-01",
        "RELATIONSHIP",
        "저는 후원 재단 이사장이자 옛 교사로 이번 동창회에 참석했습니다.",
        "행사장에 있었습니다.",
    ),
    (
        "C02",
        "K-C02-05",
        "ALIBI",
        "행사장에 있었습니다. 계속 주청 씨 곁에 있었고요.",
        "행사장에 있었습니다.",
    ),
    (
        "C04",
        "K-C04-01",
        "RELATIONSHIP",
        "제 회사가 행사 보안을 협찬했고, 저는 그날 보안 총괄을 맡았습니다.",
        "신기범과 보안 회사를 함께 만든 공동창업자입니다.",
    ),
    (
        "C04",
        "K-C04-01",
        "RELATIONSHIP",
        "제 회사가 행사 보안을 협찬했고, 저는 그날 보안 총괄을 맡았습니다.",
        "신기범과 공동창업했고 행사 보안 총괄도 맡았습니다.",
    ),
    (
        "C04",
        "K-C04-06",
        "ALIBI",
        "21시 18분에 로비에 있었습니다. 위에서 무슨 소리가 났다고 이야기했습니다.",
        "행사장에 있었습니다.",
    ),
    (
        "C05",
        "K-C05-01",
        "RELATIONSHIP",
        "동창으로 참석했어요. 저는 지금 의사로 일하고 있어요.",
        "신기범 씨의 컨디션을 확인했습니다.",
    ),
    (
        "C05",
        "K-C05-01",
        "RELATIONSHIP",
        "동창으로 참석했어요. 저는 지금 의사로 일하고 있어요.",
        "동창으로 참석했습니다.",
    ),
    (
        "C07",
        "K-C07-01",
        "RELATIONSHIP",
        "동창으로 참석했어요. 저는 물류하고 전시 쪽 회사의 후계자고요.",
        "제 회사가 소포를 운송했어요.",
    ),
]


@pytest.mark.parametrize(
    "npc,card,intent,approved,invalid",
    CASES,
)
def test_known_regression_rejected(
    npc, card, intent, approved, invalid
):
    source_id = f"PUBLIC-{card}-{intent}"
    claims = ((source_id, approved, npc == "C02"),)

    assert validate_direct_claims(approved, claims)
    assert not validate_direct_claims(invalid, claims)


@pytest.mark.parametrize(
    "npc,card,intent,approved,invalid",
    CASES,
)
def test_failed_generation_recovers_approved_speech(
    release,
    generative_environment,
    caplog,
    npc,
    card,
    intent,
    approved,
    invalid,
):
    _, store, prepare, generator, verifier, _ = (
        generative_environment
    )

    current = fixtures.state(npc)
    store.select_npc(current, npc)

    # Use real public speech from the verified manifest audit
    # with synthetic private backing; never copy private cards.
    template = load_approved_responses(*release)[0]

    response = replace(
        template,
        source_id=f"PUBLIC-{card}-{intent}",
        card_id=card,
        character_id=npc,
        intent=intent,
        text=approved,
        chapters=("CH01",),
        max_stage=1,
        mandatory=(npc == "C02"),
        policy=template.policy.model_copy(update={
            "required_character": npc,
            "required_npc_stage": 1,
        }),
    )

    question = (
        "신기범과 무슨 사이인가요?"
        if intent == "RELATIONSHIP"
        else "그날 밤 어디에 있었어요?"
    )

    permitted = authorized_responses(
        (response,),
        current,
        npc,
    )

    assert permitted == (response,)

    plan = bind_approved_responses(
        NPCReplyPlan(False, "refusal", (), ()),
        permitted,
        question=question,
        system_prompt="NPC",
    )

    prepare.return_value = NPCChatRAGResult(
        npc,
        (),
        plan,
    )

    generator.return_value = json.dumps({
        "segments": [{
            "text": invalid,
            "quotes": [{
                "source_id": response.source_id,
                "quote": response.text,
            }],
        }],
    }, ensure_ascii=False)

    # Even a permissive model validator must not accept
    # a deterministically rejected claim.
    verifier.return_value = (
        '{"segments":["SUPPORTED"],"overall":"PASS"}'
    )

    before = current.model_dump()

    turn = runtime.run_npc_chat(
        question,
        state=current,
        session_store=store,
        resources=SimpleNamespace(
            approved_responses=(response,),
        ),
    )

    assert turn.reply.grounded
    assert turn.display_text == approved
    assert turn.display_text != invalid

    assert "NPC_DIRECT_CLAIM_REJECTED" in caplog.text
    assert "path=APPROVED_FALLBACK" in caplog.text

    assert generator.call_count == 2
    verifier.assert_not_called()

    assert current.model_dump() == before


def test_exact_lie_cannot_append_additional_claim():
    approved = "행사장에 있었습니다. 계속 주청 씨 곁에 있었고요."

    claims = (
        ("PUBLIC-K-C02-05-ALIBI", approved, True),
    )

    assert not validate_direct_claims(
        approved + " 사실은 다른 곳에도 갔습니다.",
        claims,
    )


def test_guard_does_not_grant_access():
    assert validate_direct_claims(
        "일반적인 응답입니다.",
        (),
    )

    # No matching source means no claim-specific rule.
    assert validate_direct_claims(
        "일반적인 응답입니다.",
        (("UNRELATED-TEST", "테스트", False),),
    )


@pytest.mark.parametrize("stage", [2, 3, 4])
def test_initial_lie_not_authorized_after_stage_change(
    release,
    stage,
):
    current = fixtures.state("C02")

    current = current.model_copy(update={
        "npc_stages": {"C02": stage},
    })

    permitted = authorized_responses(
        load_approved_responses(*release),
        current,
        "C02",
    )

    assert permitted == ()


def test_valid_natural_paraphrase_is_allowed():
    claims = (
        (
            "PUBLIC-K-C04-06-ALIBI",
            "21시 18분에 로비에 있었습니다.",
            False,
        ),
    )

    assert validate_direct_claims(
        "그때 21:18에는 제가 로비에 있었어요.",
        claims,
    )
