"""승인 출처 기반 명시적 시각 검증."""

import re
from datetime import date, timedelta

# v0.16.0 approved_progression.source_hashes와 원문의 CH01 time_context를 대조함.
# 이 바인딩은 장면 공개나 증거 접근을 승인하지 않는다.
CH01_SCENES_SHA256 = "70955b5e1585fbe22aacd5324c9a734a1f370d72c41d7da174051ea4f01614fa"


def approved_ch01_date(manifest: dict) -> str | None:
    if (
        manifest.get("case_id") != "CASE-001"
        or manifest.get("content_version") != "case001_1120"
    ):
        return None
    progression = manifest.get("approved_progression", {})
    if progression.get("source_hashes", {}).get("04_SCENES.json") != CH01_SCENES_SHA256:
        return None
    return "2026-10-17"


def temporal_question_context(question: str, reference: str | None) -> dict:
    if not isinstance(question, str):
        return {}

    context = {}
    year_match = re.search(r"(?<![0-9])(?P<year>[12][0-9]{3})\s*년", question)
    if year_match:
        context["requested_year"] = int(year_match["year"])

    if reference is None:
        return context

    base = date.fromisoformat(reference)
    match = re.match(r"^(어제|그제|오늘|사건 당일|사건 전날)(?:\s|$)", question)
    context["reference_date"] = base.isoformat()
    if match:
        offset = {"어제": -1, "그제": -2, "오늘": 0, "사건 당일": 0, "사건 전날": -1}[
            match[1]
        ]
        context["requested_date"] = (base + timedelta(days=offset)).isoformat()
    return context


DATE_PATTERN = re.compile(
    r"(?<![0-9])(?:(?P<year>[12][0-9]{3})\s*(?:년\s*|[./-]))?"
    r"(?P<month>[0-9]{1,2})\s*(?:월\s*|[./-])"
    r"(?P<day>[0-9]{1,2})(?:일)?(?![0-9])"
)


def date_claims_supported(answer: str, authorized_sources: tuple[str, ...]) -> bool:
    """월일과 명시된 연도를 선택 인용문과 대조한다. 행동 일치는 별도 의미 검증한다."""
    sources = [
        match.groupdict()
        for source in authorized_sources
        for match in DATE_PATTERN.finditer(source)
    ]
    for match in DATE_PATTERN.finditer(answer):
        claim = match.groupdict()
        try:
            date(int(claim["year"] or 2000), int(claim["month"]), int(claim["day"]))
        except ValueError:
            return False
        if not any(
            int(item["month"]) == int(claim["month"])
            and int(item["day"]) == int(claim["day"])
            and (claim["year"] is None or item["year"] == claim["year"])
            for item in sources
        ):
            return False
    return True


def requested_date_supported(requested: str, sources: tuple[str, ...]) -> bool:
    """날짜를 명시한 행동 질문에는 해당 날짜의 인용 근거가 필요하다."""
    target = date.fromisoformat(requested)
    return any(
        int(match["month"]) == target.month
        and int(match["day"]) == target.day
        and (match["year"] is None or int(match["year"]) == target.year)
        for source in sources
        for match in DATE_PATTERN.finditer(source)
    )


YEAR_PATTERN = re.compile(r"(?<![0-9])(?P<year>[12][0-9]{3})\s*년")


def requested_year_supported(requested: int, sources: tuple[str, ...]) -> bool:
    """명시 연도 질문은 같은 연도가 승인 인용문에 있어야 한다."""

    if type(requested) is not int or not 1000 <= requested <= 2999:
        return False

    return any(
        int(match["year"]) == requested
        for source in sources
        for match in YEAR_PATTERN.finditer(source)
    )


CLOCK_PATTERN = re.compile(
    r"(?<![0-9])"
    r"(?:(오전|오후)\s*)?"
    r"([0-9]{1,2})"
    r"(?:\s*:\s*([0-9]{2})"
    r"|시\s*([0-9]{1,2})\s*분)"
    r"(?![0-9])"
)


def explicit_clock_times(
    text: str,
) -> frozenset[tuple[int, int]]:
    """시각 표현을 24시간제 시·분으로 정규화한다."""

    if not isinstance(text, str):
        raise TypeError("Text must be a string")

    result = set()

    for match in CLOCK_PATTERN.finditer(text):
        period, hour, colon_minute, korean_minute = match.groups()

        hour = int(hour)
        minute = int(colon_minute or korean_minute)

        if not 0 <= minute <= 59:
            continue

        if period:
            if not 1 <= hour <= 12:
                continue

            hour %= 12

            if period == "오후":
                hour += 12

        elif not 0 <= hour <= 23:
            continue

        result.add((hour, minute))

    return frozenset(result)


def clock_claims_supported(
    answer: str,
    authorized_sources: tuple[str, ...],
) -> bool:
    """명시적 시각이 승인 출처에 포함되는지 확인한다."""

    claims = explicit_clock_times(answer)

    if not claims:
        return True

    supported = frozenset(
        time for source in authorized_sources for time in explicit_clock_times(source)
    )

    return claims.issubset(supported)
