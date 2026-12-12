import json
import re

from crimescene.chat.npc_evidence_dialogue import EvidenceDialogueContext
from crimescene.chat.npc_input_security import history_question_allowed
from crimescene.retriever.npc_output_guard import run_grounded_npc_response
from crimescene.scenario.dialogue_driven_policy import (
    MODE_FLAG,
    dialogue_mode_enabled,
)
from crimescene.scenario.npc_access import select_authorized_npc_cards
from crimescene.scenario.schemas.game_state import GamePhase


# Identity and access contracts only. Never embed private testimony.
_REQUIRED_INTERVIEWS = {
    "C05": ("E15", "K-C05-05", frozenset({"CH02"})),
    "C06": ("E28", "K-C06-02", frozenset({"CH02", "CH03"})),
}


def recover_required_interview(
    *,
    state,
    character_id,
    evidence_dialogue,
    resources,
    plan,
    context,
    matched_topics=(),
    question,
):
    # Only feature-pinned, active expanded sessions are eligible.
    if (
        not dialogue_mode_enabled()
        or state.case_id != "CASE-001"
        or state.content_version != "case001_1120"
        or state.phase != GamePhase.INVESTIGATION
        or state.outcome not in (None, "ONGOING")
        or MODE_FLAG not in state.flags
        or state.current_chapter not in state.unlocked_chapters
        or character_id not in state.unlocked_characters
        or not history_question_allowed(question)
        or resources is None
        or context is None
        or not isinstance(evidence_dialogue, EvidenceDialogueContext)
        or evidence_dialogue.comparison_only
        or evidence_dialogue.restored_presentation
    ):
        return None

    contract = _REQUIRED_INTERVIEWS.get(character_id)

    if contract is None:
        return None

    evidence_id, card_id, chapters = contract

    if (
        state.current_chapter not in chapters
        or evidence_dialogue.evidence_ids != (evidence_id,)
    ):
        return None

    try:
        evidence_dialogue.validate(state, character_id)
    except (PermissionError, TypeError, ValueError):
        return None

    # Re-evaluate both registered policies and card-level restrictions.
    authorized = select_authorized_npc_cards(
        resources.npc_cards,
        state,
        resources.evaluator,
        active_character_id=character_id,
        matched_topics=matched_topics,
    )

    cards = [
        card for card in authorized
        if card.card_id == card_id
        and card.character_id == character_id
    ]

    if len(cards) != 1:
        return None

    card = cards[0]
    quote = card.content.strip()

    # Never add a source that was absent from the authorized RAG plan.
    if not any(
        item.kind == "chunk"
        and item.source_id == card_id
        and item.truth_status == card.truth_status
        and quote in item.content
        for item in context.items
    ):
        return None

    # Reuse the existing output guard, not a fabricated grounded reply.
    output = json.dumps(
        {"quotes": [{"source_id": card_id, "quote": quote}]},
        ensure_ascii=False,
    )

    reply = run_grounded_npc_response(
        plan,
        context,
        generate=lambda _messages: output,
        retry_empty_quotes=False,
    )

    if not reply.grounded or reply.source_ids != (card_id,):
        return None

    return reply


# Explicit, equivalent counseling questions only. No arbitrary length gate,
# substring matching, general small talk, or change to evidence access.
_SHORT_COUNSELING_QUESTIONS = frozenset({
    "상담내용", "상담내용은", "상담내용이뭔가요", "상담내용이뭐예요",
    "상담내용알려주세요", "상담내용을알려주세요", "상담내용말해주세요",
    "상담내용을말해주세요", "상담내용설명해주세요", "상담내용을설명해주세요",
    "어떤상담이었나요", "어떤상담을했나요", "무슨상담을했나요",
    "당시상담내용", "당시상담내용은", "당시상황을말해주세요",
    "당시어떤상황이었나요", "그때어떤상황이었나요", "무슨일이있었나요",
    "이증거에대해설명해주세요", "이자료에대해설명해주세요",
    "이기록에대해설명해주세요", "이상담기록에대해설명해주세요",

    # Equivalent formulations reproduced during interview QA.
    "이증거가너한테있는이유가뭐야",
    "이증거가너한테있는이유가뭔데",
    "이증거가왜너한테있어",
    "이증거가왜당신에게있나요",
    "이자료가왜너한테있어",
    "이자료를왜보관하고있나요",
    "상담연락기록이왜너한테있어",
    "상담연락기록이왜당신에게있나요",
    "상담기록이왜너한테있어",
    "백서윤상담기록이왜너한테있어",
    "백서윤상담기록이왜당신에게있나요",
    "이상담기록을왜보관하고있나요",
    "이상담기록은왜작성했나요",
})


def complete_short_counseling_reply(*, reply, state, character_id,
                                    evidence_dialogue, resources, plan, context,
                                    matched_topics=(), question):
    """Supplement a missing required quote only for an explicit counseling ask.

    Preserve all existing verified excerpts and their order. No new source may
    enter the context. The normal output guard must verify the combined result.
    A failed recovery leaves the original reply unchanged.
    """
    from crimescene.chat.npc_verified_quotes import parse_canonical_quotes
    from crimescene.retriever.npc_output_guard import MAX_QUOTES

    if (
        character_id != "C05" or state.current_chapter != "CH02"
        or not isinstance(question, str) or not history_question_allowed(question)
        or re.sub(r"[\s?!.,。？！]+", "", question) not in _SHORT_COUNSELING_QUESTIONS
        or "K-C05-05" in reply.source_ids
        or "K-C05-05" in state.disclosed_cards
    ):
        return reply

    recovered = recover_required_interview(
        state=state, character_id=character_id,
        evidence_dialogue=evidence_dialogue, resources=resources,
        plan=plan, context=context, matched_topics=matched_topics,
        question=question,
    )
    if recovered is None:
        return reply
    if not reply.grounded:
        # Existing guard-rejected or empty answer: use the same scoped recovery
        # already used for provider failure. No additional provider call.
        return recovered

    original = parse_canonical_quotes(reply.text, reply.source_ids)
    extra = parse_canonical_quotes(recovered.text, recovered.source_ids)
    if not original or not extra or len(original) + len(extra) > MAX_QUOTES:
        return reply
    output = json.dumps({"quotes": [
        {"source_id": item.source_id, "quote": item.quote}
        for item in (*original, *extra)
    ]}, ensure_ascii=False)
    combined = run_grounded_npc_response(
        plan, context, generate=lambda _messages: output,
        retry_empty_quotes=False,
    )
    if not combined.grounded or "K-C05-05" not in combined.source_ids:
        return reply
    if parse_canonical_quotes(combined.text, combined.source_ids) != (*original, *extra):
        return reply
    return combined
