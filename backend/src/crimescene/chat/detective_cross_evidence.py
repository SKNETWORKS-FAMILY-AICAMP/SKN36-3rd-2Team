"""Data-driven comparison of authorized public observations."""

from collections import defaultdict
from itertools import combinations
import re

from crimescene.chat import detective_grounding as grounding
from crimescene.chat import detective_intent as intent
from crimescene.chat import detective_relevance as relevance
from crimescene.chat import detective_observation_graph as observation
from crimescene.chat import detective_collaboration as collaboration
from crimescene.chat.detective_public_claims import collect


def group_claims(claims):
    groups = defaultdict(list)

    for claim in claims:
        groups[claim.evidence_id].append(claim)

    return dict(groups)


def shared_topics(left, right):
    left_topics = {
        topic for claim in left for topic in claim.topics
    }

    right_topics = {
        topic for claim in right for topic in claim.topics
    }

    return sorted(left_topics & right_topics)


def relationship_candidates(groups):
    candidates = []

    for left, right in combinations(sorted(groups), 2):
        topics = shared_topics(groups[left], groups[right])

        if topics:
            candidates.append((left, right, topics))

    return candidates


def render_sources(groups):
    parts = []

    for eid, claims in sorted(groups.items()):
        quotes = list(dict.fromkeys(
            claim.quote for claim in claims
        ))

        observations = list(dict.fromkeys(
            claim.observation for claim in claims
        ))

        parts.append(
            f"[{eid}]\n"
            + "\n".join(f"「{quote}」" for quote in quotes)
            + "\n"
            + "\n".join(observations)
        )

    return parts


def testimony_findings(context, evidence_ids, topics=None):
    parts = []

    for interview, event, quote in (
        observation.build(context).unresolved_interviews()
    ):
        if event.source_id not in evidence_ids:
            continue

        if topics and not any(
            topic in event.topic for topic in topics
        ):
            continue

        parts.append(
            f"[{interview.character}의 기존 진술]\n"
            f"「{quote}」\n"
            "이 진술은 해당 행동을 인정하거나 부정한 "
            "확정적인 진술이 아닙니다."
        )

    return list(dict.fromkeys(parts))


def tasks_for(groups):
    return list(dict.fromkeys(
        claim.task
        for claims in groups.values()
        for claim in claims
    ))


def result(parts, groups):
    return {
        "answer": "\n\n".join(parts),
        "evidenceIds": sorted(groups),
    }


def compare(groups, requested):
    if not requested.issubset(groups):
        return None

    selected = {
        eid: groups[eid] for eid in sorted(requested)
    }

    left, right = sorted(selected)

    topics = shared_topics(
        selected[left], selected[right]
    )

    parts = [
        f"{left}와 {right}의 기록을 대조했습니다.",
        *render_sources(selected),
    ]

    if topics:
        parts.append(
            "공통 조사 주제: " + ", ".join(topics)
            + "\n같은 사건이나 행동을 설명한다는 사실은 "
              "아직 확인되지 않았습니다."
        )
    else:
        parts.append(
            "두 기록에서 직접 일치하는 조사 주제를 "
            "확인하지 못했습니다. 같은 사건이라는 근거도, "
            "서로 모순된다는 근거도 부족합니다."
        )

    parts.append(
        "확인할 항목:\n"
        + "\n".join(
            f"- {task}" for task in tasks_for(selected)
        )
    )

    return result(parts, selected)


def assess_hypothesis(context, groups, statement):
    direct = {}

    for eid, claims in groups.items():
        matches = [
            claim for claim in claims
            if any(
                topic in statement
                for topic in claim.topics
            )
        ]

        if matches:
            direct[eid] = matches

    if not direct:
        return None

    # A related source is not automatically supporting evidence.
    indirect = {}

    for eid, claims in groups.items():
        if eid in direct:
            continue

        if any(
            shared_topics(claims, groups[direct_id])
            for direct_id in direct
        ):
            indirect[eid] = claims

    parts = [
        f"검토 중인 가설(미검증): {statement}",
        "직접 관련 기록:",
        *render_sources(direct),
        *testimony_findings(
            context,
            set(direct),
            {
                topic
                for claims in direct.values()
                for claim in claims
                for topic in claim.topics
                if topic in statement
            },
        ),
    ]

    if indirect:
        parts.extend([
            "추가로 조사할 간접 관련 기록:",
            *render_sources(indirect),
            "이 기록들은 관련 조사 후보이며 "
            "가설의 직접적인 지지 근거로 볼 수 없습니다.",
        ])

    parts.extend([
        "지지 판단: 현재 구조화된 기록은 관련 주제를 "
        "보여주지만 가설 자체를 입증하지 못합니다.",
        "반박 판단: 직접 반박하는 근거도 확인되지 않았습니다. "
        "정보 부족은 반박이나 입증이 아닙니다.",
        "가설 상태: 미검증 유지.",
    ])

    selected = {**direct, **indirect}

    parts.append(
        "다음 조사 과제:\n"
        + "\n".join(
            f"- {task}" for task in tasks_for(selected)
        )
    )

    return result(parts, selected)


def overview(context, groups):
    candidates = relationship_candidates(groups)

    parts = [
        "현재 확보한 자료를 종합하면 "
        "확인해야 할 수사 경로를 다음과 같이 나눌 수 있습니다."
    ]

    for left, right, topics in candidates:
        parts.append(
            f"[{left} ↔ {right}] "
            f"공통 조사 주제: {', '.join(topics)}.\n"
            "공통 주제는 확인되지만 동일 사건이나 "
            "인과관계는 아직 입증되지 않았습니다."
        )

    parts.extend(render_sources(groups))
    parts.extend(testimony_findings(context, set(groups)))

    parts.append(
        "다음 조사 과제:\n"
        + "\n".join(
            f"- {task}" for task in tasks_for(groups)
        )
    )

    uncovered = {
        item["id"]
        for item in context.get("evidence", [])
        if item["id"] not in grounding.PROTECTED_IDS
    } - set(groups)

    if uncovered:
        parts.append(
            "구조화 분석 범위 밖의 확보 증거: "
            + ", ".join(sorted(uncovered))
            + ". 해당 기록은 별도로 검토해야 합니다."
        )

    parts.append(
        "현 단계에서는 특정 인물의 범행 관여를 "
        "확정할 수 없습니다."
    )

    return result(parts, groups)


def try_reply(context, question, history):
    groups = group_claims(collect(context))

    # Keep the existing early-investigation pipeline.
    if len(groups) < 3:
        return None

    ids = grounding.extract_ids(question)

    if any(cid.startswith("C") for cid in ids):
        return None

    requested = {
        eid for eid in ids if eid.startswith("E")
    }

    if requested:
        if len(requested) == 2:
            return compare(groups, requested)
        return None

    if collaboration.interview_task(question, history):
        return None

    # Specific testimony and identity requests retain
    # the existing guarded handlers.
    if any(word in question for word in (
        "진술", "답변", "대답", "신원", "정체", "범인"
    )):
        return None

    if re.search(r"가설\s*\d+", question):
        hypothesis = next(
            (
                item["question"]
                for item in history
                if item["question"].startswith("플레이어 가설 ")
            ),
            "",
        )

        if hypothesis:
            statement = hypothesis.split(":", 1)[-1].strip()
            return assess_hypothesis(
                context, groups, statement
            )

        return None

    if relevance.is_natural_hypothesis(question):
        return assess_hypothesis(
            context, groups, question
        )

    investigative_terms = (
        "수사", "조사", "증거", "단서", "자료",
        "의심", "가능성", "방향", "우선",
        "중요", "다음", "어떻게",
    )

    if any(word in question for word in investigative_terms):
        return overview(context, groups)

    return None
