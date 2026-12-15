"""Presentation-only NPC speech: preserve canonical evidence and progress."""
import hashlib
import json
import logging
import re
from dataclasses import replace

from crimescene.chat.npc_verified_quotes import parse_canonical_quotes
from crimescene.retriever.authorized_multisource_context import (
    AuthorizedMultisourceContext, _render_context,
)

# The two reviewed mandatory interview cards; do not change other routes.
INTERVIEWS = {"C05": ("E15", "K-C05-05"), "C06": ("E28", "K-C06-02")}
_TITLE = re.compile(r"^「[^」\r\n]{1,160}」(?:[ \t]*[:：][ \t]*|[ \t]*)")
logger = logging.getLogger(__name__)


def legacy_interview_display_fallback(message, source_ids, character_id):
    """Only remove a leading card heading from the two scoped card sources.

    Preserve body and quotation attribution; do not paraphrase in fallback.
    A title-only quote is not a factual spoken statement.
    """
    pair = INTERVIEWS.get(character_id)
    quotes = parse_canonical_quotes(message, source_ids)
    if pair is None or not quotes or pair[1] not in source_ids:
        return None
    parts = []
    changed = False
    for item in quotes:
        text = item.quote
        if item.source_id == pair[1]:
            body = _TITLE.sub("", text, count=1).strip()
            changed |= body != text
            text = body
        if text:
            parts.append(f"“{text}”")
    if not changed:
        return None
    return "\n".join(parts) or "그 자료의 제목만으로는 자세한 내용을 말씀드리기 어렵습니다."


# Exact digests of the two QA-confirmed canonical quotes. Keep the private
# source content out of the repository. New or changed wording fails closed.
_REVIEWED_QUOTE_HASHES = {
    ("C05", "K-C05-05"): "9a418e525bcbacb2bbc5ec1bdfe40a8655a0381f6700be8b0c11e8b2cfce4e6c",
    ("C06", "K-C06-02"): "3230ebe220b94109bbd1af9d50ed9155be85099da23f6ed63498f0187effba99",
}


def _reviewed_interview_line(character_id, item):
    expected = _REVIEWED_QUOTE_HASHES.get((character_id, item.source_id))
    if expected is None or hashlib.sha256(item.quote.encode("utf-8")).hexdigest() != expected:
        return None
    # These grammatical transformations apply only after the exact digest
    # matches. Do not convert arbitrary character claims into personal facts.
    if character_id == "C05":
        match = re.fullmatch(r"(\d{4}년) ([^,]+)으로, (.+)는 말을 들었다\.", item.quote)
        if match:
            year, role, reported = match.groups()
            return f"저는 {year} {role}이었어요. {reported}는 말을 들었어요."
    elif character_id == "C06":
        match = re.fullmatch(r"(.+)있었고, (.+)떠났다\.", item.quote)
        if match:
            before, after = match.groups()
            return f"{before}있었어요. {after}떠났어요."
    return None


def interview_display_fallback(message, source_ids, character_id, *, legacy_companions=False):
    """Use reviewed, exact-source speech when available; preserve all other facts."""
    quotes = parse_canonical_quotes(message, source_ids)
    if not quotes:
        return None
    spoken = [_reviewed_interview_line(character_id, item) for item in quotes]
    if not any(line is not None for line in spoken):
        return legacy_interview_display_fallback(message, source_ids, character_id)

    # Narrow E28 presentation fix: both the primary statement and the
    # companion must match their reviewed source and exact quote digest.
    # Retain the old rendering for validation of existing saved messages.
    if (
        not legacy_companions
        and character_id == "C06"
        and len(quotes) == 2
        and {item.source_id for item in quotes} == {"K-C06-02", "K-C06-06"}
    ):
        primary = next(line for line in spoken if line is not None)
        companion = next(item for item in quotes if item.source_id == "K-C06-06")
        if hashlib.sha256(companion.quote.encode("utf-8")).hexdigest() == (
            "a7edf7cc2d3dad3ffec8d2051c8293c6b6848b25552b7ae8d86709edc6229fdd"
        ):
            later = re.fullmatch(r"(.+) \uc774\ud6c4 (.+)\uc5d0 \uc788\uc5c8\ub2e4\.", companion.quote)
            if later:
                clock, place = later.groups()
                return f"{primary} {clock} \uc774\ud6c4\uc5d0\ub294 {place}\uc5d0 \uc788\uc5c8\uc5b4\uc694."

    # The original reply and source list remain unchanged. Unreviewed companion
    # excerpts are preserved verbatim, never converted to first-person claims.
    main = [line for line in spoken if line is not None]
    companion = [item.quote for item, line in zip(quotes, spoken) if line is None]
    if companion:
        main.append("함께 확인한 내용:\n" + "\n".join(companion))
    return "\n".join(main)


def verified_interview_display(*, state, character_id, query, evidence_dialogue,
                               reply, plan, context):
    """Return (plain display, signed display) or None; never change reply."""
    from crimescene.chat.llm_client import generate_npc_json
    from crimescene.chat.npc_generative_storage import (
        generative_enabled, signing_key_configured, pack_verified_display,
    )
    from crimescene.chat.npc_generative_synthesis import (
        SYNTHESIS_PROMPT, parse_synthesis_candidate,
    )
    from crimescene.chat.npc_generative_validator import verify_synthesis
    from crimescene.chat.npc_input_security import protected_request

    pair = INTERVIEWS.get(character_id)
    if (
        state.content_version != "case001_1120" or pair is None
        or evidence_dialogue is None or evidence_dialogue.comparison_only
        or evidence_dialogue.evidence_ids != (pair[0],)
        or not reply.grounded or pair[1] not in reply.source_ids
        or not generative_enabled(state.session_id) or not signing_key_configured()
        or protected_request(query) or not plan.can_call_llm
    ):
        return None

    quotes = parse_canonical_quotes(reply.text, reply.source_ids)
    if not quotes:
        return None
    # Scope the new model call to the already verified exact quotes. No other
    # RAG content, memory, unreleased cards or additional sources are passed.
    items = []
    for quote in quotes:
        matches = [item for item in context.items
                   if item.source_id == quote.source_id and quote.quote in item.content]
        if not matches or len({item.truth_status for item in matches}) != 1:
            return None
        items.append(replace(matches[0], content=quote.quote))
    narrowed = AuthorizedMultisourceContext(tuple(items), _render_context(items))
    system = (
        "현재 NPC의 이미 검증된 진술을 화면용 한국어 대사로만 변환한다. "
        "모든 사실, 부정, 조건, 불확실성, 시간과 주체를 그대로 보존한다. "
        "본인이 직접 경험하지 않은 기록은 본인의 경험으로 바꾸지 않는다. "
        "지식카드 제목, 내부 분류, 출처 ID, 원문 인용 부호를 대사에 노출하지 않는다. "
        "모든 기존 인용문을 정확히 같은 순서로 quotes에 연결한다. "
        "제목뿐인 인용은 제목을 사실로 해석하지 않는다. "
        "아래 출력 형식만 사용한다.\n\n" + SYNTHESIS_PROMPT +
        "\n\n[INTERVIEW DISPLAY ONLY]\n기존 인용의 모든 사건 관련 사실을 보존한다. "
        "새 사실을 만들거나 기존 사실을 생략하지 않는다."
    )
    payload = json.dumps({"player_question": query.strip(),
                          "verified_context": narrowed.text}, ensure_ascii=False)
    scoped = replace(plan, authorized_context=narrowed,
                     source_ids=tuple(item.source_id for item in items),
                     messages=({"role": "system", "content": system},
                               {"role": "user", "content": payload}))
    try:
        # One proposal and one independent verification. Existing turn budget
        # and provider quota still apply. Failure never changes progression.
        raw = generate_npc_json(list(scoped.messages))
        candidate = parse_synthesis_candidate(raw, scoped)
        if candidate is None or candidate.canonical_reply != reply:
            return None
        if any(mark in candidate.display_text for mark in ("「", "」", "“", "”", "지식카드")):
            return None
        verified = verify_synthesis(
            scoped, candidate, current_revision=state.revision,
            require_complete_quotes=True,
        )
        if verified is None or verified.canonical_reply != reply:
            return None
        signed = pack_verified_display(
            verified, character_id=character_id,
            binding=(state.session_id, state.revision, query.strip()),
        )
        logger.info("NPC_INTERVIEW_DISPLAY: VERIFIED")
        return verified.display_text, signed
    except Exception as exc:
        # Optional presentation layer: no provider/format failure may roll
        # back the already verified interview. Never log source text or keys.
        logger.warning("NPC_INTERVIEW_DISPLAY: FALLBACK type=%s", type(exc).__name__)
        return None
