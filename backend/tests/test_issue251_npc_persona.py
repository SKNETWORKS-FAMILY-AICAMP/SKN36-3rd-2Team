"""Issue #251 - Context-aware NPC persona regression."""

from unittest.mock import Mock

import pytest

from crimescene.chat import npc_chat_runtime as runtime
from crimescene.chat import npc_semantic_router as router
from crimescene.chat.npc_semantic_router import (
    SemanticRoute,
    build_semantic_social_reply,
    is_approved_semantic_social_reply,
)
from crimescene.chat.npc_session import NPCSessionStore
from crimescene.scenario.schemas.game_state import GamePhase

from test_npc_chat_runtime import make_state


NPC_IDS = tuple(f"C{i:02d}" for i in range(1, 11))


@pytest.mark.parametrize("character_id", NPC_IDS)
@pytest.mark.parametrize(
    "route",
    [SemanticRoute.GREETING, SemanticRoute.TALK],
)
def test_repeated_social_reply_varies(character_id, route):
    first = build_semantic_social_reply(character_id, route)

    second = build_semantic_social_reply(
        character_id,
        route,
        previous_reply=first,
    )

    third = build_semantic_social_reply(
        character_id,
        route,
        previous_reply=second,
    )

    assert first
    assert second
    assert first != second
    assert third == first


@pytest.mark.parametrize("character_id", NPC_IDS)
def test_social_variants_are_approved(character_id):
    state = make_state().model_copy(
        update={
            "content_version": "case001_1120",
            "phase": GamePhase.INVESTIGATION,
            "unlocked_characters": [character_id],
        }
    )

    for route in (SemanticRoute.GREETING, SemanticRoute.TALK):
        first = build_semantic_social_reply(character_id, route)

        alternate = build_semantic_social_reply(
            character_id,
            route,
            previous_reply=first,
        )

        assert is_approved_semantic_social_reply(
            character_id, alternate, state=state
        )

    assert not is_approved_semantic_social_reply(
        character_id,
        "PRIVATE_CASE_SENTINEL",
        state=state,
    )


@pytest.mark.parametrize("character_id", NPC_IDS)
def test_untrusted_history_is_not_reflected(character_id):
    reply = build_semantic_social_reply(
        character_id,
        SemanticRoute.TALK,
        previous_reply="PRIVATE_CASE_SENTINEL",
    )

    assert "PRIVATE_CASE_SENTINEL" not in reply

    assert reply == build_semantic_social_reply(
        character_id,
        SemanticRoute.TALK,
    )


@pytest.mark.parametrize("character_id", NPC_IDS)
@pytest.mark.parametrize(
    "route",
    [
        SemanticRoute.BLOCKED,
        SemanticRoute.INVESTIGATION,
        SemanticRoute.IDENTITY,
        SemanticRoute.RELATIONSHIP,
    ],
)
def test_protected_routes_remain_unchanged(character_id, route):
    assert build_semantic_social_reply(
        character_id,
        route,
        previous_reply="PRIVATE_CASE_SENTINEL",
    ) is None


@pytest.mark.parametrize("character_id", NPC_IDS)
def test_runtime_repeated_dialogue(monkeypatch, character_id):
    monkeypatch.setenv(
        "CRIMESCENE_ENABLE_SEMANTIC_DIALOGUE", "true"
    )
    monkeypatch.setenv(
        "CRIMESCENE_ENABLE_SEMANTIC_FAST_PATH", "true"
    )

    provider = Mock(return_value="TALK")
    monkeypatch.setattr(router, "generate_response", provider)

    prepare = Mock()
    monkeypatch.setattr(runtime, "prepare_npc_chat_rag", prepare)

    state = make_state().model_copy(
        update={
            "content_version": "case001_1120",
            "phase": GamePhase.INVESTIGATION,
            "unlocked_characters": [character_id],
        }
    )

    before = state.model_dump_json()

    store = NPCSessionStore()
    store.select_npc(state, character_id)

    generator = Mock()

    first = runtime.run_npc_chat(
        "어, 안녕. 잠깐 시간 돼요?",
        state=state,
        session_store=store,
        resources=None,
        generate=generator,
    )

    second = runtime.run_npc_chat(
        "저랑 얘기 좀 할래요?",
        state=state,
        session_store=store,
        resources=None,
        generate=generator,
    )

    assert first.reply.text != second.reply.text

    for turn in (first, second):
        assert not turn.reply.grounded
        assert not turn.reply.source_ids
        assert turn.character_id == character_id

        assert is_approved_semantic_social_reply(
            character_id,
            turn.reply.text,
            state=state,
        )

    assert len(store.get_history(state, character_id)) == 2
    assert state.model_dump_json() == before

    provider.assert_not_called()
    prepare.assert_not_called()
    generator.assert_not_called()


def test_unknown_npc_is_not_supported():
    assert build_semantic_social_reply(
        "C99",
        SemanticRoute.TALK,
    ) is None
