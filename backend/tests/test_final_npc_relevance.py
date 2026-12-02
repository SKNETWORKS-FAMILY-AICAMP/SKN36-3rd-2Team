from dataclasses import replace
from unittest.mock import Mock

import pytest

from crimescene.chat import npc_semantic_router as router
from crimescene.chat import npc_rag_service as rag

from test_npc_rag_service import environment


@pytest.mark.parametrize(
    "question,expected",
    [
        ("누구세요?", router.SemanticRoute.IDENTITY),
        ("자기소개 해주세요.", router.SemanticRoute.IDENTITY),
        (
            "피해자와 어떤 관계였나요?",
            router.SemanticRoute.RELATIONSHIP,
        ),
    ],
)
def test_investigation_fast_path(monkeypatch, question, expected):
    monkeypatch.setenv(
        "CRIMESCENE_ENABLE_SEMANTIC_FAST_PATH", "true"
    )

    provider = Mock()
    monkeypatch.setattr(router, "generate_response", provider)

    result = router.classify_semantic_route(
        question,
        (),
        current_revision=0,
    )

    assert result is expected
    provider.assert_not_called()


def test_complex_question_still_uses_semantic_model(monkeypatch):
    monkeypatch.setenv(
        "CRIMESCENE_ENABLE_SEMANTIC_FAST_PATH", "true"
    )

    provider = Mock(return_value="INVESTIGATION")
    monkeypatch.setattr(router, "generate_response", provider)

    result = router.classify_semantic_route(
        "직업과 사건 당일 마지막으로 있었던 장소를 알려주세요.",
        (),
        current_revision=0,
    )

    assert result is router.SemanticRoute.INVESTIGATION
    provider.assert_called_once()


def prepare_expanded(env, question, **kwargs):
    state = env.state.model_copy(
        update={"content_version": "case001_1120"}
    )

    resources = replace(
        env.resources,
        content_version="case001_1120",
    )

    env.store.select_npc(state, "C01")

    return rag.prepare_npc_chat_rag(
        question,
        state=state,
        session_store=env.store,
        resources=resources,
        use_memory_context=True,
        **kwargs,
    )


def test_memory_expands_only_vector_query(
    environment, monkeypatch
):
    question = "왜요?"
    anchor = "피해자와 어떤 관계였나요?"

    monkeypatch.setattr(
        rag,
        "build_memory_search_query",
        lambda *args, **kwargs: f"{anchor} {question}",
    )

    prepare_expanded(environment, question)

    call = environment.search.call_args

    assert call.args[0] == question
    assert call.kwargs["vector_query"] == f"{question} {anchor}"
    assert environment.gate.call_args.args[0] == question


def test_semantic_suffix_preserves_original_question(
    environment,
):
    question = "어떤 사이였나요?"
    suffix = "신기범 피해자와 현재 인물의 관계"

    prepare_expanded(
        environment,
        question,
        semantic_vector_suffix=suffix,
    )

    call = environment.search.call_args

    assert call.args[0] == question
    assert call.kwargs["vector_query"] == f"{question} {suffix}"


def test_oversized_expansion_is_not_sent(
    environment, monkeypatch
):
    question = "왜요?"
    anchor = "가" * 201

    monkeypatch.setattr(
        rag,
        "build_memory_search_query",
        lambda *args, **kwargs: f"{anchor} {question}",
    )

    prepare_expanded(environment, question)

    call = environment.search.call_args

    assert call.args[0] == question
    assert "vector_query" not in call.kwargs
