"""NPC fallback presentation and safe diagnostics."""

import logging
import os
from enum import StrEnum

from crimescene.chat.npc_semantic_router import natural_refusal
from crimescene.retriever.npc_response_gate import FALLBACK_REPLY

logger = logging.getLogger(__name__)


class FallbackReason(StrEnum):
    PROTECTED_REQUEST = "PROTECTED_REQUEST"
    NO_AUTHORIZED_CONTEXT = "NO_AUTHORIZED_CONTEXT"
    GROUNDING_REJECTED = "GROUNDING_REJECTED"
    RELEVANCE_REJECTED = "RELEVANCE_REJECTED"
    REPEATED_IRRELEVANT_REPLY = "REPEATED_IRRELEVANT_REPLY"
    DISPLAY_REJECTED = "DISPLAY_REJECTED"
    PROVIDER_ERROR = "PROVIDER_ERROR"


def persona_fallback_enabled() -> bool:
    return os.getenv(
        "CRIMESCENE_ENABLE_NPC_FALLBACK", "false"
    ).strip().lower() in {"1", "true", "yes"}


def report_fallback(
    character_id: str,
    reason: FallbackReason,
) -> None:
    # Never log questions, source content or provider error text.
    logger.info(
        "NPC_FALLBACK npc=%s reason=%s",
        character_id,
        reason.value,
    )


def fallback_display(
    character_id: str,
    *,
    enabled: bool,
) -> str:
    if enabled:
        return natural_refusal(character_id)

    return FALLBACK_REPLY
