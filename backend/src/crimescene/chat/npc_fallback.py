"""NPC fallback presentation and safe diagnostics."""

import logging
import os
import re
from enum import StrEnum

from crimescene.chat.npc_semantic_router import natural_refusal
from crimescene.retriever.npc_response_gate import FALLBACK_REPLY

logger = logging.getLogger(__name__)

# 사용자 원문·비공개 자료를 삽입하지 않는 유한한 화제 확인 문장.
CONTEXT_ACKNOWLEDGEMENTS = (
    "질문의 취지는 알겠습니다.",
    "언제 있었던 일인지 확인하고 싶으신 거군요.",
    "어떤 관계인지 묻고 계시는군요.",
    "자료를 함께 살펴보자는 말씀이군요.",
)


def contextual_refusals(character_id: str) -> frozenset[str]:
    refusal = natural_refusal(character_id)
    return frozenset({refusal, *(f"{ack} {refusal}" for ack in CONTEXT_ACKNOWLEDGEMENTS)})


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
    question: str = "",
) -> str:
    if enabled:
        from crimescene.chat.npc_input_security import protected_request

        acknowledgement = None
        if protected_request(question):
            acknowledgement = CONTEXT_ACKNOWLEDGEMENTS[0]
        elif re.search(r"어제|오늘|그제|시각|언제|당일|전날", question):
            acknowledgement = CONTEXT_ACKNOWLEDGEMENTS[1]
        elif re.search(r"사이|관계", question):
            acknowledgement = CONTEXT_ACKNOWLEDGEMENTS[2]
        elif re.search(r"두\s*(?:증거|자료)|비교", question):
            acknowledgement = CONTEXT_ACKNOWLEDGEMENTS[3]
        if acknowledgement:
            return f"{acknowledgement} {natural_refusal(character_id)}"
        return natural_refusal(character_id)

    return FALLBACK_REPLY
