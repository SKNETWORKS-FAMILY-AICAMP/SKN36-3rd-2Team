"""Player-facing evidence reference protection."""

import re
from collections.abc import Collection

_EVIDENCE_REFERENCE = re.compile(
    r"(?<![A-Za-z0-9])E(?:0[1-9]|[12][0-9]|30)(?![A-Za-z0-9])",
    re.IGNORECASE,
)

_HIDDEN_REFERENCE = "[비공개 참조]"


def redact_uncollected_evidence_references(
    text: str,
    collected_evidence_ids: Collection[str],
) -> str:
    """미획득 증거의 명시적 ID를 플레이어 응답에서 마스킹한다."""

    if not isinstance(text, str):
        raise TypeError("Evidence text must be a string")

    if isinstance(collected_evidence_ids, (str, bytes)):
        raise TypeError("Evidence IDs must be a collection")

    collected = frozenset(collected_evidence_ids)

    return _EVIDENCE_REFERENCE.sub(
        lambda match: (
            match.group(0)
            if match.group(0).upper() in collected
            else _HIDDEN_REFERENCE
        ),
        text,
    )