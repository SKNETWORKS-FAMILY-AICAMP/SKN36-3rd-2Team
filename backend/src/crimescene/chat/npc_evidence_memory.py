"""Deterministic recall of explicitly presented evidence."""

import re
from dataclasses import dataclass


from crimescene.chat.npc_input_security import (
    history_question_allowed,
    protected_request,
)
from crimescene.scenario.schemas.game_state import GamePhase


@dataclass(frozen=True)
class PresentationAnchor:
    session_id: str
    character_id: str
    evidence_ids: tuple[str, ...]
    revision: int


LAST_EVIDENCE_PATTERN = re.compile(
    r"(?:제가|내가)?\s*"
    r"(?:마지막으로|가장\s*최근에|아까|방금)\s*"
    r"(?:제시한|제시했던|보여드린|보여준)\s*"
    r"(?:증거|자료)(?:는|가|이)?\s*"
    r"(?:무엇인가요|무엇이었나요|뭐예요|뭐였나요|뭔가요)"
    r"[.!?~]*"
)


def is_last_evidence_question(question: str) -> bool:
    if (
        not isinstance(question, str)
        or not 1 <= len(question.strip()) <= 120
        or protected_request(question)
        or not history_question_allowed(question)
    ):
        return False

    return LAST_EVIDENCE_PATTERN.fullmatch(
        question.strip()
    ) is not None


def authorized_presentation_ids(
    state,
    character_id: str,
    evidence_ids,
) -> tuple[str, ...]:
    from crimescene.chat.npc_shared_evidence import PROTECTED_IDS

    if (
        state.case_id != "CASE-001"
        or state.content_version != "case001_1120"
        or state.phase != GamePhase.INVESTIGATION
        or state.current_chapter == "CH00"
        or character_id not in state.unlocked_characters
        or not isinstance(evidence_ids, (tuple, list))
        or not 1 <= len(evidence_ids) <= 2
        or any(
            not isinstance(eid, str)
            or re.fullmatch(r"E\d{2}", eid) is None
            for eid in evidence_ids
        )
        or len(set(evidence_ids)) != len(evidence_ids)
    ):
        return ()

    for eid in evidence_ids:
        item = state.evidence.get(eid)

        if (
            eid in PROTECTED_IDS
            or item is None
            or item.stage not in {"found", "resolved"}
        ):
            return ()

    return tuple(evidence_ids)


def presentation_names(evidence_ids, evidence_rules):
    from crimescene.scenario.schemas.evidence import EvidenceRule

    names = []

    for eid in evidence_ids:
        rule = (
            evidence_rules.get(eid)
            if evidence_rules is not None
            else None
        )

        name = rule.name if isinstance(rule, EvidenceRule) else eid

        if not 1 <= len(name) <= 120 or not name.isprintable():
            name = eid

        names.append(name)

    return tuple(names)


def build_last_evidence_reply(
    state,
    character_id: str,
    question: str,
    evidence_ids,
    evidence_names=(),
) -> str | None:
    if not is_last_evidence_question(question):
        return None

    ids = authorized_presentation_ids(
        state, character_id, evidence_ids
    )

    if not ids:
        return "확인할 수 있는 증거 제시 기록이 없습니다."

    labels = ids

    if (
        isinstance(evidence_names, (tuple, list))
        and len(evidence_names) == len(ids)
        and all(
            isinstance(name, str)
            and 1 <= len(name) <= 120
            and name.isprintable()
            for name in evidence_names
        )
    ):
        labels = tuple(evidence_names)

    return (
        "마지막으로 제시하신 증거는 "
        + ", ".join(labels)
        + "입니다."
    )
