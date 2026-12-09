"""Player-scoped investigation planning and hypothesis lifecycle."""

from dataclasses import dataclass
from hashlib import sha256
from itertools import combinations
import re

from crimescene.chat import detective_grounding as grounding
from crimescene.chat import detective_claim_verdict as verdict
from crimescene.chat import detective_reasoning as reasoning
from crimescene.chat import detective_cross_evidence as cross
from crimescene.chat.detective_public_claims import collect_extended
from crimescene.chat.detective_state import ConversationState


@dataclass(frozen=True, slots=True)
class Lead:
    id: str
    topic: str
    evidence_ids: tuple[str, ...]
    observations: tuple[str, ...]
    tasks: tuple[str, ...]
    score: int


@dataclass(frozen=True, slots=True)
class Action:
    id: str
    evidence_ids: tuple[str, ...]
    subject: str
    instruction: str
    status: str
    priority: int


def stable_id(*parts):
    value = "\0".join(parts).encode("utf-8")
    return sha256(value).hexdigest()[:16]


def available_ids(context):
    return {
        item["id"]
        for item in context.get("evidence", [])
        if item["id"] not in grounding.PROTECTED_IDS
    }


def public_links(context):
    """Use only relation metadata already authorized by the API."""

    allowed = available_ids(context)
    links = set()

    for item in context.get("evidence", []):
        eid = item["id"]

        if eid not in allowed:
            continue

        for relation in item.get("relations", []):
            if not isinstance(relation, dict):
                continue

            person = relation.get("id")
            label = relation.get("label")

            if (
                not isinstance(person, str)
                or not re.fullmatch(
                    r"(?:C(?:0[1-9]|10)|V01)", person
                )
                or not isinstance(label, str)
                or not 1 <= len(label) <= 100
                or grounding.extract_ids(label)
                & grounding.PROTECTED_IDS
            ):
                continue

            # Evidence-person association, not causal proof.
            links.add((eid, person, label))

    return tuple(sorted(links))


def build_leads(context):
    groups = cross.group_claims(
        collect_extended(context)
    )

    results = {}

    stop = {
        "2026", "2016", "사건", "기록",
        "확인", "자료", "내용", "원본",
        "미기재", "일정",
    }

    for left, right in combinations(sorted(groups), 2):
        for a in groups[left]:
            for b in groups[right]:
                topics = (
                    set(a.topics)
                    & set(b.topics)
                ) - stop

                for topic in sorted(topics):
                    if topic.isdigit():
                        continue

                    score = (
                        3 * (a.status != "RAW_RECORD")
                        + 3 * (b.status != "RAW_RECORD")
                        + 2 * (a.status == "INDICATION")
                        + 2 * (b.status == "INDICATION")
                    )

                    key = stable_id(left, right, topic)

                    item = Lead(
                        id=key,
                        topic=topic,
                        evidence_ids=(left, right),
                        observations=(
                            a.observation,
                            b.observation,
                        ),
                        tasks=tuple(dict.fromkeys(
                            (a.task, b.task)
                        )),
                        score=score,
                    )

                    previous = results.get(key)

                    if previous is None or score > previous.score:
                        results[key] = item

    return sorted(
        results.values(),
        key=lambda item: (
            -item.score,
            item.evidence_ids,
            item.topic,
        ),
    )


def compact(text):
    return re.sub(r"\s+", "", text)


def direct_stance(event, interview):
    """Recognize only explicit same-time, same-topic statements.

    An anchored question alone is not proof of an action.
    """

    if event.source_text not in interview.question:
        return None

    if event.character not in {
        interview.character_id,
        interview.character_name,
    }:
        return None

    hour, minute = map(int, event.time.split(":"))

    times = (
        re.escape(event.time),
        re.escape(f"{hour}시{minute}분"),
    )

    prefix = (
        r"(?:" + "|".join(times) + r")에?"
        + re.escape(compact(event.topic))
        + r"(?:을|를)?"
    )

    positive = re.compile(
        prefix + r"(?:했습니다|하였습니다|했어요)"
    )

    negative = re.compile(
        prefix
        + r"(?:하지않았습니다|하지않았어요)"
    )

    labels = set()

    for sentence in re.split(
        r"[.!?\n]+", interview.answer
    ):
        text = compact(sentence)

        if positive.fullmatch(text):
            labels.add("AFFIRMED")

        if negative.fullmatch(text):
            labels.add("DENIED")

    if len(labels) == 2:
        return "CONFLICTING"

    if labels:
        return next(iter(labels))

    if reasoning.uncertainty_quote(
        event.topic, interview.answer
    ):
        return "UNCERTAIN"

    return None


def event_reviews(context):
    state = ConversationState.from_context(context)
    reviews = []

    for event in reasoning.scheduled_events(context):
        interviews = sorted(
            (
                item
                for item in state.interviews
                if event.character in {
                    item.character_id,
                    item.character_name,
                }
                and event.source_text in item.question
            ),
            key=lambda item: item.revision,
        )

        labels = {
            direct_stance(event, item)
            for item in interviews
        } - {None}

        conflict = (
            "CONFLICTING" in labels
            or {"AFFIRMED", "DENIED"}.issubset(labels)
        )

        latest = (
            direct_stance(event, interviews[-1])
            if interviews else None
        )

        if conflict:
            status = "CONFLICTING_TESTIMONY"
        elif not interviews:
            status = "NOT_INTERVIEWED"
        elif latest in {"AFFIRMED", "DENIED"}:
            status = "CLAIM_RECORDED"
        else:
            status = "UNRESOLVED"

        reviews.append({
            "event": event,
            "interviews": tuple(interviews),
            "status": status,
            "latest_stance": latest,
        })

    return reviews


def build_actions(context):
    actions = {}

    def add(action):
        previous = actions.get(action.id)

        if previous is None or action.priority > previous.priority:
            actions[action.id] = action

    for review in event_reviews(context):
        event = review["event"]
        status = review["status"]

        key = stable_id(
            event.evidence_id,
            event.source_text,
        )

        if status == "CONFLICTING_TESTIMONY":
            instruction = (
                "상충하는 진술의 실제 시각과 행동을 "
                "독립적인 기록으로 확인"
            )
            priority = 100

        elif status == "UNRESOLVED":
            instruction = (
                "동일한 질문을 반복하지 말고 "
                "실제 일정 수행 여부를 확인할 "
                "독립적인 기록을 확보"
            )
            priority = 95

        elif status == "CLAIM_RECORDED":
            instruction = (
                "기존 진술을 실제 행적을 보여주는 "
                "독립적인 자료와 대조"
            )
            priority = 85

        else:
            instruction = (
                "일정에 적힌 행동이 실제로 "
                "이루어졌는지 확인"
            )
            priority = 65

        add(Action(
            id=key,
            evidence_ids=(event.evidence_id,),
            subject=event.source_text,
            instruction=instruction,
            status=status,
            priority=priority,
        ))

    for lead in build_leads(context)[:3]:
        add(Action(
            id=lead.id,
            evidence_ids=lead.evidence_ids,
            subject=f"{lead.topic} 관련 교차 기록",
            instruction=" / ".join(lead.tasks),
            status="CROSS_CHECK_PENDING",
            priority=80 + min(lead.score, 9),
        ))

    for claim in collect_extended(context):
        if claim.status == "RAW_RECORD":
            continue

        if claim.status not in {
            "LIMITATION", "INDICATION", "DOCUMENTED"
        }:
            continue

        add(Action(
            id=stable_id(claim.evidence_id, claim.task),
            evidence_ids=(claim.evidence_id,),
            subject=claim.observation,
            instruction=claim.task,
            status="EVIDENCE_CHECK_PENDING",
            priority=70,
        ))

    for eid, person, label in public_links(context):
        add(Action(
            id=stable_id(eid, person, label),
            evidence_ids=(eid,),
            subject=f"{person} · {label}",
            instruction=(
                "공개된 관계의 의미와 해당 증거의 "
                "직접적인 관련성을 확인"
            ),
            status="RELATION_CHECK_PENDING",
            priority=68,
        ))

    return sorted(
        actions.values(),
        key=lambda item: (
            -item.priority,
            item.evidence_ids,
            item.id,
        ),
    )


def evaluate_saved(context):
    """Recompute status; never rewrite or delete player memory."""

    if context.get("transcriptsExcluded"):
        return []

    allowed = available_ids(context)
    results = []

    for item in context.get("playerHypotheses", [])[:8]:
        statement = item["text"]

        requested = {
            eid
            for eid in grounding.extract_ids(statement)
            if eid.startswith("E")
        }

        if not requested.issubset(allowed):
            continue

        assessment = verdict.assess(
            context, statement
        )

        results.append({
            "id": item["id"],
            "text": statement,
            "status": assessment.verdict.value,
            "evidence_ids": sorted({
                finding.evidence_id
                for finding in assessment.findings
            }),
        })

    return results


def reply(parts, ids):
    return {
        "answer": "\n\n".join(parts),
        "evidenceIds": sorted(set(ids)),
    }


def render_hypotheses(context):
    leads = build_leads(context)[:3]
    saved = evaluate_saved(context)

    parts = ["현재 수사 가설을 다시 정리했습니다."]
    ids = set()

    labels = {
        "SUPPORTED": "공개 기록으로 지지됨",
        "REFUTED": "공개 기록에 의해 반박됨 · 폐기 권고",
        "CONFLICTING": "상충하는 근거 존재 · 보류",
        "UNVERIFIED": "미검증 · 보류",
    }

    for item in saved:
        ids.update(item["evidence_ids"])

        parts.append(
            f"등록 가설 {item['id']}: {item['text']}\n"
            f"현재 판정: {labels[item['status']]}"
        )

    for index, lead in enumerate(leads, 1):
        ids.update(lead.evidence_ids)

        parts.append(
            f"새로운 조사 가설 후보 {index} (미검증)\n"
            f"[{' / '.join(lead.evidence_ids)}]\n"
            + "\n".join(lead.observations)
            + f"\n'{lead.topic}' 관련 기록이 "
              "연결됐을 가능성을 조사할 필요가 있습니다."
            + "\n대안 가설: 두 기록은 서로 독립적일 수 있습니다."
            + "\n판별 과제: "
            + " / ".join(lead.tasks)
        )

    if not saved and not leads:
        parts.append(
            "아직 비교 가능한 가설의 근거가 충분하지 않습니다."
        )

    parts.append(
        "후보는 확정 사실이 아닙니다. "
        "새로운 기록이 확보되면 현재 근거로 다시 평가하며, "
        "등록 가설을 임의로 삭제하지 않습니다."
    )

    return reply(parts, ids)


def render_plan(context):
    actions = build_actions(context)[:5]

    parts = ["현재 증거와 실제 면담 이력을 반영한 다음 조사 순서입니다."]
    ids = set()

    labels = {
        "CONFLICTING_TESTIMONY": "진술 상충",
        "NOT_INTERVIEWED": "해당 일정 면담 미확인",
        "CLAIM_RECORDED": "진술 확보 · 검증 필요",
        "UNRESOLVED": "면담 실시 · 미해결",
        "CROSS_CHECK_PENDING": "교차 검증 후보",
        "EVIDENCE_CHECK_PENDING": "추가 확인 후보",
        "RELATION_CHECK_PENDING": "공개 관계 검증 후보",
    }

    for index, action in enumerate(actions, 1):
        ids.update(action.evidence_ids)

        parts.append(
            f"{index}. [{' / '.join(action.evidence_ids)}]\n"
            f"{action.subject}\n"
            f"진행 상태: {labels[action.status]}\n"
            f"다음 행동: {action.instruction}"
        )

    if not actions:
        parts.append(
            "아직 구체적인 조사 계획을 세울 기록이 부족합니다."
        )

    return reply(parts, ids)


def render_conflicts(context):
    reviews = event_reviews(context)
    parts = ["예정 기록과 현재까지의 진술을 비교했습니다."]
    ids = set()
    conflicts = 0

    for review in reviews:
        event = review["event"]

        if review["status"] not in {
            "CONFLICTING_TESTIMONY", "UNRESOLVED"
        }:
            continue

        ids.add(event.evidence_id)

        if review["status"] == "CONFLICTING_TESTIMONY":
            conflicts += 1
            label = "같은 행동에 대한 진술이 상충합니다."
        else:
            label = (
                "면담했지만 해당 행동은 확인되지 않았습니다. "
                "이것만으로 모순이나 거짓말은 아닙니다."
            )

        answers = list(dict.fromkeys(
            item.answer
            for item in review["interviews"]
            if len(item.answer) <= 600
        ))[-3:]

        parts.append(
            f"[{event.evidence_id}] {event.source_text}\n"
            + "\n".join(f"진술: 「{a}」" for a in answers)
            + f"\n판정: {label}"
        )

    parts.append(
        f"직접 확인된 동일 명제 진술 상충: {conflicts}건.\n"
        "이 판정은 실제 범행이나 거짓말을 확정하지 않습니다."
    )

    return reply(parts, ids)


def render_relations(context):
    parts = ["현재 획득한 증거의 공개 관계를 검토했습니다."]
    ids = set()

    links = public_links(context)

    for eid, person, label in links[:15]:
        ids.add(eid)
        parts.append(f"[{eid}] 공개 연결: {person} · {label}")

    if not links:
        parts.append(
            "현재 자료에서 공개 승인된 증거-인물 관계를 "
            "확인하지 못했습니다."
        )

    for lead in build_leads(context)[:3]:
        ids.update(lead.evidence_ids)

        parts.append(
            f"[{' / '.join(lead.evidence_ids)}] "
            f"공통 조사 주제: {lead.topic}\n"
            "직접 관계가 입증된 것이 아니라 조사 후보입니다."
        )

    return reply(parts, ids)


def try_reply(context, question, history):
    # Preserve specific evidence and character handlers.
    if grounding.extract_ids(question):
        return None

    text = compact(question).rstrip(".?!")

    if text in {
        "수사계획",
        "수사진행",
        "수사진행상태",
        "조사계획",
        "수사계획세워줘",
    }:
        return render_plan(context)

    if text in {
        "가설후보",
        "가설목록재평가",
        "전체가설재평가",
        "가설목록검토",
        "가설상태",
    }:
        return render_hypotheses(context)

    if text in {
        "모순확인",
        "모순탐지",
        "진술모순확인",
        "진술모순분석",
    }:
        return render_conflicts(context)

    if text in {
        "공개관계분석",
        "사건관계분석",
        "증거관계분석",
    }:
        return render_relations(context)

    # Keep the established early-game pipeline.
    if len(available_ids(context)) < 3:
        return None

    if text in {
        "내가놓친가능성은뭐야",
        "새로운가설을제안해줘",
        "다른가능성도알려줘",
    }:
        return render_hypotheses(context)

    if text in {
        "다음조사행동을추천해줘",
        "이미확인한질문은제외하고지금해야할조사를추천해줘",
        "지금무엇을조사해야해",
    }:
        return render_plan(context)

    return None


def try_verified_dialogue_reply(context, question):
    """Prioritize verified interview tasks without calling an LLM."""

    status = context.get("dialogueProgress")

    if not status or grounding.extract_ids(question):
        return None

    text = compact(question).rstrip(".?!")

    plan_questions = {
        "수사계획",
        "수사진행",
        "수사진행상태",
        "조사계획",
        "수사계획세워줘",
        "다음조사행동을추천해줘",
        "이미확인한질문은제외하고지금해야할조사를추천해줘",
        "지금무엇을조사해야해",
        "다음에뭘해야해",
        "이제어떻게할까",
        "다음조사",
    }

    conflict_questions = {
        "모순확인",
        "모순탐지",
        "진술모순확인",
        "진술모순분석",
    }

    if text not in plan_questions | conflict_questions:
        return None

    protected = bool(context.get("transcriptsExcluded"))

    if protected and status not in {
        "WITNESS_INTERVIEW_PENDING",
        "COUNSELING_INTERVIEW_PENDING",
    }:
        return None

    allowed = available_ids(context)

    if status == "INITIAL_ALIBI_PENDING":
        if context.get("chapter") != "CH01":
            return None

        message = (
            "우선 조사 과제: 문지혜의 초기 진술 확보\n"
            "사건 당일 밤 어디에 있었는지, "
            "누구와 함께 있었는지 직접 질문해 보세요."
        )
        ids = []

    elif status == "COUNSELING_INTERVIEW_PENDING":
        if "E15" not in allowed:
            return None

        message = (
            "우선 조사 과제: 상담 기록 면담\n"
            "확보한 상담 연락 기록을 정유라에게 제시하고 "
            "당시 상담 과정에서 어떤 이야기를 들었는지 "
            "확인하세요."
        )
        ids = ["E15"]

    elif status == "WITNESS_INTERVIEW_PENDING":
        if "E28" not in allowed:
            return None

        message = (
            "우선 조사 과제: 알리바이 면담\n"
            "확보한 알리바이 자료를 주청에게 제시하고 "
            "사건 당일 누구와 언제까지 함께 있었는지 "
            "확인하세요."
        )
        ids = ["E28"]

    elif status == "WITNESS_INTERVIEW_VERIFIED":
        if "E28" not in allowed:
            return None

        message = (
            "알리바이 관련 진술을 확보했습니다.\n"
            "확보한 진술을 다른 인물의 진술과 "
            "독립적인 행적 기록에 대조해 보세요."
        )
        ids = ["E28"]

    elif status == "ALIBI_CONFLICT_VERIFIED":
        if "E28" not in allowed:
            return None

        message = (
            "검증된 교차 면담 불일치: 1건.\n"
            "문지혜와 주청의 동행 지속 여부에 관한 "
            "진술이 일치하지 않습니다.\n"
            "동행 종료 시점과 이후 행적을 독립적인 "
            "기록으로 확인하세요. "
            "이 불일치만으로 범행을 확정할 수는 없습니다."
        )
        ids = ["E28"]

    else:
        return None

    # Preserve the existing investigation analysis.
    original = (
        render_conflicts(context)
        if text in conflict_questions
        else render_plan(context)
    )

    analysis = original["answer"]

    if text in conflict_questions:
        analysis = (
            "별도 분석: 일정 기록과 면담 이력\n"
            "위 교차 면담 판정은 아래 집계에 포함하지 않습니다.\n\n"
            + analysis
        )

    return reply(
        [message, analysis],
        [*ids, *original["evidenceIds"]],
    )
