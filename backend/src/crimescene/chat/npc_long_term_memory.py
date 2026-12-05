"""Bounded retrieval of historical NPC conversation context."""

import os
import re
import unicodedata

from crimescene.chat.npc_input_security import (
    history_question_allowed,
    protected_request,
)


STOP_WORDS = frozenset({
    "어떤", "무슨", "무엇", "인가요", "있나요",
    "했나요", "해주세요", "말씀", "설명",
    "대해서", "관련", "이야기", "아까", "이전에",
})

CLOCK_PATTERN = re.compile(
    r"(\d{1,2})\s*시\s*(\d{1,2})\s*분"
    r"|(\d{1,2}):(\d{2})"
)


def long_term_memory_enabled() -> bool:
    return os.getenv(
        "CRIMESCENE_ENABLE_NPC_LONG_TERM_MEMORY", "false"
    ).strip().lower() in {"1", "true", "yes"}


def memory_terms(
    text: str,
    *,
    max_chars: int = 400,
) -> frozenset[str]:
    """Extract Korean lexical features and normalized clock references."""

    if (
        not isinstance(text, str)
        or not 1 <= len(text) <= max_chars
        or protected_request(text)
        or not history_question_allowed(text)
    ):
        return frozenset()

    normalized = unicodedata.normalize("NFKC", text).casefold()

    terms = set()

    for match in CLOCK_PATTERN.finditer(normalized):
        hour = int(match.group(1) or match.group(3))
        minute = int(match.group(2) or match.group(4))

        if 0 <= hour <= 23 and 0 <= minute <= 59:
            terms.add(f"clock:{hour:02d}:{minute:02d}")

    for word in re.findall(r"[가-힣]{2,}|[a-z0-9]{3,}", normalized):
        if word in STOP_WORDS:
            continue

        terms.add(word)

        if re.fullmatch(r"[가-힣]+", word):
            terms.update(
                word[index:index + 2]
                for index in range(len(word) - 1)
                if word[index:index + 2] not in STOP_WORDS
            )

    return frozenset(terms)


def memory_relevance(
    query_terms: frozenset[str],
    historical_question: str,
    *,
    max_chars: int = 400,
) -> int:
    """History influences relevance, never authorization."""

    previous = memory_terms(historical_question, max_chars=max_chars)
    overlap = query_terms & previous

    query_clocks = {
        term for term in query_terms
        if term.startswith("clock:")
    }
    previous_clocks = {
        term for term in previous
        if term.startswith("clock:")
    }

    if (
        query_clocks and previous_clocks
        and not query_clocks.intersection(previous_clocks)
    ):
        return 0

    return sum(
        6 if term.startswith("clock:") else 1
        for term in overlap
    )



def exchange_memory_relevance(
    query_terms,
    exchange,
    *,
    history_binding=None,
) -> int:
    """Rank past questions and authenticated NPC speech."""

    if (
        not query_terms
        or not history_question_allowed(exchange.user_message)
        or protected_request(exchange.user_message)
    ):
        return 0

    previous_terms = memory_terms(exchange.user_message)

    query_clocks = {
        term for term in query_terms
        if term.startswith("clock:")
    }

    previous_clocks = {
        term for term in previous_terms
        if term.startswith("clock:")
    }

    # An explicitly different appointment must not be substituted.
    if (
        query_clocks
        and previous_clocks
        and not query_clocks.intersection(previous_clocks)
    ):
        return 0

    question_score = memory_relevance(
        query_terms,
        exchange.user_message,
    )

    if history_binding is None or not exchange.source_ids:
        return question_score

    from crimescene.chat.npc_generative_storage import (
        is_signed_display,
        read_signed_display,
    )

    if not is_signed_display(exchange.display_text):
        return question_score

    session_id, character_id = history_binding

    speech = read_signed_display(
        exchange.npc_message,
        exchange.source_ids,
        character_id,
        exchange.display_text,
        binding=(
            session_id,
            exchange.state_revision,
            exchange.user_message.strip(),
        ),
    )

    if speech is None:
        return question_score

    speech_score = memory_relevance(
        query_terms,
        speech,
        max_chars=1202,
    )

    # Historical speech improves ranking, never access permissions.
    return max(question_score, speech_score)


def select_prompt_history(
    question,
    history,
    *,
    current_revision,
    history_binding=None,
):
    """Keep recent turns and select relevant older turns."""

    history = tuple(history)

    if len(history) <= 9:
        return history

    query_terms = memory_terms(question)
    recent_start = len(history) - 4

    selected = {0, *range(recent_start, len(history))}
    candidates = []

    for index in range(1, recent_start):
        exchange = history[index]

        if not 0 <= exchange.state_revision <= current_revision:
            continue

        score = exchange_memory_relevance(
            query_terms,
            exchange,
            history_binding=history_binding,
        )

        if score >= 2:
            candidates.append((score, index))

    for _, index in sorted(candidates, reverse=True)[:4]:
        selected.add(index)

    # Fill unused capacity with the most recent remaining turns.
    for index in range(recent_start - 1, 0, -1):
        if len(selected) >= 9:
            break
        selected.add(index)

    return tuple(history[index] for index in sorted(selected))
