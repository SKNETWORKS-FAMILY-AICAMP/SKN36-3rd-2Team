"""Issue #406: direct approved question context isolation."""

import json
from dataclasses import replace
from types import SimpleNamespace

import pytest

import test_ch01_public_responses_p0 as fixtures
import crimescene.chat.npc_chat_runtime as runtime

from crimescene.chat.npc_approved_responses import (
    approved_response_fallback,
    authorized_responses,
    build_approved_question_plan,
    build_relationship_retry_plan,
)

from crimescene.chat.npc_rag_service import NPCChatRAGResult

from crimescene.retriever.authorized_multisource_context import (
    AuthorizedMultisourceContext,
    AuthorizedMultisourceItem,
    _render_context,
)

from crimescene.retriever.npc_output_guard import (
    _is_plan_bound_to_context,
)

release = fixtures.release
environment = fixtures.environment
generative_environment = fixtures.generative_environment


def make_alibi_plan(release, question):
    state = fixtures.state("C02")

    plan, responses = fixtures.plan_for(
        release,
        "C02",
        question,
        state,
    )

    response = next(
        item
        for item in authorized_responses(
            responses,
            state,
            "C02",
        )
        if item.intent == "ALIBI"
    )

    unrelated = AuthorizedMultisourceItem(
        kind="chunk",
        item_id="issue406-unrelated",
        source_id="ISSUE406-UNRELATED",
        score=0.1,
        methods=("catalog",),
        content="UNRELATED_CONTEXT_SENTINEL",
        truth_status="character_claim",
    )

    items = (*plan.authorized_context.items, unrelated)

    context = AuthorizedMultisourceContext(
        items=items,
        text=_render_context(items),
    )

    system, user = plan.messages
    payload = json.loads(user["content"])

    payload["verified_context"] = context.text
    payload["conversation_history"] = [
        {"player_question": "이전 관계 질문"}
    ]

    plan = replace(
        plan,
        authorized_context=context,
        source_ids=tuple(item.source_id for item in items),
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

    claims = (
        (
            response.source_id,
            response.text,
            response.mandatory,
        ),
    )

    return state, plan, responses, response, claims


@pytest.mark.parametrize(
    "question",
    [
        "그날 밤 어디에 있었어요?",
        "그날 밤 어디 있었어?",
        "그날 밤 무엇을 하셨습니까?",
        "당시 어디 계셨나요?",
    ],
)
def test_alibi_uses_only_approved_claims(release, question):
    _, plan, responses, response, claims = make_alibi_plan(
        release,
        question,
    )

    result = build_approved_question_plan(plan, claims)

    assert result.source_ids == (response.source_id,)

    assert "ISSUE406-UNRELATED" not in result.source_ids

    assert (
        "UNRELATED_CONTEXT_SENTINEL"
        not in result.authorized_context.text
    )

    payload = json.loads(result.messages[1]["content"])

    assert "conversation_history" not in payload
    assert "[ALIBI CLAIM]" in result.messages[0]["content"]

    assert _is_plan_bound_to_context(
        result,
        result.authorized_context,
    )

    assert "ISSUE406-UNRELATED" in plan.source_ids

    fallback = approved_response_fallback(
        result,
        responses,
        question,
    )

    assert fallback is not None
    assert fallback.display_text == response.text


def test_existing_relationship_api_unchanged(release):
    _, plan, _, _, claims = make_alibi_plan(
        release,
        "그날 어디에 있었나요?",
    )

    assert build_relationship_retry_plan(
        plan,
        claims,
    ) == plan


def test_cannot_grant_unapproved_claim(release):
    _, plan, _, _, _ = make_alibi_plan(
        release,
        "그날 어디에 있었나요?",
    )

    result = build_approved_question_plan(
        plan,
        (("PUBLIC-UNKNOWN", "미승인 진술입니다.", True),),
    )

    assert result == plan


def test_cannot_modify_approved_claim(release):
    _, plan, _, response, _ = make_alibi_plan(
        release,
        "그날 어디에 있었나요?",
    )

    result = build_approved_question_plan(
        plan,
        (
            (
                response.source_id,
                "승인되지 않은 진술입니다.",
                True,
            ),
        ),
    )

    assert result == plan


def test_initial_generation_uses_isolated_alibi_context(
    release,
    generative_environment,
    caplog,
):
    question = "그날 어디에 있었나요?"

    state, plan, responses, response, _ = make_alibi_plan(
        release,
        question,
    )

    _, store, prepare, generator, verifier, _ = (
        generative_environment
    )

    store.select_npc(state, "C02")

    prepare.return_value = NPCChatRAGResult(
        "C02",
        (),
        plan,
    )

    generator.return_value = json.dumps({
        "segments": [{
            "text": response.text,
            "quotes": [{
                "source_id": response.source_id,
                "quote": response.text,
            }],
        }],
    }, ensure_ascii=False)

    verifier.return_value = (
        '{"segments":["SUPPORTED"],"overall":"PASS"}'
    )

    turn = runtime.run_npc_chat(
        question,
        state=state,
        session_store=store,
        resources=SimpleNamespace(
            approved_responses=responses,
        ),
    )

    assert turn.reply.grounded
    assert turn.display_text == response.text

    payload = json.loads(
        generator.call_args.args[0]
    )

    assert (
        "UNRELATED_CONTEXT_SENTINEL"
        not in payload["verified_context"]
    )

    assert "conversation_history" not in payload

    assert (
        "NPC_APPROVED_ALIBI_FIRST npc=C02"
        in caplog.text
    )

    generator.assert_called_once()
    verifier.assert_called_once()
