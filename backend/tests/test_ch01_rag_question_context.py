"""실제 RAG 연결부에서 표현·게임 날짜 전달과 권한 입력을 검증한다."""

import json
from dataclasses import replace

import pytest
from crimescene.retriever.npc_response_gate import NPCReplyPlan
from test_npc_rag_service import environment as base_environment
from test_npc_rag_service import prepare


@pytest.fixture
def environment(monkeypatch):
    return base_environment.__wrapped__(monkeypatch)


@pytest.mark.parametrize("question", ["어제 뭐 했어?", "어제 무엇을 하셨나요?"])
def test_normalization_reaches_search_and_generation(environment, question):
    env = environment
    env.state = env.state.model_copy(
        update={
            "content_version": "case001_1120",
            "current_chapter": "CH01",
            "unlocked_chapters": ["CH00", "CH01"],
        }
    )
    env.resources = replace(
        env.resources, content_version="case001_1120", ch01_reference_date="2026-10-17"
    )
    env.gate.return_value = NPCReplyPlan(
        can_call_llm=True,
        fallback_reply=None,
        source_ids=(),
        messages=(
            {"role": "system", "content": "test"},
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "player_question": "어제 무엇을 했나요?",
                        "verified_context": "test",
                    }
                ),
            },
        ),
    )
    before = env.state.model_dump()
    result = prepare(env, question)
    assert env.search.call_args.args[0] == "어제 무엇을 했나요?"
    vector_query = env.search.call_args.kwargs["vector_query"]
    assert "2026-10-16" in vector_query
    assert "10월 16일" in vector_query
    assert env.gate.call_args.args[0] == "어제 무엇을 했나요?"
    assert env.search.call_args.kwargs["state"] is env.state
    payload = json.loads(result.reply_plan.messages[1]["content"])
    assert payload["game_time"]["requested_date"] == "2026-10-16"
    assert env.state.model_dump() == before


def test_no_date_added_to_blocked_plan(environment):
    env = environment
    env.state = env.state.model_copy(
        update={"content_version": "case001_1120", "current_chapter": "CH01"}
    )
    env.resources = replace(
        env.resources, content_version="case001_1120", ch01_reference_date="2026-10-17"
    )
    result = prepare(env, "어제 뭐 했어?")
    assert not result.reply_plan.can_call_llm
    assert result.reply_plan.messages == ()
