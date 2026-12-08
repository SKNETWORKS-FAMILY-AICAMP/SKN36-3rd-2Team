"""Issue #368 relationship synthesis and retry observability."""

import json
from dataclasses import replace
from types import SimpleNamespace

import pytest

import test_ch01_public_responses_p0 as public_fixtures
import crimescene.chat.npc_chat_runtime as runtime

from crimescene.chat.npc_approved_responses import (
    build_relationship_retry_plan,
    authorized_responses,
    load_approved_responses,
)
from crimescene.chat.npc_generative_synthesis import (
    parse_synthesis_candidate,
)
from crimescene.chat.npc_generative_validator import verify_synthesis
from crimescene.chat.npc_rag_service import NPCChatRAGResult
from crimescene.retriever.authorized_multisource_context import (
    AuthorizedMultisourceContext,
    AuthorizedMultisourceItem,
    _render_context,
)
from crimescene.retriever.npc_output_guard import (
    _is_plan_bound_to_context,
)

environment = public_fixtures.environment
generative_environment = public_fixtures.generative_environment
release = public_fixtures.release

QUESTION = "신기범과 무슨 사이인가요?"


@pytest.fixture
def relation_plan(release):
    state = public_fixtures.state("C08")

    plan, responses = public_fixtures.plan_for(
        release, "C08", QUESTION, state,
    )

    response = next(
        item
        for item in authorized_responses(
            responses, state, "C08"
        )
        if item.intent == "RELATIONSHIP"
    )

    unrelated = AuthorizedMultisourceItem(
        kind="chunk",
        item_id="other-point",
        source_id="K-C08-TEST",
        score=0.1,
        methods=("catalog",),
        content="저는 행사장 안에 있었습니다.",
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
        {"player_question": "행사장에 계셨나요?"}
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
                    payload, ensure_ascii=False,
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


def proposal(response, text):
    return json.dumps(
        {
            "segments": [{
                "text": text,
                "quotes": [{
                    "source_id": response.source_id,
                    "quote": response.text,
                }],
            }],
        },
        ensure_ascii=False,
    )


def test_relationship_retry_excludes_unrelated_sources(relation_plan):
    _, plan, _, response, claims = relation_plan

    result = build_relationship_retry_plan(plan, claims)

    assert result.source_ids == (response.source_id,)
    assert "K-C08-TEST" not in result.authorized_context.text
    assert response.text in result.authorized_context.text

    payload = json.loads(result.messages[1]["content"])

    assert "conversation_history" not in payload
    assert "[RELATIONSHIP RETRY]" in result.messages[0]["content"]
    assert _is_plan_bound_to_context(
        result, result.authorized_context,
    )

    assert "K-C08-TEST" in plan.source_ids


def test_retry_cannot_grant_unknown_claim(relation_plan):
    _, plan, _, _, _ = relation_plan

    result = build_relationship_retry_plan(
        plan,
        (("PUBLIC-UNKNOWN", "미승인 정보입니다.", True),),
    )

    assert result == plan


def test_retry_cannot_modify_approved_claim(relation_plan):
    _, plan, _, response, _ = relation_plan

    result = build_relationship_retry_plan(
        plan,
        ((response.source_id, "변경된 진술입니다.", False),),
    )

    assert result == plan


def test_nonrelationship_question_is_not_narrowed(relation_plan):
    _, plan, _, _, claims = relation_plan

    system, user = plan.messages
    payload = json.loads(user["content"])
    payload["player_question"] = "그날 어디에 있었나요?"

    other = replace(
        plan,
        messages=(
            system,
            {
                **user,
                "content": json.dumps(
                    payload, ensure_ascii=False,
                ),
            },
        ),
    )

    assert build_relationship_retry_plan(other, claims) == other


def test_system_perspective_rejected_before_llm_validation(
    relation_plan,
):
    _, plan, _, response, _ = relation_plan

    candidate = parse_synthesis_candidate(
        proposal(
            response,
            "신기범과의 관계를 말씀드릴 근거는 없습니다.",
        ),
        plan,
    )

    assert candidate is not None

    verified = verify_synthesis(
        plan,
        candidate,
        generate=lambda *a, **k: pytest.fail(
            "System perspective should be rejected locally"
        ),
    )

    assert verified is None


def test_relationship_retry_uses_llm_and_reports_actual_path(
    relation_plan,
    generative_environment,
    caplog,
):
    state, plan, responses, response, _ = relation_plan

    _, store, prepare, generator, verifier, _ = (
        generative_environment
    )

    store.select_npc(state, "C08")

    prepare.return_value = NPCChatRAGResult(
        "C08", (), plan,
    )

    answer = response.text

    generator.side_effect = [
        proposal(
            response,
            "신기범과의 관계를 말씀드릴 근거는 없습니다.",
        ),
        proposal(response, answer),
    ]

    verifier.return_value = (
        '{"segments":["SUPPORTED"],"overall":"PASS"}'
    )

    before = state.model_dump()

    turn = runtime.run_npc_chat(
        QUESTION,
        state=state,
        session_store=store,
        resources=SimpleNamespace(
            approved_responses=responses,
        ),
    )

    assert turn.reply.grounded
    assert turn.display_text == answer
    assert generator.call_count == 2
    assert verifier.call_count == 1

    retry_payload = json.loads(
        generator.call_args.args[0]
    )

    assert "K-C08-TEST" not in retry_payload["verified_context"]

    assert "[RELATIONSHIP RETRY]" in (
        generator.call_args.kwargs["system_prompt"]
    )

    assert "NPC_GENERATIVE_PATH path=GENERATED_RETRY" in caplog.text

    assert "NPC_APPROVED_CLAIM_FALLBACK" not in caplog.text

    assert state.model_dump() == before

    assert len(store.get_history(state, "C08")) == 1



def test_c08_invented_relationship_rejected(
    relation_plan,
    generative_environment,
    caplog,
):
    state, plan, responses, response, _ = relation_plan

    _, store, prepare, generator, verifier, _ = (
        generative_environment
    )

    store.select_npc(state, "C08")

    prepare.return_value = NPCChatRAGResult(
        "C08", (), plan,
    )

    generator.side_effect = [
        proposal(
            response,
            "신기범과 공동창업했습니다.",
        ),
        proposal(response, response.text),
    ]

    verifier.return_value = (
        '{"segments":["SUPPORTED"],"overall":"PASS"}'
    )

    turn = runtime.run_npc_chat(
        QUESTION,
        state=state,
        session_store=store,
        resources=SimpleNamespace(
            approved_responses=responses,
        ),
    )

    assert turn.reply.grounded
    assert turn.display_text == response.text
    assert "공동창업" not in turn.display_text
    assert generator.call_count == 2
    assert verifier.call_count == 1

    assert (
        "NPC_GENERATIVE_PATH path=GENERATED_RETRY"
        in caplog.text
    )
