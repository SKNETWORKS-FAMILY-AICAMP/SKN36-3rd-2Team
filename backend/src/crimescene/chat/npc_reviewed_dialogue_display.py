"""Reviewed S3 dialogue projection; canonical source/claims stay unchanged."""
import hashlib
import re

from crimescene.chat.npc_verified_quotes import parse_canonical_quotes

_REVIEWED = {
    "C06": (
        ("DOC-1120-E28", "ecf92b455b44d0bb027a2f4d160a91c47cdb4c7eb08fcdb3b28dbf38182082a6"),
        ("K-C06-02", "3230ebe220b94109bbd1af9d50ed9155be85099da23f6ed63498f0187effba99"),
        ("K-C06-06", "a7edf7cc2d3dad3ffec8d2051c8293c6b6848b25552b7ae8d86709edc6229fdd"),
    ),
    "C08": (("DOC-1120-E14", "d9bc8fdc3d80c77f5f5f3fbf217da42953e13515a46c38fa206c132affa39b50"),),
}


def reviewed_dialogue_display(message, source_ids, character_id):
    expected = _REVIEWED.get(character_id)
    if expected is None:
        return None
    quotes = parse_canonical_quotes(message, source_ids)
    if not quotes:
        return None
    observed = tuple((item.source_id, hashlib.sha256(item.quote.encode("utf-8")).hexdigest())
                     for item in quotes)
    if observed != expected:
        return None
    if character_id == "C06":
        # The document is a record of testimony, not independently proven fact.
        doc, primary, secondary = (item.quote for item in quotes)
        record = re.fullmatch(r"[^ ]+은 (.+)라고 말함; (.+)", doc)
        claim = re.fullmatch(r"(.+)있었고, (.+)떠났다\.", primary)
        later = re.fullmatch(r"(.+) 이후 (.+)에 있었다\.", secondary)
        if not (record and claim and later):
            return None
        statement, discrepancy = record.groups()
        before, after = claim.groups()
        clock, place = later.groups()
        return (f"{before}있었어요. {after}떠났어요. "
                f"{clock} 이후에는 {place}에 있었어요.\n"
                f"기록에는 제가 {statement}라고 진술한 내용과 "
                f"'{discrepancy}' 표시가 있네요.")
    if character_id == "C08":
        # Document-only source: never convert it to first-person experience.
        record = re.fullmatch(r"(.+) 앞섬; (.+) 앞선 순서", quotes[0].quote)
        if record is None:
            return None
        first, second = record.groups()
        return f"이 자료에는 {first} 앞서고, {second} 앞선 순서로 기록되어 있네요."
    return None
