import logging
from unittest.mock import Mock

import pytest

from crimescene.chat import npc_chat_runtime as runtime
from crimescene.chat.llm_client import LLMProviderError
from crimescene.chat.npc_fallback import fallback_display
from crimescene.chat.npc_semantic_router import natural_refusal
from crimescene.chat.npc_rag_service import NPCChatRAGResult
from crimescene.chat.npc_session import NPCSessionStore
from crimescene.retriever.npc_response_gate import FALLBACK_REPLY
from crimescene.scenario.schemas.game_state import GamePhase

from test_npc_chat_runtime import (
    environment,
    make_blocked_plan,
    QUESTION,
)

NPC_IDS = tuple(f"C{i:02d}" for i in range(1, 11))


@pytest.mark.parametrize("npc", NPC_IDS)
def test_npc_fallback_is_character_specific(npc):
    assert fallback_display(
        npc, enabled=True
    ) == natural_refusal(npc)

    assert fallback_display(
        npc, enabled=False
    ) == FALLBACK_REPLY


def test_ten_distinct_fallbacks():
    assert len({
        fallback_display(npc, enabled=True)
        for npc in NPC_IDS
    }) == 10


@pytest.mark.parametrize("npc", NPC_IDS)
@pytest.mark.parametrize("adaptive", [False, True])
def test_independent_fallback_runtime(
    environment, monkeypatch, caplog, npc, adaptive
):
    monkeypatch.setenv(
        "CRIMESCENE_ENABLE_NPC_ADAPTIVE_REFUSAL",
        "true" if adaptive else "false",
    )

    monkeypatch.setenv(
        "CRIMESCENE_ENABLE_NPC_FALLBACK", "true"
    )
    monkeypatch.setenv(
        "CRIMESCENE_ENABLE_SEMANTIC_DIALOGUE", "false"
    )

    state, _, prepare = environment

    state = state.model_copy(update={
        "content_version": "case001_1120",
        "phase": GamePhase.INVESTIGATION,
        "unlocked_characters": [npc],
    })

    store = NPCSessionStore()
    store.select_npc(state, npc)

    prepare.return_value = NPCChatRAGResult(
        character_id=npc,
        history=(),
        reply_plan=make_blocked_plan(),
    )

    generate = Mock()

    with caplog.at_level(logging.INFO):
        turn = runtime.run_npc_chat(
            QUESTION,
            state=state,
            session_store=store,
            resources=None,
            generate=generate,
        )

    if adaptive:
        from crimescene.chat.npc_fallback import (
            FallbackReason,
            select_refusal_variant,
        )

        assert turn.display_text == select_refusal_variant(
            npc,
            reason=FallbackReason.NO_AUTHORIZED_CONTEXT,
        )
    else:
        assert turn.display_text == natural_refusal(npc)
    assert turn.reply.text == FALLBACK_REPLY
    assert not turn.reply.grounded
    assert turn.reply.source_ids == ()
    assert turn.exchange.display_text == turn.display_text

    assert "NO_AUTHORIZED_CONTEXT" in caplog.text

    generate.assert_not_called()

    if adaptive:
        second = runtime.run_npc_chat(
            QUESTION,
            state=state,
            session_store=store,
            resources=None,
            generate=generate,
        )

        assert second.display_text != turn.display_text

        history = store.get_history(state, npc)

        assert len(history) == 2
        assert history[0].display_text == turn.display_text
        assert history[1].display_text == second.display_text

        generate.assert_not_called()



def test_provider_failure_preserves_http_error(
    environment, caplog
):
    state, store, _ = environment

    generate = Mock(
        side_effect=LLMProviderError(
            "PRIVATE_PROVIDER_SENTINEL",
            status_code=503,
        )
    )

    with caplog.at_level(logging.INFO):
        with pytest.raises(LLMProviderError) as caught:
            runtime.run_npc_chat(
                QUESTION,
                state=state,
                session_store=store,
                resources=None,
                generate=generate,
            )

    assert caught.value.status_code == 503
    assert "PROVIDER_ERROR" in caplog.text
    assert "PRIVATE_PROVIDER_SENTINEL" not in caplog.text

    generate.assert_called_once()

    assert store.get_history(state, "C01") == ()


def test_live_first_question_recall_runtime(
    environment, monkeypatch,
):
    monkeypatch.setenv(
        "CRIMESCENE_ENABLE_NPC_LONG_TERM_MEMORY", "true"
    )
    monkeypatch.setenv(
        "CRIMESCENE_ENABLE_NPC_FALLBACK", "true"
    )
    monkeypatch.setenv(
        "CRIMESCENE_ENABLE_SEMANTIC_DIALOGUE", "false"
    )

    state, _, prepare = environment

    state = state.model_copy(update={
        "content_version": "case001_1120",
        "phase": GamePhase.INVESTIGATION,
        "unlocked_characters": ["C01"],
    })

    store = NPCSessionStore()
    store.select_npc(state, "C01")

    prepare.return_value = NPCChatRAGResult(
        character_id="C01",
        history=(),
        reply_plan=make_blocked_plan(),
    )

    generate = Mock()

    runtime.run_npc_chat(
        "평소 어떤 업무를 담당하셨나요?",
        state=state,
        session_store=store,
        resources=None,
        generate=generate,
    )

    turn = runtime.run_npc_chat(
        "제가 처음에 무슨 질문을 했나요?",
        state=state,
        session_store=store,
        resources=None,
        generate=generate,
    )

    assert "제가 어떤 업무를 담당하는지" in turn.display_text
    assert not turn.reply.grounded
    assert turn.reply.source_ids == ()
    assert len(store.get_history(state, "C01")) == 2

    generate.assert_not_called()
