"""Read-only recovery from an explicit presentation and authenticated dialogue."""

import hashlib
import logging
import re

from crimescene.chat.npc_approved_responses import authorized_responses
from crimescene.chat.npc_conversation_context import is_evidence_followup
from crimescene.chat.npc_evidence_dialogue import EvidenceDialogueContext
from crimescene.chat.npc_evidence_memory import (
    PresentationAnchor,
    authorized_presentation_ids,
)
from crimescene.chat.npc_generative_storage import read_signed_display
from crimescene.chat.npc_input_security import (
    history_question_allowed,
    protected_request,
)
from crimescene.chat.npc_long_term_memory import long_term_memory_enabled, memory_terms
from crimescene.chat.npc_shared_evidence import build_shared_evidence_items
from crimescene.chat.npc_verified_quotes import parse_canonical_quotes


# Compatibility only. Release authorization remains
# the responsibility of the verified release loader.
SCHEDULE_RECOVERY_RELEASES = frozenset({
    "v0.20.0",
    "v0.21.0",
})


def supports_schedule_recovery(resources) -> bool:
    version = getattr(resources, "release_version", None)

    return (
        isinstance(version, str)
        and version in SCHEDULE_RECOVERY_RELEASES
    )


def _schedule_items(state, character_id, context, resources):
    documents = tuple(resources.documents)
    relevant = [d for d in documents if d.source_evidence_ids == ["E01"]]
    if len(relevant) != 1 or any(
        d.content_hash != hashlib.sha256(d.body.encode("utf-8")).hexdigest()
        for d in relevant
    ):
        return ()
    return build_shared_evidence_items(
        state=state,
        character_id=character_id,
        comparison=context,
        documents=documents,
        evaluator=resources.evaluator,
    )


def schedule_reference(question, public_text, claim_text):
    """Accept specific schedule references, never a clock or recency alone."""
    if (
        not isinstance(question, str)
        or not 1 <= len(question.strip()) <= 200
        or protected_request(question)
        or not history_question_allowed(question)
    ):
        return False
    # Unrelated persons, actions and compound requests must not acquire context.
    patterns = (
        (
            r"(?:\d{1,2}시\s*\d{1,2}분|\d{1,2}:\d{2})(?:에|에는)?\s*"
            r"(?:무엇을\s*상의했나요|무슨\s*이야기를\s*나눴나요)[?.!]*"
        ),
        r"신고\s*전\s*상의와\s*비공개\s*면담은\s*같은\s*일정인가요[?.!]*",
        r"신기범이\s*신고하려던\s*내용은\s*무엇인가요[?.!]*",
        r"아까\s*말씀하신\s*사적인\s*문제는\s*무엇인가요[?.!]*",
    )
    if not any(re.fullmatch(pattern, question.strip()) for pattern in patterns):
        return False
    clocks = {term for term in memory_terms(question) if term.startswith("clock:")}
    if clocks:
        return clocks.issubset(memory_terms(public_text, max_chars=12000))
    if "사적인" in question:
        return "사적인 문제" in claim_text
    return "신고 전 상의" in public_text and (
        "비공개" not in question or "비공개 면담" in public_text
    )


def restore_presented_schedule(
    question, *, state, character_id, history, anchor, resources
):
    """An anchor is provenance, not an authorization or a topic selector."""
    if (
        not long_term_memory_enabled()
        or not supports_schedule_recovery(resources)
        or getattr(resources, "content_version", None) != state.content_version
        or not isinstance(anchor, PresentationAnchor)
        or anchor.session_id != state.session_id
        or anchor.character_id != character_id
        or character_id != "C01"
        or type(anchor.revision) is not int
        or not 0 <= anchor.revision <= state.revision
        or anchor.evidence_ids != ("E01",)
        or authorized_presentation_ids(state, character_id, anchor.evidence_ids)
        != ("E01",)
        or "E01" not in state.presented.get(character_id, ())
        or not history
    ):
        return None
    responses = [
        r
        for r in authorized_responses(
            resources.approved_responses,
            state,
            character_id,
        )
        if r.intent == "E01_ACK"
    ]
    if len(responses) != 1:
        return None
    response = responses[0]
    context = EvidenceDialogueContext(
        session_id=state.session_id,
        character_id=character_id,
        evidence_id="E01",
        revision=state.revision,
        first_presentation=False,
        comparison_only=True,
        restored_presentation=True,
    )
    try:
        items = _schedule_items(state, character_id, context, resources)
    except (PermissionError, ValueError):
        return None
    if len(items) != 1:
        return None
    public = items[0]

    def related(q):
        return schedule_reference(q, public.content, response.text)

    if not (related(question) or is_evidence_followup(question)):
        return None
    # A bounded contiguous signed chain prevents a stale last-presentation row
    # from reviving evidence after an unrelated topic or a tampered exchange.
    newer_revision = state.revision
    for previous in reversed(history[-12:]):
        rev = previous.state_revision
        if (
            type(rev) is not int
            or not 0 <= rev <= newer_revision <= state.revision
            or newer_revision - rev > 1
        ):
            return None
        speech = read_signed_display(
            previous.npc_message,
            previous.source_ids,
            character_id,
            previous.display_text,
            binding=(state.session_id, rev, previous.user_message.strip()),
        )
        quotes = parse_canonical_quotes(previous.npc_message, previous.source_ids)
        if speech is None or not quotes:
            return None
        # Every canonical source is revalidated against currently approved text.
        sources = {response.source_id: response.text, public.source_id: public.content}
        if any(
            q.source_id not in sources or q.quote not in sources[q.source_id]
            for q in quotes
        ):
            return None
        if rev in {anchor.revision, anchor.revision - 1} and any(
            q.source_id == response.source_id and q.quote == response.text
            for q in quotes
        ):
            logging.getLogger(__name__).warning(
                "NPC_EVIDENCE_FOLLOWUP_RESTORED npc=C01 count=1 mode=PRESENTATION_RECORD"
            )
            return context
        if rev < anchor.revision or not (
            related(previous.user_message)
            or is_evidence_followup(previous.user_message)
        ):
            return None
        newer_revision = rev
    return None


def schedule_fallback(plan, base, *, state, character_id, comparison, resources):
    """Only current approved speech and exact public schedule lines are emitted."""
    import json

    from crimescene.chat.npc_generative_synthesis import parse_synthesis_candidate
    from crimescene.chat.npc_generative_validator import (
        VerifiedSynthesis,
        _safe_display,
    )

    if (
        base is None
        or comparison is None
        or character_id != "C01"
        or comparison.evidence_ids != ("E01",)
        or not supports_schedule_recovery(resources)
    ):
        return base
    items = _schedule_items(state, character_id, comparison, resources)
    if (
        len(items) != 1
        or plan.authorized_context is None
        or items[0] not in plan.authorized_context.items
    ):
        return base
    # Select whole approved lines, never synthesize factual values from the query.
    lines = [
        line.strip()
        for line in items[0].content.splitlines()
        if re.fullmatch(r"(?:19:40|20:10)\s+[^\r\n]+", line.strip())
    ]
    if len(lines) != 2 or any(
        not 6 <= len(line) <= 320 or not _safe_display(line) for line in lines
    ):
        return base
    entries = [
        {
            "text": s.text,
            "quotes": [{"source_id": q.source_id, "quote": q.quote} for q in s.quotes],
        }
        for s in base.candidate.segments
    ]
    for line in lines:
        entries.append(
            {
                "text": f"일정표에는 “{line}”으로 적혀 있습니다.",
                "quotes": [{"source_id": items[0].source_id, "quote": line}],
            }
        )
    entries[-1]["text"] += (
        " 일정 기록만으로 실제 만남이나 구체적인 상의 내용까지 확인할 수는 없습니다."
    )
    candidate = parse_synthesis_candidate(
        json.dumps({"segments": entries}, ensure_ascii=False), plan
    )
    return VerifiedSynthesis(candidate) if candidate is not None else base
