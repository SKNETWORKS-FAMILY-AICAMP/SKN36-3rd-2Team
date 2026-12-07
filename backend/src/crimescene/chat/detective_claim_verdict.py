"""Conservative entailment of reviewed public-record propositions."""

from dataclasses import dataclass
from enum import StrEnum
import re
import unicodedata

from crimescene.chat.detective_public_claims import collect
from crimescene.chat import detective_grounding as grounding


class Verdict(StrEnum):
    SUPPORTED = "SUPPORTED"
    REFUTED = "REFUTED"
    CONFLICTING = "CONFLICTING"
    UNVERIFIED = "UNVERIFIED"


@dataclass(frozen=True, slots=True)
class Contract:
    claim_id: str
    supported: tuple[str, ...]
    refuted: tuple[str, ...]


# Only reviewed propositions whose scope is explicitly
# established by the actual source record.
CONTRACTS = (
    Contract(
        "PC-001",
        (
            "E01에 거래처 자료 대조 일정이 기록되어 있다",
            "14시에 거래처 자료 대조가 예정되어 있다",
        ),
        (
            "E01에 거래처 자료 대조 일정이 없다",
        ),
    ),
    Contract(
        "PC-002",
        (
            "E01에 신고 전 상의 일정이 기록되어 있다",
            "20시 10분에 윤태식과 신고 전 상의가 예정되어 있다",
        ),
        (
            "E01에 신고 전 상의 일정이 없다",
        ),
    ),
    Contract(
        "PC-003",
        (
            "E01에 장부 원본 확인 일정이 기록되어 있다",
            "21시에 장부 원본 확인이 예정되어 있다",
        ),
        (
            "E01에 장부 원본 확인 일정이 없다",
        ),
    ),
    Contract(
        "PC-004",
        (
            "E01만으로 H의 신원을 확인할 수 없다",
            "E01만으로 H의 실명을 확인할 수 없다",
        ),
        (
            "E01만으로 H의 신원을 확인할 수 있다",
            "E01만으로 H의 실명을 확인할 수 있다",
        ),
    ),
    Contract(
        "PC-006",
        (
            "E19에 발송인이 기재되어 있지 않다",
            "E19의 발송인 칸이 미기재 상태다",
        ),
        (
            "E19에 발송인이 기재되어 있다",
            "E19의 발송인 칸이 기재되어 있다",
        ),
    ),
    Contract(
        "PC-007",
        (
            "E20에 이사장 면담 일정이 기록되어 있다",
            "20시대에 이사장 면담이 예정되어 있다",
        ),
        (
            "E20에 이사장 면담 일정이 없다",
        ),
    ),
    Contract(
        "PC-008",
        (
            "E20에 2016년과 2026년 거래 코드의 공통성이 암시되어 있다",
        ),
        (
            "E20에 거래 코드 공통성에 관한 내용이 없다",
        ),
    ),
)


@dataclass(frozen=True, slots=True)
class Finding:
    evidence_id: str
    quote: str
    observation: str
    verdict: Verdict


@dataclass(frozen=True, slots=True)
class Assessment:
    statement: str
    verdict: Verdict
    findings: tuple[Finding, ...]


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = text.strip().rstrip(".?!。")
    return re.sub(r"\s+", "", text).casefold()


def aggregate(findings) -> Verdict:
    labels = {finding.verdict for finding in findings}

    supported = Verdict.SUPPORTED in labels
    refuted = Verdict.REFUTED in labels

    if supported and refuted:
        return Verdict.CONFLICTING

    if supported:
        return Verdict.SUPPORTED

    if refuted:
        return Verdict.REFUTED

    return Verdict.UNVERIFIED


def assess(context: dict, statement: str) -> Assessment:
    available = {
        claim.id: claim
        for claim in collect(context)
    }

    target = normalize(statement)
    findings = []

    for contract in CONTRACTS:
        claim = available.get(contract.claim_id)

        if claim is None:
            continue

        positives = {
            normalize(item)
            for item in contract.supported
        }

        negatives = {
            normalize(item)
            for item in contract.refuted
        }

        if target in positives:
            verdict = Verdict.SUPPORTED
        elif target in negatives:
            verdict = Verdict.REFUTED
        else:
            continue

        findings.append(Finding(
            evidence_id=claim.evidence_id,
            quote=claim.quote,
            observation=claim.observation,
            verdict=verdict,
        ))

    return Assessment(
        statement=statement,
        verdict=aggregate(findings),
        findings=tuple(findings),
    )


def render(assessment: Assessment) -> dict:
    labels = {
        Verdict.SUPPORTED: (
            "해당 명제는 현재 공개 기록에 의해 뒷받침됩니다."
        ),
        Verdict.REFUTED: (
            "해당 명제는 현재 공개 기록의 내용과 일치하지 않습니다."
        ),
        Verdict.CONFLICTING: (
            "서로 상충하는 기록이 있습니다. "
            "어느 기록이 정확한지 추가 확인이 필요합니다."
        ),
        Verdict.UNVERIFIED: (
            "직접적인 지지 또는 반박 근거를 확인하지 못했습니다."
        ),
    }

    parts = [
        f"검토 대상: {assessment.statement}",
        labels[assessment.verdict],
    ]

    for finding in assessment.findings:
        relation = (
            "지지 근거"
            if finding.verdict == Verdict.SUPPORTED
            else "반박 근거"
        )

        parts.append(
            f"[{relation} · {finding.evidence_id}]\n"
            f"「{finding.quote}」\n"
            f"{finding.observation}"
        )

    parts.append(
        "이 판정은 해당 문서에 기록된 내용에 관한 것입니다. "
        "실제 행동이나 인물의 범행 관여까지 "
        "확정하는 것은 아닙니다."
    )

    return {
        "answer": "\n\n".join(parts),
        "evidenceIds": sorted({
            finding.evidence_id
            for finding in assessment.findings
        }),
    }


def resolve_statement(question, history):
    match = re.search(r"가설\s*(\d+)", question)

    if match:
        requested_id = int(match.group(1))

        for item in history:
            saved = re.fullmatch(
                r"플레이어 가설 (\d+)\(미검증\):\s*(.+)",
                item.get("question", ""),
                flags=re.DOTALL,
            )

            if (
                saved is not None
                and int(saved.group(1)) == requested_id
            ):
                return saved.group(2).strip()

        return None

    return re.sub(
        r"\s*(?:맞나요|맞습니까|맞아|"
        r"검토해\s*줘|검토해\s*주세요)[?.!]*$",
        "",
        question,
    ).strip()


def try_reply(context, question, history):
    statement = resolve_statement(question, history)

    if not statement:
        return None

    available_ids = {
        item["id"]
        for item in context.get("evidence", [])
        if item["id"] not in grounding.PROTECTED_IDS
    }

    requested = {
        eid for eid in grounding.extract_ids(statement)
        if eid.startswith("E")
    }

    if not requested.issubset(available_ids):
        return None

    assessment = assess(context, statement)

    # Unreviewed semantic expressions retain the existing
    # conservative investigation pipeline.
    if assessment.verdict == Verdict.UNVERIFIED:
        return None

    reply = render(assessment)

    if not requested.issubset(reply["evidenceIds"]):
        return None

    return reply
