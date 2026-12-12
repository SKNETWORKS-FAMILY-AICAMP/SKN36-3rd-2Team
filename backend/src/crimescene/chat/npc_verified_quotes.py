"""Structured canonical NPC evidence response."""

import re
import unicodedata
from dataclasses import dataclass

LEGACY_HEADER = "제가 확인한 자료에는 이렇게 나와 있어요."

QUOTE_PATTERN = re.compile(
    r"“(?P<quote>.+)” \(근거: (?P<source_id>[^)\r\n]+)\)"
)


@dataclass(frozen=True, slots=True)
class VerifiedQuote:
    source_id: str
    quote: str


def has_unsafe_characters(value: str) -> bool:
    return any(
        unicodedata.category(char) in {"Cc", "Cf", "Cs"}
        for char in value
    )


def is_renderable_quote(quote: str) -> bool:
    return (
        isinstance(quote, str)
        and bool(quote)
        and quote.splitlines() == [quote]
        and not has_unsafe_characters(quote)
        and "(근거:" not in quote
        and LEGACY_HEADER not in quote
        and "플레이어가 제시한 공개 자료" not in quote
    )


def is_renderable_source_id(source_id: str) -> bool:
    return (
        isinstance(source_id, str)
        and bool(source_id)
        and source_id == source_id.strip()
        and source_id.splitlines() == [source_id]
        and not has_unsafe_characters(source_id)
        and ")" not in source_id
        and "(근거:" not in source_id
    )


def parse_canonical_quotes(
    message: str,
    source_ids,
) -> tuple[VerifiedQuote, ...] | None:

    if not isinstance(message, str):
        return None

    if not isinstance(source_ids, (tuple, list)) or not source_ids:
        return None

    if any(not isinstance(x, str) or not x for x in source_ids):
        return None

    lines = message.splitlines()

    if not 2 <= len(lines) <= 4 or lines[0] != LEGACY_HEADER:
        return None

    quotes = []
    observed = []

    for line in lines[1:]:
        match = QUOTE_PATTERN.fullmatch(line)

        if match is None:
            return None

        quote = match.group("quote")
        source_id = match.group("source_id")

        if (
            not 6 <= len(quote) <= 320
            or not is_renderable_quote(quote)
            or not is_renderable_source_id(source_id)
        ):
            return None

        item = VerifiedQuote(source_id, quote)

        if item in quotes:
            return None

        quotes.append(item)

        if source_id not in observed:
            observed.append(source_id)

    if tuple(observed) != tuple(source_ids):
        return None

    return tuple(quotes)
