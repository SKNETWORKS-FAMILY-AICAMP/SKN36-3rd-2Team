"""승인 출처 기반 명시적 시각 검증."""

import re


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
        period, hour, colon_minute, korean_minute = (
            match.groups()
        )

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
        time
        for source in authorized_sources
        for time in explicit_clock_times(source)
    )

    return claims.issubset(supported)
