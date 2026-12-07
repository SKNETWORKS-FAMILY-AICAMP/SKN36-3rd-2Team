"""Conservative assessment of player-authored hypotheses."""

from dataclasses import dataclass
from enum import StrEnum
from itertools import combinations
import re

from crimescene.chat import detective_grounding as grounding
from crimescene.chat import detective_relevance as relevance
from crimescene.chat import detective_reasoning as reasoning
from crimescene.chat.detective_state import ConversationState


class FindingStatus(StrEnum):
    RELATED = "RELATED"
    LIMITATION = "LIMITATION"
    UNVERIFIED = "UNVERIFIED"


@dataclass(frozen=True, slots=True)
class Finding:
    evidence_id: str
    quote: str
    status: FindingStatus


@dataclass(frozen=True, slots=True)
class HypothesisAssessment:
    statement: str
    findings: tuple[Finding, ...]
    alternative: str
    next_question: str

    # Association alone never establishes causation.
    verdict: str = "UNVERIFIED"


def hypothesis_terms(statement: str) -> set[str]:
    return {
        term
        for term in grounding.terms(statement)
        if len(term) >= 2
        and term not in relevance.STOP_WORDS
        and re.search(r"[가-힣]", term)
    }


def visible_records(selected: dict) -> list[dict]:
    return [
        record
        for record in selected["records"]
        if record["type"] == "evidence"
        and record["id"] not in grounding.PROTECTED_IDS
    ]


def identity_assessment(
    statement: str,
    records: list[dict],
) -> HypothesisAssessment | None:

    aliases = set(re.findall(
        r"(?<![A-Za-z0-9])([A-Z])(?![A-Za-z0-9])",
        statement,
    ))

    if len(aliases) != 1:
        return None

    if not re.search(r"범인|용의자|정체|신원", statement):
        return None

    alias = next(iter(aliases))

    pattern = re.compile(
        rf"(?<![A-Za-z0-9]){re.escape(alias)}(?![A-Za-z0-9])"
    )

    for record in records:
        for line in record["text"].splitlines():
            if (
                pattern.search(line)
                and relevance.identity_denial(line)
            ):
                return HypothesisAssessment(
                    statement=statement,
                    findings=(
                        Finding(
                            record["id"],
                            line.strip(),
                            FindingStatus.LIMITATION,
                        ),
                    ),
                    alternative=(
                        f"{alias}의 신원과 사건 관여 여부는 "
                        "서로 별개의 문제입니다. "
                        "신원을 확인하지 못했다는 사실만으로 "
                        "범인일 가능성이 높다고 판단할 수 없습니다."
                    ),
                    next_question=(
                        f"'{alias}'라는 별칭이 누구를 가리키는지 "
                        "직접 확인할 수 있는 자료가 있나요?"
                    ),
                )

    return None


def schedule_assessment(
    context: dict,
    statement: str,
    records: list[dict],
) -> HypothesisAssessment | None:

    keywords = hypothesis_terms(statement)

    if len(keywords) < 2:
        return None

    allowed = {
        (record["id"], line.strip())
        for record in records
        for line in record["text"].splitlines()
    }

    candidates = []

    for event in reasoning.scheduled_events(context):
        if (event.evidence_id, event.source_text) not in allowed:
            continue

        matched = {
            term for term in keywords
            if term in event.topic
        }

        if matched:
            candidates.append((event, matched))

    pairs = [
        (left, right)
        for left, right in combinations(candidates, 2)
        if left[1] - right[1]
        and right[1] - left[1]
    ]

    if not pairs:
        return None

    left, right = max(
        pairs,
        key=lambda pair: len(pair[0][1] | pair[1][1]),
    )

    first, second = left[0], right[0]

    findings = [
        Finding(
            event.evidence_id,
            event.source_text,
            FindingStatus.RELATED,
        )
        for event in (first, second)
    ]

    state = ConversationState.from_context(context)

    uncertainty = []

    for event in (first, second):
        interviews = [
            item for item in state.interviews
            if event.character in {
                item.character_id,
                item.character_name,
            }
        ]

        if not interviews:
            continue

        ids = {item.character_id for item in interviews}

        if len(ids) != 1:
            continue

        latest = state.latest(next(iter(ids)))

        if latest is None:
            continue

        assessment = reasoning.assess(event, latest)

        if assessment.supporting_quote:
            uncertainty.append(
                f"{latest.character_name}은 "
                f"'{event.topic}'에 관해 "
                f"「{assessment.supporting_quote}」"
                "라고 답했습니다."
            )

    alternative = (
        "두 주제 모두 일정표에 등장하지만, "
        "예정된 일정이 실제로 수행됐는지와 "
        "두 주제가 서로 연결됐는지는 확인되지 않았습니다. "
        "서로 독립적인 일정이었을 가능성도 남아 있습니다."
    )

    if uncertainty:
        alternative += " " + " ".join(uncertainty)

    return HypothesisAssessment(
        statement=statement,
        findings=tuple(findings),
        alternative=alternative,
        next_question=(
            f"'{first.topic}' 일정은 실제로 이루어졌나요? "
            f"당시 '{second.topic}'과 관련된 이야기가 "
            "오갔는지 직접 확인하신 내용이 있나요?"
        ),
    )


def assess(
    context: dict,
    selected: dict,
    statement: str,
) -> HypothesisAssessment | None:

    records = visible_records(selected)

    if not records:
        return None

    return (
        identity_assessment(statement, records)
        or schedule_assessment(context, statement, records)
    )


def render(result: HypothesisAssessment) -> dict:
    parts = [
        f"검토 중인 가설(미검증): {result.statement}",
    ]

    for finding in result.findings:
        label = (
            "정보 제한"
            if finding.status == FindingStatus.LIMITATION
            else "관련 기록"
        )

        parts.append(
            f"[{label} · {finding.evidence_id}]\n"
            f"「{finding.quote}」"
        )

    parts.extend([
        result.alternative,
        "다음 확인 질문:\n"
        f"「{result.next_question}」",
    ])

    return {
        "answer": "\n\n".join(parts),
        "evidenceIds": sorted({
            finding.evidence_id
            for finding in result.findings
        }),
    }


def try_reply(
    context: dict,
    selected: dict,
    question: str,
    hypothesis: str = "",
) -> dict | None:

    registered = bool(
        hypothesis
        and re.search(r"가설\s*\d+", question)
    )

    if not registered and not relevance.is_natural_hypothesis(
        question
    ):
        return None

    statement = (
        hypothesis.split(":", 1)[-1].strip()
        if registered else question
    )

    result = assess(context, selected, statement)

    if result is None:
        return None

    reply = render(result)

    requested = {
        item
        for item in grounding.extract_ids(
            question + " " + statement
        )
        if item.startswith("E")
    }

    if not requested.issubset(reply["evidenceIds"]):
        return None

    return reply
