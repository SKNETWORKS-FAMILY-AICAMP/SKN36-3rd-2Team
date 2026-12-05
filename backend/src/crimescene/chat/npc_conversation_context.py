"""Restore verified evidence discussion without granting access."""

import logging
import re

from crimescene.chat.npc_evidence_dialogue import (
    EvidenceDialogueContext,
)
from crimescene.chat.npc_generative_storage import (
    read_signed_display,
)
from crimescene.chat.npc_input_security import (
    history_question_allowed,
    protected_request,
)
from crimescene.chat.npc_semantic_router import (
    GENERIC_ELABORATION_PATTERN,
)
from crimescene.chat.npc_shared_evidence import (
    PROTECTED_IDS,
    build_shared_evidence_items,
)
from crimescene.chat.npc_verified_quotes import (
    parse_canonical_quotes,
)
from crimescene.scenario.schemas.game_state import (
    GamePhase,
)

logger = logging.getLogger(__name__)


MAX_EVIDENCE_CONTEXT_TURNS = 4

EVIDENCE_REFERENCE_FOLLOWUP = re.compile(
    r"(?:그|이|방금\s*말씀하신|앞서\s*말씀하신)\s*"
    r"(?:증거|자료|일정|기록|문서)(?:에\s*대해(?:서)?|을|를|은|는)?\s*"
    r"(?:(?:좀|조금)\s*)?(?:더\s*)?(?:자세히\s*)?"
    r"(?:설명해|말해|이야기해|알려)\s*주세요[.!?~]*"
)


def is_evidence_followup(question: str) -> bool:
    if not isinstance(question, str):
        return False

    question = question.strip()

    if (
        not question
        or len(question) > 120
        or protected_request(question)
        or not history_question_allowed(question)
    ):
        return False

    return bool(
        GENERIC_ELABORATION_PATTERN.fullmatch(question)
        or EVIDENCE_REFERENCE_FOLLOWUP.fullmatch(question)
    )


def restore_evidence_followup(
    question,
    *,
    state,
    character_id,
    history,
    documents,
    evaluator,
):
    """Restore a bounded chain of verified evidence follow-ups."""

    if (
        not is_evidence_followup(question)
        or not history
        or state.content_version != "case001_1120"
        or state.phase != GamePhase.INVESTIGATION
        or state.current_chapter == "CH00"
        or character_id not in state.unlocked_characters
    ):
        return None

    documents = tuple(documents)
    skipped = 0

    for previous in reversed(
        history[-MAX_EVIDENCE_CONTEXT_TURNS:]
    ):
        if (
            type(previous.state_revision) is not int
            or not 0 <= previous.state_revision <= state.revision
            or not previous.source_ids
            or not history_question_allowed(previous.user_message)
        ):
            return None

        # Do not search across revision boundaries after a bridge.
        if skipped and previous.state_revision != state.revision:
            return None

        speech = read_signed_display(
            previous.npc_message,
            previous.source_ids,
            character_id,
            previous.display_text,
            binding=(
                state.session_id,
                previous.state_revision,
                previous.user_message.strip(),
            ),
        )

        if speech is None:
            return None

        quotes = parse_canonical_quotes(
            previous.npc_message,
            previous.source_ids,
        )

        if not quotes:
            return None

        referenced = {
            quote.source_id for quote in quotes
        }

        selected_documents = [
            document
            for document in documents
            if document.doc_id in referenced
            and document.case_id == state.case_id
            and document.content_version == state.content_version
            and document.family == "evidence"
            and document.access_scope == "collected_evidence"
        ]

        if selected_documents:
            break

        # Never bypass an evidence reference that failed selection.
        if any(
            document.doc_id in referenced
            and document.family == "evidence"
            for document in documents
        ):
            return None

        # Only bridge a signed continuation of the same topic.
        if (
            previous.state_revision != state.revision
            or not is_evidence_followup(previous.user_message)
        ):
            return None

        skipped += 1

    else:
        return None

    evidence_ids = {
        eid
        for document in selected_documents
        for eid in document.source_evidence_ids
    }

    if (
        not 1 <= len(evidence_ids) <= 2
        or evidence_ids & PROTECTED_IDS
    ):
        return None

    if any(
        state.evidence.get(eid) is None
        or state.evidence[eid].stage not in {
            "found", "resolved"
        }
        for eid in evidence_ids
    ):
        return None

    ids = sorted(evidence_ids)

    # Read-only retrieval context.
    # Never create a presentation or story-progress flag.
    comparison = EvidenceDialogueContext(
        session_id=state.session_id,
        character_id=character_id,
        evidence_id=ids[0],
        secondary_evidence_id=(
            ids[1] if len(ids) == 2 else None
        ),
        revision=state.revision,
        first_presentation=False,
        comparison_only=True,
    )

    try:
        comparison.validate(state, character_id)

        authorized = build_shared_evidence_items(
            state=state,
            character_id=character_id,
            comparison=comparison,
            documents=documents,
            evaluator=evaluator,
        )

    except (PermissionError, ValueError):
        return None

    selected_sources = {
        document.doc_id
        for document in selected_documents
    }

    # The cited document must still be authorized and
    # the persisted quote must match its current content.
    public_quotes = [
        quote for quote in quotes
        if quote.source_id in selected_sources
    ]

    if not public_quotes or any(
        not any(
            item.source_id == quote.source_id
            and quote.quote in item.content
            for item in authorized
        )
        for quote in public_quotes
    ):
        return None

    logger.warning(
        "NPC_EVIDENCE_FOLLOWUP_RESTORED npc=%s count=%d depth=%d",
        character_id,
        len(ids),
        skipped + 1,
    )

    return comparison
