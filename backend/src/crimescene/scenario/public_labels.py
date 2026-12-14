"""Player-facing labels for server-owned progression metadata.

The runtime keeps evidence IDs in its internal contracts.  This module is the
single display projection used by guidance and other player-facing summaries.
It deliberately contains names only; authorization and progression still use
the original IDs.
"""

from collections.abc import Mapping
import re


PUBLIC_EVIDENCE_LABELS = {
    "E11": "앨범 원본",
    "E12": "학생회 회람 자료",
    "E13": "재단 기록",
    "E14": "학적 변경 승인서",
    "E15": "상담 연락 기록",
    "E16": "영상 원본",
    "E17": "장학금 수령 명단",
    "E18": "우편 접수 기록",
    "E19": "접수 기록",
    "E20": "일정 알림·미발송 메일",
    "E21": "출입카드 기록",
    "E22": "보안 질문 기록",
    "E23": "시설 센서 기록",
    "E24": "행사 촬영본",
    "E25": "비상문 개폐 기록",
    "E26": "파일 삭제 감사 로그",
    "E27": "보관 문서",
    "E28": "알리바이 기록",
    "E29": "보존 자료",
}


def public_evidence_label(
    evidence_id: str,
    labels: Mapping[str, str] | None = None,
) -> str:
    """Return a safe public name without exposing an internal evidence ID."""

    value = (labels or {}).get(evidence_id) or PUBLIC_EVIDENCE_LABELS.get(
        evidence_id,
        "공개 자료",
    )
    value = re.sub(r"^\s*E(?:0[1-9]|[12][0-9]|30)\s*[·:–—-]?\s*", "", value)
    return value.strip() or "공개 자료"


def public_evidence_labels(
    rules: Mapping | None,
) -> dict[str, str]:
    """Project approved evidence rules into public labels when available."""

    result = {}
    if isinstance(rules, Mapping):
        for evidence_id, rule in rules.items():
            name = getattr(rule, "name", None)
            if isinstance(name, str) and name.strip():
                result[str(evidence_id)] = public_evidence_label(
                    str(evidence_id),
                    {str(evidence_id): name},
                )
    return result
