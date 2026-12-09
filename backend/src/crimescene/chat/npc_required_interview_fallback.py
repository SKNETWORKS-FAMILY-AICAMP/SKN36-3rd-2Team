import json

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
