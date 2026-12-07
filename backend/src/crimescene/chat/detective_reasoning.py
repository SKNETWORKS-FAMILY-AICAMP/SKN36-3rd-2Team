"""Conservative source-bound investigation reasoning."""

from dataclasses import dataclass
from enum import StrEnum
import re

from crimescene.chat import detective_grounding as grounding
from crimescene.chat.detective_state import (
    ConversationState,
    Interview,
)


class TestimonyStatus(StrEnum):
    EXPLICIT_UNCERTAINTY = "EXPLICIT_UNCERTAINTY"
    UNVERIFIED = "UNVERIFIED"


@dataclass(frozen=True, slots=True)
class ScheduledEvent:
    evidence_id: str
    title: str
    time: str
    character: str
    topic: str
    source_text: str


@dataclass(frozen=True, slots=True)
class Assessment:
    event: ScheduledEvent
    interview: Interview
    status: TestimonyStatus
    supporting_quote: str | None


SCHEDULE_ROW = re.compile(
    r"^\s*(?P<time>(?:[01]\d|2[0-3]):[0-5]\d)"
    r"\s+(?P<character>[^–—-]+?)"
    r"\s*[-–—]\s*(?P<topic>.+?)\s*$"
)


def scheduled_events(context: dict) -> list[ScheduledEvent]:
    events = []
    seen = set()

    for record in grounding.collect_records(context):
        if (
            record["type"] != "evidence"
            or "일정" not in record["title"]
        ):
            continue

        for line in record["text"].splitlines():
            match = SCHEDULE_ROW.fullmatch(line)

            if match is None:
                continue

            key = (record["id"], line.strip())

            if key in seen:
                continue

            seen.add(key)

            events.append(ScheduledEvent(
                evidence_id=record["id"],
                title=record["title"],
                time=match.group("time"),
                character=match.group("character").strip(),
                topic=match.group("topic").strip(),
                source_text=line.strip(),
            ))

    return events


def select_event(
    context: dict,
    interview: Interview,
    question: str,
) -> ScheduledEvent | None:

    requested = {
        item for item in grounding.extract_ids(question)
        if item.startswith("E")
    }

    candidates = [
        event for event in scheduled_events(context)
        if event.character in {
            interview.character_id,
            interview.character_name,
        }
        and (
            not requested
            or event.evidence_id in requested
        )
    ]

    # Do not replace a requested evidence comparison
    # with an unrelated record.
    if len(requested) > 1:
        return None

    requested_times = set(
        re.findall(r"\b\d{2}:\d{2}\b", question)
    )

    if requested_times:
        candidates = [
            event for event in candidates
            if event.time in requested_times
        ]

    anchored = [
        event for event in candidates
        if event.source_text in interview.question
        or event.source_text in question
    ]

    if len(anchored) == 1:
        return anchored[0]

    if len(candidates) == 1:
        return candidates[0]

    return None


def compact(text: str) -> str:
    return re.sub(r"\s+", "", text)


def uncertainty_quote(
    topic: str,
    answer: str,
) -> str | None:
    """Recognize explicit uncertainty scoped to the same topic.

    Unknown grammar remains unverified. No positive or
    negative event truth is inferred from substring matches.
    """

    anchor = re.escape(compact(topic))

    pattern = re.compile(
        r"(?:다만|하지만|그런데)?"
        r"(?:기록에적힌것처럼)?"
        + anchor
        + r"(?:을|를)?"
        r"(?:했는지(?:는|를)?|"
        r"하였는지(?:는|를)?|"
        r"여부(?:는|를|가)?)"
        r"(?:정확히|잘)?"
        r"(?:기억하지못(?:합니다|했습니다|해요)|"
        r"기억이(?:잘)?나지않(?:습니다|아요)|"
        r"기억나지않(?:습니다|아요))"
    )

    for sentence in re.split(r"[.!?\n]+", answer):
        sentence = sentence.strip()

        if pattern.fullmatch(compact(sentence)):
            return sentence

    return None


def assess(
    event: ScheduledEvent,
    interview: Interview,
) -> Assessment:

    quote = uncertainty_quote(
        event.topic,
        interview.answer,
    )

    status = (
        TestimonyStatus.EXPLICIT_UNCERTAINTY
        if quote else TestimonyStatus.UNVERIFIED
    )

    return Assessment(
        event=event,
        interview=interview,
        status=status,
        supporting_quote=quote,
    )


def render(assessment: Assessment) -> dict:
    event = assessment.event
    interview = assessment.interview

    parts = [
        f"{interview.character_name}의 진술과 "
        f"{event.evidence_id}의 예정된 일정을 비교해 봤습니다.",
        f"일정표: 「{event.source_text}」",
        f"NPC 진술: 「{interview.answer}」",
    ]

    if assessment.status == TestimonyStatus.EXPLICIT_UNCERTAINTY:
        parts.append(
            f"'{event.topic}'에 대해서는 "
            "기억하지 못한다고 명시적으로 답했습니다. "
            "해당 행동을 인정하거나 부정한 것으로 "
            "볼 수는 없습니다."
        )
    else:
        parts.append(
            "현재 진술만으로는 예정된 행동이 실제로 "
            "이루어졌는지 확인하기 어렵습니다."
        )

    parts.append(
        "일정표의 시각은 실제 행적이 확인된 시각이 아닙니다. "
        "따라서 지금은 일치나 모순, 거짓말 여부를 "
        "확정하지 않겠습니다."
    )

    parts.append(
        "다음 면담에서는 이렇게 확인해 보시죠.\n"
        f"「{event.time}에 예정되어 있던 "
        f"'{event.topic}' 일정이 실제로 이루어졌나요?」\n"
        "「실제 시각이나 내용을 확인해 줄 "
        "다른 사람 또는 기록이 있을까요?」"
    )

    return {
        "answer": "\n\n".join(parts),
        "evidenceIds": [event.evidence_id],
    }


def try_reply(
    context: dict,
    question: str,
    history: list[dict],
) -> dict | None:

    # This analysis handles schedule/testimony comparisons.
    # Other questions retain the existing inference path.
    if not (
        re.search(r"일정|일정표", question)
        and re.search(r"비교|대조|일치|차이|모순", question)
    ):
        return None

    state = ConversationState.from_context(context)

    interview = state.resolve(question, history)

    if interview is None:
        return None

    if len(interview.answer.encode("utf-8")) > 1800:
        return None

    event = select_event(
        context,
        interview,
        question,
    )

    if event is None:
        return None

    return render(assess(event, interview))
