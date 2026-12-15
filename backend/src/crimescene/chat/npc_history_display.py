"""저장된 NPC 대화를 출처 노출 없이 화면용 대사로 변환합니다.

원본/출처는 DB에 보존하며, 저장 시 승인된 인용문만 표시합니다.
"""

from collections.abc import Sequence

from crimescene.chat.npc_verified_quotes import (
    LEGACY_HEADER,
    parse_canonical_quotes,
)
from crimescene.retriever.npc_response_gate import FALLBACK_REPLY


def _render_canonical_npc_message(
    message: str,
    source_ids: Sequence[str],
) -> str:
    """검증 후 저장된 대화의 내부 인용 형식을 화면에서 제거합니다.

    저장된 인용의 출처 목록까지 재검사합니다. 허용되지 않는 형식이면
    원문을 출력하지 않고 안전한 기본 응답을 반환합니다.
    """
    if not isinstance(message, str) or not message.strip():
        return FALLBACK_REPLY

    if not isinstance(source_ids, (tuple, list)) or any(
        not isinstance(source_id, str) or not source_id for source_id in source_ids
    ):
        return FALLBACK_REPLY

    # 안전한 일반 대화 및 근거 부족 응답은 원래 형식을 유지합니다.
    if not source_ids:
        if LEGACY_HEADER in message or "(근거:" in message:
            return FALLBACK_REPLY
        return message

    quotes = parse_canonical_quotes(message, source_ids)

    if quotes is None:
        return FALLBACK_REPLY

    return "\n".join(item.quote for item in quotes)


def is_valid_stored_display(
    message: str,
    source_ids: Sequence[str],
    character_id: str,
    display_text: str,
    *,
    binding=None,
) -> bool:
    """Validate legacy displays or signed generated dialogue."""

    from crimescene.chat.npc_generative_storage import (
        is_signed_display,
        read_signed_display,
    )

    if is_signed_display(display_text):
        return read_signed_display(
            message,
            source_ids,
            character_id,
            display_text,
            binding=binding,
        ) is not None

    from crimescene.chat.npc_emotional_state import (
        EMOTION_OPENERS,
    )
    from crimescene.chat.npc_evidence_dialogue import (
        allowed_evidence_dialogue_openers,
    )
    from crimescene.chat.npc_natural_reply import (
        EXPANDED_NEUTRAL_OPENERS,
        REPEATED_OPENERS,
        NEW_EVIDENCE_OPENERS,
    )

    if character_id not in EXPANDED_NEUTRAL_OPENERS:
        return False

    if not isinstance(display_text, str) or not display_text.strip():
        return False

    # A safe refusal cannot disclose additional information.
    if display_text == FALLBACK_REPLY:
        return True

    if message == FALLBACK_REPLY and not source_ids:
        from crimescene.chat.npc_fallback import contextual_refusals

        return display_text in contextual_refusals(character_id)

    plain = _render_canonical_npc_message(
        message,
        source_ids,
    )

    if plain == FALLBACK_REPLY:
        return False

    if not source_ids:
        return display_text == plain

    if "(근거:" in display_text or LEGACY_HEADER in display_text:
        return False

    from crimescene.chat.npc_pilot_speech import (
        render_pilot_speech,
    )

    pilot_display = render_pilot_speech(
        message,
        source_ids,
        character_id,
    )

    if (
        pilot_display is not None
        and display_text == pilot_display
    ):
        return True

    # Deterministic interview projection removes only scoped card headings.
    from crimescene.chat.npc_interview_display import (
        interview_display_fallback, legacy_interview_display_fallback,
    )

    # Accept previous valid title-only projections as well as the new reviewed
    # presentation. No existing saved reply or signed display is invalidated.
    for project in (interview_display_fallback, legacy_interview_display_fallback):
        cleaned = project(message, source_ids, character_id)
        if cleaned is not None and display_text == cleaned:
            return True
    previous = interview_display_fallback(
        message, source_ids, character_id, legacy_companions=True,
    )
    if previous is not None and display_text == previous:
        return True

    # Accept only exact source-bound reviewed projections; retain all prior formats.
    from crimescene.chat.npc_reviewed_dialogue_display import reviewed_dialogue_display

    reviewed = reviewed_dialogue_display(message, source_ids, character_id)
    if reviewed is not None and display_text == reviewed:
        return True

    # Preserve exact quote order and content.
    body = "\n".join(
        f"“{quote}”"
        for quote in plain.splitlines()
    )

    openers = (
        EXPANDED_NEUTRAL_OPENERS[character_id],
        REPEATED_OPENERS[character_id],
        NEW_EVIDENCE_OPENERS[character_id],
        *EMOTION_OPENERS[character_id],
        *allowed_evidence_dialogue_openers(character_id),
    )

    allowed = {
        f"{opener}\n{body}" if opener else body
        for opener in openers
    }

    from crimescene.chat.npc_source_speech import (
        source_speech_candidates,
    )

    natural_candidates = source_speech_candidates(
        message,
        source_ids,
        character_id,
    )

    for speech in natural_candidates:
        allowed.add(speech)

        allowed.update(
            f"{opener}\n{speech}"
            for opener in openers
            if opener
        )

    return display_text in allowed


def render_stored_npc_message(
    message: str,
    source_ids: Sequence[str],
    *,
    character_id: str | None = None,
    stored_display: str | None = None,
    binding=None,
) -> str:
    """Restore the actual displayed reply when safely persisted."""

    from crimescene.chat.npc_generative_storage import (
        is_signed_display,
        read_signed_display,
    )

    if is_signed_display(stored_display):
        return read_signed_display(
            message,
            source_ids,
            character_id,
            stored_display,
            binding=binding,
        ) or FALLBACK_REPLY

    if stored_display is None:
        return _render_canonical_npc_message(
            message,
            source_ids,
        )

    if character_id is None:
        return FALLBACK_REPLY

    if not is_valid_stored_display(
        message,
        source_ids,
        character_id,
        stored_display,
    ):
        return FALLBACK_REPLY

    from crimescene.chat.npc_interview_display import interview_display_fallback

    from crimescene.chat.npc_reviewed_dialogue_display import reviewed_dialogue_display

    reviewed = reviewed_dialogue_display(message, source_ids, character_id)
    if reviewed is not None and stored_display != FALLBACK_REPLY:
        return reviewed
    cleaned = interview_display_fallback(message, source_ids, character_id)
    return cleaned if cleaned is not None else stored_display
