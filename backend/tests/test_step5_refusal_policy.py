import pytest

from crimescene.chat.npc_fallback import (
    FallbackReason,
    contextual_refusals,
    select_refusal_variant,
)
from crimescene.chat.npc_history_display import (
    is_valid_stored_display,
)
from crimescene.retriever.npc_response_gate import FALLBACK_REPLY


CHARACTERS = [f"C{i:02d}" for i in range(1, 11)]


@pytest.mark.parametrize("character_id", CHARACTERS)
def test_refusal_variation(character_id):
    history = []

    for _ in range(4):
        reply = select_refusal_variant(
            character_id,
            reason=FallbackReason.PROTECTED_REQUEST,
            recent_displays=history,
        )

        assert reply in contextual_refusals(character_id)
        assert reply not in history

        history.append(reply)

    next_reply = select_refusal_variant(
        character_id,
        reason=FallbackReason.PROTECTED_REQUEST,
        recent_displays=history,
    )

    assert next_reply == history[0]


@pytest.mark.parametrize("character_id", CHARACTERS)
@pytest.mark.parametrize("reason", [
    FallbackReason.PROTECTED_REQUEST,
    FallbackReason.NO_AUTHORIZED_CONTEXT,
    FallbackReason.RELEVANCE_REJECTED,
    FallbackReason.GROUNDING_REJECTED,
])
def test_refusal_display_validation(character_id, reason):
    reply = select_refusal_variant(
        character_id,
        reason=reason,
    )

    assert is_valid_stored_display(
        FALLBACK_REPLY,
        (),
        character_id,
        reply,
    )


def test_history_cannot_inject_refusal_text():
    injected = "UNTRUSTED_HISTORY_CONTENT"

    reply = select_refusal_variant(
        "C01",
        reason=FallbackReason.PROTECTED_REQUEST,
        recent_displays=[injected],
    )

    assert injected not in reply
    assert reply in contextual_refusals("C01")


def test_provider_error_keeps_existing_fallback():
    assert select_refusal_variant(
        "C01",
        reason=FallbackReason.PROVIDER_ERROR,
    ) == FALLBACK_REPLY


def test_arbitrary_display_is_rejected():
    assert not is_valid_stored_display(
        FALLBACK_REPLY,
        (),
        "C01",
        "UNAPPROVED_CASE_INFORMATION",
    )


def test_adaptive_fallback_display_uses_history(monkeypatch):
    from crimescene.chat.npc_fallback import fallback_display

    monkeypatch.setenv(
        "CRIMESCENE_ENABLE_NPC_ADAPTIVE_REFUSAL",
        "true",
    )

    first = fallback_display(
        "C01",
        enabled=True,
        reason=FallbackReason.PROTECTED_REQUEST,
    )

    second = fallback_display(
        "C01",
        enabled=True,
        reason=FallbackReason.PROTECTED_REQUEST,
        recent_displays=[first],
    )

    assert first != second
    assert first in contextual_refusals("C01")
    assert second in contextual_refusals("C01")


def test_adaptive_fallback_disabled_is_compatible(monkeypatch):
    from crimescene.chat.npc_fallback import fallback_display
    from crimescene.chat.npc_semantic_router import natural_refusal

    monkeypatch.setenv(
        "CRIMESCENE_ENABLE_NPC_ADAPTIVE_REFUSAL",
        "false",
    )

    assert fallback_display(
        "C01",
        enabled=True,
        reason=FallbackReason.PROTECTED_REQUEST,
    ) == natural_refusal("C01")


def test_adaptive_fallback_preserves_disabled_persona(monkeypatch):
    from crimescene.chat.npc_fallback import fallback_display

    monkeypatch.setenv(
        "CRIMESCENE_ENABLE_NPC_ADAPTIVE_REFUSAL",
        "true",
    )

    assert fallback_display(
        "C01",
        enabled=False,
        reason=FallbackReason.PROTECTED_REQUEST,
    ) == FALLBACK_REPLY


@pytest.mark.parametrize("reason", [
    FallbackReason.NO_AUTHORIZED_CONTEXT,
    FallbackReason.RELEVANCE_REJECTED,
    FallbackReason.PROTECTED_REQUEST,
    FallbackReason.GROUNDING_REJECTED,
])
def test_first_refusal_preserves_npc_identity(reason):
    replies = [
        select_refusal_variant(
            character_id,
            reason=reason,
        )
        for character_id in CHARACTERS
    ]

    assert len(set(replies)) == 10

    for character_id, reply in zip(CHARACTERS, replies):
        assert reply in contextual_refusals(character_id)
