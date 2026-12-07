"""Source-bound collaborative investigation actions."""

from dataclasses import dataclass
import re

from crimescene.chat import detective_grounding as grounding
from crimescene.chat import detective_intent as intent
from crimescene.chat import detective_reasoning as reasoning
from crimescene.chat.detective_state import ConversationState


@dataclass(frozen=True, slots=True)
class InterviewTask:
    target: str | None
    refinement: bool


def is_refinement(question: str) -> bool:
    return (
        "질문" in question
        and bool(re.search(
            r"구체|자세|다르게|만들|수정|바꿔|다듬",
            question,
        ))
    )


def interview_task(
    question: str,
    history: list[dict],
) -> InterviewTask | None:

    refinement = is_refinement(question)

    if not refinement and not intent.is_interview_request(
        question
    ):
        return None

    target = intent.extract_target(question)

    if target:
        return InterviewTask(target, refinement)

    # Preserve the active interview task across follow-ups.
    for item in reversed(history):
        previous = item.get("question", "")

        if not (
            intent.is_interview_request(previous)
            or is_refinement(previous)
        ):
            break

        target = intent.extract_target(previous)

        if target:
            return InterviewTask(target, True)

    return InterviewTask(None, refinement)


def reply(answer: str, evidence_ids=()) -> dict:
    return {
        "answer": answer,
        "evidenceIds": sorted(set(evidence_ids)),
    }


def interview_reply(
    context: dict,
    question: str,
    task: InterviewTask,
) -> dict:

    target = task.target

    if not target:
        return reply(
            "어느 인물에게 할 질문을 준비할까요? "
            "면담 대상을 알려주시면 함께 구체화하겠습니다."
        )

    state = ConversationState.from_context(context)

    names = {target}

    for item in state.interviews:
        if target in {
            item.character_id, item.character_name
        }:
            names.update([
                item.character_id,
                item.character_name,
            ])

    requested = {
        eid for eid in grounding.extract_ids(question)
        if eid.startswith("E")
    }

    events = [
        event
        for event in reasoning.scheduled_events(context)
        if event.character in names
        and (
            not requested
            or event.evidence_id in requested
        )
    ]

    if len(events) == 1:
        event = events[0]

        if task.refinement:
            return reply(
                f"{target}에게는 일정의 실제 내용과 "
                "시각을 나눠서 확인해 보시죠.\n\n"
                f"[{event.evidence_id}]\n"
                f"「{event.source_text}」\n\n"
                f"1. {event.time}에 예정되어 있던 "
                f"'{event.topic}' 일정은 실제로 이루어졌나요?\n"
                "2. 실제로 몇 시에 만나 어떤 이야기를 나누셨나요?\n"
                "3. 그 내용을 확인해 줄 사람이나 기록이 있나요?\n\n"
                "이렇게 물으면 일정에 적힌 계획과 "
                "실제 행동을 따로 비교할 수 있습니다.",
                [event.evidence_id],
            )

        return reply(
            f"{target}에게는 이 일정부터 확인해 보시죠.\n\n"
            f"[{event.evidence_id}]\n"
            f"「{event.source_text}」\n\n"
            f"추천 질문: {event.time}에 예정되어 있던 "
            f"'{event.topic}' 일정이 실제로 이루어졌나요?\n\n"
            "일정표만으로는 실제 행동을 확정할 수 없습니다.",
            [event.evidence_id],
        )

    if len(events) > 1:
        selected = events[:3]

        return reply(
            f"{target} 관련 일정이 여러 개 있습니다. "
            "어느 일정부터 확인할지 정해 보시죠.\n\n"
            + "\n".join(
                f"- [{event.evidence_id}] {event.source_text}"
                for event in selected
            ),
            [event.evidence_id for event in selected],
        )

    if requested:
        return reply(
            f"지정하신 기록에서 {target} 관련 "
            "일정을 정확히 특정하지 못했습니다. "
            "어느 부분을 확인하려는지 알려주세요."
        )

    # Preserve evidence-grounded questions outside schedules.
    candidates = [
        item for item in intent.evidence_lines(context)
        if any(name in item["text"] for name in names)
    ]

    if candidates:
        best = max(
            candidates,
            key=lambda item: sum(
                weight
                for term, weight in intent.SIGNALS.items()
                if term in item["text"]
            ),
        )

        return reply(
            f"{target}에게는 이 기록에 대해 "
            "직접 아는 내용을 확인해 보시죠.\n\n"
            f"[{best['id']}] 「{best['text']}」\n\n"
            "이 기록에 대해 직접 확인하신 사실은 무엇인가요? "
            "다른 사람에게 들은 내용이라면 "
            "누구에게 들으셨나요?",
            [best["id"]],
        )

    character_ids = {
        item.character_id
        for item in state.interviews
        if item.character_name == target
        or item.character_id == target
    }

    if len(character_ids) == 1:
        questions = intent.unasked_questions(
            context, next(iter(character_ids))
        )
    else:
        questions = [
            intent.RELATION_QUESTION,
            intent.ALIBI_QUESTION,
            intent.MEETING_QUESTION,
        ]

    if not questions:
        return reply(
            f"{target}에게 확인할 기본 질문은 이미 시도했습니다. "
            "새로운 기록을 확보한 뒤 다시 면담해 보시죠."
        )

    return reply(
        f"현재 기록에서 {target} 관련 "
        "단서를 특정하지 못했습니다. "
        "확인되지 않은 내용을 전제로 질문하지 말고 "
        "아래 질문부터 시작해 보시죠.\n\n"
        + "\n".join(
            f"{i}. {item}"
            for i, item in enumerate(questions, 1)
        )
    )


def overview_reply(context: dict) -> dict | None:
    lines = intent.evidence_lines(context)

    def score(item):
        return sum(
            weight
            for term, weight in intent.SIGNALS.items()
            if term in item["text"]
        )

    ranked = sorted(lines, key=score, reverse=True)

    selected = {}

    # Diversify across evidence sources instead of
    # repeating several lines from the same document.
    for item in ranked:
        if score(item) <= 0:
            continue

        selected.setdefault(item["id"], item)

        if len(selected) >= 3:
            break

    if not selected:
        return None

    events = {
        (event.evidence_id, event.source_text)
        for event in reasoning.scheduled_events(context)
    }

    parts = [
        "현재 확보한 기록에서 우선 확인할 "
        "조사 후보를 정리해 봤습니다."
    ]

    for item in selected.values():
        key = (item["id"], item["text"])

        if key in events:
            analysis = (
                "예정된 일정입니다. 실제로 이루어졌는지 "
                "관련 인물의 진술과 비교할 필요가 있습니다."
            )
        elif any(
            word in item["text"]
            for word in (
                "미기재", "미확인",
                "확인할 수 없", "확인 불가",
            )
        ):
            analysis = (
                "기록에 명시적인 정보 공백이 있습니다. "
                "누락된 정보를 독립적인 자료로 "
                "확인하는 것이 다음 조사 과제입니다."
            )
        else:
            analysis = (
                "기록의 내용과 작성 경위를 "
                "다른 자료로 확인할 필요가 있습니다."
            )

        parts.append(
            f"[{item['id']} · {item['title']}]\n"
            f"「{item['text']}」\n"
            f"{analysis}"
        )

    return reply(
        "\n\n".join(parts),
        selected.keys(),
    )


def recent_reply(context: dict, question: str) -> dict:
    state = ConversationState.from_context(context)
    latest = state.resolve(question, [])

    if latest is None:
        return reply(
            "비교할 최근 진술을 정확하게 특정하지 못했습니다. "
            "어느 인물의 진술인지 알려주세요."
        )

    if len(latest.answer.encode("utf-8")) > 1800:
        return reply(
            f"{latest.character_name}의 최근 진술 중 "
            "어느 부분을 비교할지 지정해 주세요."
        )

    return reply(
        f"가장 최근에 확인할 진술은 "
        f"{latest.character_name}의 답변입니다.\n\n"
        f"질문: {latest.question}\n"
        f"답변: 「{latest.answer}」\n\n"
        "이 답변과 직접 대응하는 일정이나 기록을 "
        "현재 자료에서 정확히 특정하지 못했습니다. "
        "따라서 일치하거나 모순된다고 판단할 수 없습니다."
    )


def next_reply(
    context: dict,
    question: str,
    history: list[dict],
) -> dict | None:

    state = ConversationState.from_context(context)

    latest = state.resolve(question, history)

    if latest is None:
        latest = state.latest()

    if latest is None:
        return overview_reply(context)

    event = reasoning.select_event(
        context, latest, question
    )

    if event is not None:
        return reply(
            f"우선 {latest.character_name}에게 "
            "이 일정의 실제 수행 여부를 확인해 보시죠.\n\n"
            f"[{event.evidence_id}] 「{event.source_text}」\n\n"
            "추천 질문: 실제로 언제 만났으며 "
            "어떤 내용을 상의하셨나요?",
            [event.evidence_id],
        )

    questions = intent.unasked_questions(
        context, latest.character_id
    )

    if questions:
        return reply(
            f"지금은 {latest.character_name}에게 "
            "확인 가능한 사실부터 확보하는 것이 좋겠습니다.\n\n"
            f"다음 질문: 「{questions[0]}」\n\n"
            "이 질문에도 답변을 얻지 못하면 "
            "같은 질문을 반복하지 말고 "
            "다른 기록을 조사한 뒤 다시 면담해 보시죠."
        )

    return reply(
        f"{latest.character_name}에게 확인할 기본 질문은 "
        "이미 시도했습니다. 새로운 증거를 확보한 뒤 "
        "구체적인 기록을 제시해 다시 면담해 보시죠."
    )


def try_reply(
    context: dict,
    question: str,
    history: list[dict],
) -> dict | None:

    task = interview_task(question, history)

    if task is not None:
        return interview_reply(context, question, task)

    if (
        re.search(r"방금|최근|마지막", question)
        and re.search(r"진술|답변|대답", question)
        and re.search(r"비교|대조|일치|차이|모순", question)
    ):
        return recent_reply(context, question)

    if (
        re.search(r"이제|다음|그럼", question)
        and re.search(
            r"어떻게|뭐\s*할|뭘\s*할|무엇을\s*할",
            question,
        )
        and not grounding.extract_ids(question)
    ):
        return next_reply(context, question, history)

    if (
        intent.OVERVIEW_REQUEST.search(question)
        and not grounding.extract_ids(question)
    ):
        return overview_reply(context)

    return None



def align_citations(choice, records, question):
    """Return only displayed sources, preserving explicit requests."""

    if not choice.focuses:
        return choice, records

    catalog = grounding.focus_catalog(records)

    focused_refs = {
        catalog[key]["ref"]
        for key in choice.focuses
    }

    displayed = [
        record for record in records
        if record["ref"] in focused_refs
    ]

    requested = {
        eid for eid in grounding.extract_ids(question)
        if eid.startswith("E")
    }

    displayed_ids = {
        record["id"] for record in displayed
        if record["type"] == "evidence"
    }

    if not requested.issubset(displayed_ids):
        # Show full requested sources rather than citing
        # a record that the player cannot see in the answer.
        return choice.model_copy(update={
            "focuses": [],
            "relation": "insufficient",
        }), records

    return choice, displayed
