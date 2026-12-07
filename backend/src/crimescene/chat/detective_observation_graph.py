"""Player-scoped, source-bound investigation observation graph."""

from dataclasses import dataclass
from enum import StrEnum
import re

from crimescene.chat import detective_grounding as grounding
from crimescene.chat import detective_reasoning as reasoning
from crimescene.chat import detective_intent as intent
from crimescene.chat.detective_state import ConversationState


class Kind(StrEnum):
    EVIDENCE = "EVIDENCE"
    RECORD = "RECORD"
    SCHEDULE = "SCHEDULE"
    INFORMATION_GAP = "INFORMATION_GAP"
    TESTIMONY = "TESTIMONY"


class Relation(StrEnum):
    CONTAINS = "CONTAINS"
    ASKED_ABOUT = "ASKED_ABOUT"
    UNCERTAIN_ABOUT = "UNCERTAIN_ABOUT"


@dataclass(frozen=True, slots=True)
class Node:
    id: str
    kind: Kind
    source_id: str
    text: str
    title: str = ""
    character: str = ""
    topic: str = ""
    time: str = ""
    revision: int | None = None


@dataclass(frozen=True, slots=True)
class Edge:
    source: str
    target: str
    relation: Relation
    quote: str = ""


@dataclass(frozen=True, slots=True)
class ObservationGraph:
    nodes: tuple[Node, ...]
    edges: tuple[Edge, ...]

    def by_id(self) -> dict[str, Node]:
        return {node.id: node for node in self.nodes}

    def unresolved_interviews(self):
        nodes = self.by_id()

        return [
            (
                nodes[edge.source],
                nodes[edge.target],
                edge.quote,
            )
            for edge in self.edges
            if edge.relation == Relation.UNCERTAIN_ABOUT
        ]


GAP_MARKERS = (
    "미기재",
    "미확인",
    "확인할 수 없",
    "확인 불가",
)


def build(context: dict) -> ObservationGraph:
    nodes = {}
    edges = []

    events = {
        (event.evidence_id, event.source_text): event
        for event in reasoning.scheduled_events(context)
    }

    seen = set()

    # Every observation is anchored to a collected record.
    for record in grounding.collect_records(context):
        if record["type"] != "evidence":
            continue

        eid = record["id"]

        if eid in grounding.PROTECTED_IDS:
            continue

        parent = f"EVIDENCE:{eid}"

        nodes.setdefault(
            parent,
            Node(
                parent,
                Kind.EVIDENCE,
                eid,
                record["title"],
                record["title"],
            ),
        )

        for line in record["text"].splitlines():
            line = line.strip()

            key = (eid, line)

            if not line or key in seen:
                continue

            seen.add(key)

            event = events.get(key)

            if event is not None:
                kind = Kind.SCHEDULE
            elif any(marker in line for marker in GAP_MARKERS):
                kind = Kind.INFORMATION_GAP
            else:
                kind = Kind.RECORD

            node_id = f"OBS:{len(nodes)}"

            nodes[node_id] = Node(
                id=node_id,
                kind=kind,
                source_id=eid,
                text=line,
                title=record["title"],
                character=event.character if event else "",
                topic=event.topic if event else "",
                time=event.time if event else "",
            )

            edges.append(
                Edge(
                    parent,
                    node_id,
                    Relation.CONTAINS,
                )
            )

    state = ConversationState.from_context(context)

    schedules = [
        node for node in nodes.values()
        if node.kind == Kind.SCHEDULE
    ]

    for interview in state.interviews:
        if len(interview.answer.encode("utf-8")) > 1800:
            continue

        tid = f"TESTIMONY:{len(nodes)}"

        nodes[tid] = Node(
            id=tid,
            kind=Kind.TESTIMONY,
            source_id=interview.character_id,
            title=interview.character_name,
            text=interview.answer,
            character=interview.character_name,
            revision=interview.revision,
        )

        for event in schedules:
            if event.character not in {
                interview.character_id,
                interview.character_name,
            }:
                continue

            # A question anchors a topic, not event truth.
            if event.text not in interview.question:
                continue

            edges.append(
                Edge(
                    tid,
                    event.id,
                    Relation.ASKED_ABOUT,
                )
            )

            quote = reasoning.uncertainty_quote(
                event.topic,
                interview.answer,
            )

            if quote:
                edges.append(
                    Edge(
                        tid,
                        event.id,
                        Relation.UNCERTAIN_ABOUT,
                        quote,
                    )
                )

    return ObservationGraph(
        tuple(nodes.values()),
        tuple(edges),
    )


def overview(graph: ObservationGraph) -> dict | None:
    findings = graph.unresolved_interviews()

    if not findings:
        return None

    # Prefer the most recent anchored interview.
    interview, event, quote = max(
        findings,
        key=lambda finding: finding[0].revision or -1,
    )

    parts = [
        "현재 수사에서 우선 확인할 부분은 "
        "이미 면담한 내용과 실제 일정의 차이입니다.",
        f"[{event.source_id} · {event.title}]\n"
        f"「{event.text}」",
        f"[{interview.character}의 진술]\n"
        f"「{interview.text}」",
        f"'{event.topic}'은 아직 확인되지 않았습니다. "
        "면담에서 기억이 불확실하다고 답했으므로 "
        "같은 질문을 반복하기보다 독립적인 기록으로 "
        "실제 시각과 내용을 확인하는 편이 좋겠습니다.",
    ]

    ids = {event.source_id}

    # Diversify across evidence sources.
    gaps = [
        node for node in graph.nodes
        if node.kind == Kind.INFORMATION_GAP
        and node.source_id != event.source_id
    ]

    for gap in gaps[:2]:
        if gap.source_id in ids:
            continue

        parts.append(
            f"[{gap.source_id} · {gap.title}]\n"
            f"「{gap.text}」\n"
            "이 기록은 별도의 조사 후보입니다. "
            "앞선 면담과 직접 관련됐는지는 "
            "현재 자료만으로 확인되지 않습니다."
        )

        ids.add(gap.source_id)

    parts.append(
        "현재 단계에서는 관련성이 확인되지 않은 "
        "자료를 하나의 범행 시나리오로 합치지 않겠습니다."
    )

    return {
        "answer": "\n\n".join(parts),
        "evidenceIds": sorted(ids),
    }


def next_action(graph: ObservationGraph) -> dict | None:
    findings = graph.unresolved_interviews()

    if not findings:
        return None

    interview, event, quote = max(
        findings,
        key=lambda finding: finding[0].revision or -1,
    )

    return {
        "answer": (
            "지금은 기존 면담을 반복하기보다 "
            "확인되지 않은 일정의 근거를 찾는 게 좋겠습니다.\n\n"
            f"[{event.source_id}] 「{event.text}」\n\n"
            f"{interview.character}의 진술:\n"
            f"「{quote}」\n\n"
            "다음 조사 과제:\n"
            f"1. '{event.topic}' 일정의 실제 수행 여부를 "
            "확인할 수 있는 기록을 찾아보시죠.\n"
            "2. 다른 관련 인물이 직접 확인한 사실이 있는지 "
            "물어보시죠.\n"
            "3. 확인 자료를 확보하면 기존 진술과 다시 "
            "비교하겠습니다.\n\n"
            "아직 특정 기록의 존재나 범행 관여 여부는 "
            "확인되지 않았습니다."
        ),
        "evidenceIds": [event.source_id],
    }


def try_reply(context: dict, question: str) -> dict | None:
    # Never replace an explicit evidence comparison.
    if grounding.extract_ids(question):
        return None

    question = question.strip()

    # Restrict routing to general investigative requests.
    if intent.OVERVIEW_REQUEST.search(question):
        return overview(build(context))

    if re.fullmatch(
        r"(?:그럼\s*)?(?:이제\s*|다음에\s*)?"
        r"(?:어떻게\s*할까|어떻게\s*해야\s*할까|"
        r"뭐\s*할까|뭘\s*할까)[?.!]*",
        question,
    ):
        return next_action(build(context))

    return None
