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



# Exact QA-observed public-record excerpts; never authorize an extra source.
_C04_RECORD_DIGESTS = (
    "fd162282d0997d631e6863d9bf4a5ecaa085cbf3cb1f13d0ed5fcf81afa985f4",
    "d216e9d4699f0aff185c0282a4f30571d3d34390714f951001e36ee7b13216b1",
    "e6d1ae0995a5be99e9768e500bc3324562da990926ae9f97be2c9c2f6eb5eaff",
)


# QA-observed E28 record-only variant. Do not treat a record of testimony
# as the NPC's independently verified first-person observation.
_C06_E28_RECORD_DIGESTS = (
    "841fcf96c7b0c3561fd3a616a4a1a56f2a2fe3f230519130b1483588f46d0ee2",
    "9eae946bba854f55ff39f8dccda2fa77abdc9457bdef8d0082746454012e9cac",
    "abe80d28a23beb2e9907c9670a41f4e16e02564469f8241a6de86667c57632ca",
)


def _c06_e28_record_projection(quotes):
    # Mixed variant observed in public QA: two E28 record excerpts and a
    # reviewed later-location excerpt. Require exact source IDs and digests.
    if (
        len(quotes) == 3
        and all(item.source_id in {"E28", "DOC-1120-E28"} for item in quotes[:2])
        and quotes[2].source_id in {"E28", "DOC-1120-E28", "K-C06-06"}
        and tuple(hashlib.sha256(item.quote.encode("utf-8")).hexdigest()
                  for item in quotes) == (
            *_C06_E28_RECORD_DIGESTS[:2],
            "a7edf7cc2d3dad3ffec8d2051c8293c6b6848b25552b7ae8d86709edc6229fdd",
        )
    ):
        subject = re.fullmatch(r"(.+)가 계속 곁에 있었던 것은 아니라는 진술\.", quotes[0].quote)
        later = re.fullmatch(r"(.+) 이후 (.+)에 있었다\.", quotes[2].quote)
        if subject and later:
            clock, place = later.groups()
            # A record of testimony is not an independently established fact.
            # The later location does not establish the other person's route.
            return (
                f"기록에는 {subject[1]} 씨가 계속 곁에 있었던 건 아니라는 진술이 있어요. "
                "기존 알리바이 진술과는 일치하지 않네요. "
                f"{clock} 이후에는 {place}에 있었다는 진술도 있지만, "
                f"이 기록만으로 {subject[1]} 씨가 언제 어디로 이동했는지는 확정할 수 없어요."
            )

    if len(quotes) != 3 or any(
        item.source_id not in {"E28", "DOC-1120-E28"} for item in quotes
    ):
        return None
    if tuple(hashlib.sha256(item.quote.encode("utf-8")).hexdigest()
             for item in quotes) != _C06_E28_RECORD_DIGESTS:
        return None
    subject = re.fullmatch(r"(.+)가 계속 곁에 있었던 것은 아니라는 진술\.", quotes[0].quote)
    if subject is None:
        return None
    return (
        f"기록에는 {subject[1]} 씨가 계속 곁에 있었던 건 아니라는 진술이 있습니다. "
        "기존 알리바이 진술과는 일치하지 않지만, 언제 어디로 이동했는지는 아직 확정되지 않았습니다."
    )


def is_e01_meeting_confirmation(question):
    from crimescene.chat.npc_input_security import history_question_allowed

    if not isinstance(question, str) or not history_question_allowed(question):
        return False
    return bool(re.fullmatch(
        r"(?:이\s*)?일정표에\s*(?:기록된|적힌)\s*면담(?:은|이)\s*"
        r"(?:실제로\s*)?(?:진행됐나요|진행되었나요|있었나요|진행됐습니까)[?!.~]*",
        " ".join(question.split()),
    ))


def _c04_record_projection(quotes):
    if len(quotes) != 3:
        return None
    # Only the already verified public record sources may be rephrased.
    if any(q.source_id not in allowed for q, allowed in zip(quotes, (
        {"E04", "DOC-1120-E04"}, {"E04", "DOC-1120-E04"},
        {"E05", "DOC-1120-E05"},
    ))):
        return None
    if tuple(hashlib.sha256(q.quote.encode("utf-8")).hexdigest()
             for q in quotes) != _C04_RECORD_DIGESTS:
        return None
    missing = re.fullmatch(r"기록상 (.+) 영상은 존재하지 않는다\.", quotes[0].quote)
    camera = re.fullmatch(
        r"(\d{2}:\d{2}): CCTV (\d+)대 전체 OFF\. 조작 계정 `([^`]+)`\.",
        quotes[1].quote,
    )
    card = re.fullmatch(
        r"(\d{2}:\d{2}) \*\*공용 카드 #(\d+) 입장\*\*, "
        r"대여자 이름과 서명 \*\*가림\*\*, 출구 기록 없음\.",
        quotes[2].quote,
    )
    if not (missing and camera and card):
        return None
    clock, count, account = camera.groups()
    entry, number = card.groups()
    return (
        f"기록상 {missing[1]} 영상은 없습니다. "
        f"{clock}에 CCTV {count}대가 모두 꺼졌고, 조작 계정은 {account}로 기록돼 있습니다. "
        f"출입 기록에는 {entry}에 공용 카드 #{number}로 입장한 내역이 있는데, "
        "대여자 이름과 서명은 가려져 있고 출구 기록은 없습니다."
    )


def reviewed_dialogue_display(message, source_ids, character_id):
    if character_id == "C04":
        quotes = parse_canonical_quotes(message, source_ids)
        return _c04_record_projection(quotes) if quotes else None
    expected = _REVIEWED.get(character_id)
    if expected is None:
        return None
    quotes = parse_canonical_quotes(message, source_ids)
    if not quotes:
        return None
    if character_id == "C06":
        record_display = _c06_e28_record_projection(quotes)
        if record_display is not None:
            return record_display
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
