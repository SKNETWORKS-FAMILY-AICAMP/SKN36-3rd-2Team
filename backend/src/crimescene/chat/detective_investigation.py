"""Player-scoped investigation planning and hypothesis lifecycle."""

from dataclasses import dataclass
from collections.abc import Mapping
from hashlib import sha256
from itertools import combinations
import re

from crimescene.chat import detective_grounding as grounding
from crimescene.chat import detective_claim_verdict as verdict
from crimescene.chat import detective_reasoning as reasoning
from crimescene.chat import detective_cross_evidence as cross
from crimescene.chat.detective_public_claims import collect_extended
from crimescene.chat.detective_state import ConversationState
from crimescene.scenario.investigation_progress import objective_priority
from crimescene.scenario.public_labels import public_evidence_label
from crimescene.text.korean import with_particle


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


_PUBLIC_ACTION_LABELS = {
    "inspect-e11-a": "앨범 원본 조사",
    "inspect-e12-a": "학생회 회람 자료 조사",
    "inspect-e12-b": "관련 진술 확인",
    "inspect-e13-a": "재단 기록 열람",
    "inspect-e14-a": "학적 관련 기록 조사",
    "inspect-e14-b": "학적 기록 진술 확인",
    "inspect-e15-a": "상담 기록 면담",
    "inspect-e16-a": "영상 원본 확인",
    "inspect-e17-a": "회계 자료 조사",
    "inspect-e18-a": "우편 접수 기록 조사",
    "inspect-e19-a": "접수 기록 조사",
    "inspect-e20-a": "사무실 자료 조사",
    "inspect-e21-a": "출입카드 기록 조사",
    "inspect-e22-a": "보안 질문 확인",
    "inspect-e24-a": "행사 촬영본 확인",
    "inspect-e25-b": "통합 관제 기록 조회",
    "inspect-e26-a": "파일 기록 조회",
    "inspect-e27-a": "보관 문서 대조",
    "inspect-e28-a": "관련 인물 알리바이 면담",
    "inspect-e29-a": "보존 자료 확인",
    "inspect-emergency-door-record": "비상문 기록 조회",
    "inspect-sensor-record": "시설 센서 기록 조회",
}

_PUBLIC_SCENE_LABELS = {
    "SC-0102": "1층 안내데스크",
    "SC-0103": "2층 신기범 사무실",
    "SC-0104": "1층 로비의 행사 자료",
    "SC-0201": "학생회 자료 구역",
    "SC-0202": "2층 기록실",
    "SC-0203": "2층 행정 자료 보관 구역",
    "SC-0204": "면담실",
    "SC-0205": "행정 자료 보관 구역",
    "SC-0302": "보안 통제실",
    "SC-0303": "보안 통제실",
    "SC-0304": "1층 로비의 행사 포스터",
    "SC-0305": "면담실",
    "SC-0306": "2층 기록실",
    "SC-0308": "내부 계단",
    "SC-0309": "보안 통제실",
    # E29/SC-0402 is rendered by the existing office computer hotspot.
    # Keep the guide's navigation target aligned with that public UI route.
    "SC-0402": "2층 신기범 사무실",
}

_PUBLIC_SCENE_LOCATION_IDS = {
    "SC-0102": "lobby",
    "SC-0103": "office",
    "SC-0104": "lobby",
    "SC-0201": "album",
    "SC-0202": "records",
    "SC-0203": "records",
    "SC-0204": "interview",
    "SC-0205": "records",
    "SC-0302": "security",
    "SC-0303": "security",
    "SC-0304": "lobby",
    "SC-0305": "interview",
    "SC-0306": "records",
    "SC-0308": "stairs",
    "SC-0309": "security",
    "SC-0402": "office",
}

# Some approved actions use a content scene shared with the story event while
# the actual investigation UI exposes a different, already-published hotspot.
# Guidance follows the UI route without changing the server action contract.
_PUBLIC_ACTION_SCENE_OVERRIDES = {
    "inspect-e11-a": ("옛 교실·졸업앨범실의 앨범 보관함", "album"),
    "inspect-e13-a": ("2층 기록실의 문서 보관함", "records"),
    "inspect-e14-a": ("2층 기록실의 행정 자료 보관 구역", "records"),
    "inspect-e24-a": ("1층 로비의 행사 포스터", "lobby"),
    "inspect-e26-a": ("2층 신기범 사무실", "office"),
}


def _public_action_label(action_id, action):
    return _PUBLIC_ACTION_LABELS.get(
        action_id,
        "관련 조사 자료 확인" if action is not None
        else "관련 조사",
    )


def _public_scene_label(action, action_id=None):
    override = _PUBLIC_ACTION_SCENE_OVERRIDES.get(action_id)
    if override is not None:
        return override[0]
    return _PUBLIC_SCENE_LABELS.get(
        getattr(action, "scene_id", ""),
        "현재 공개된 조사 장소",
    )


def _public_scene_location_id(action, action_id=None):
    override = _PUBLIC_ACTION_SCENE_OVERRIDES.get(action_id)
    if override is not None:
        return override[1]
    return _PUBLIC_SCENE_LOCATION_IDS.get(
        getattr(action, "scene_id", ""),
    )


def _public_npc_name(character_id, npc_names):
    if not character_id:
        return "관련 인물"

    name = (npc_names or {}).get(character_id)
    return name if isinstance(name, str) and name.strip() else "관련 인물"


def _collected_ids(state):
    return {
        evidence_id
        for evidence_id, evidence in state.evidence.items()
        if evidence.stage in {"found", "resolved"}
    }


def _is_official_seomiran_interview_complete(state):
    """Mirror the approved SC-0203 completion predicate without mutation."""

    return (
        state.current_chapter == "CH02"
        and "CH02" in state.unlocked_chapters
        and {"E13", "E14"}.issubset(_collected_ids(state))
        and "C08" in state.unlocked_characters
        and "ACT_SC0203_COMPLETED" in state.flags
        and "E14" in state.presented.get("C08", [])
        and state.npc_stages.get("C08", 1) >= 2
    )


def _seomiran_interview_step(
    state,
    *,
    actions,
    find_action_for_evidence,
    npc_names,
):
    collected = _collected_ids(state)

    # The special interview is available only after the same evidence checks
    # used by POST /scene-completions/sc-0203 have passed.
    if {"E13", "E14"}.issubset(collected) and "C08" in state.unlocked_characters:
        return {
            "kind": "NPC_DIALOGUE",
            "reason": None,
            "actionLabel": "학적 변경 경위 공식 면담",
            "location": "면담실",
            "locationId": "interview",
            "characterId": "C08",
            "characterName": _public_npc_name("C08", npc_names),
            "sourceEvidenceIds": ["E14"],
            "chapter": "CH02",
        }

    # Before the official interview, follow the approved field chain.  This
    # prevents the postal action from being suggested while it is locked.
    # E14-B is an alternative dialogue route, not the official interview.
    # Use the approved field chain in order; do not suggest a locked action.
    for evidence_id, action_id in (
        ("E12", "inspect-e12-a"),
        ("E13", "inspect-e13-a"),
        ("E14", "inspect-e14-a"),
    ):
        if evidence_id not in collected:
            action = actions.get(action_id)
            if action is None:
                return None
            required = set(getattr(action, "required_evidence", ()))
            if not required.issubset(collected):
                for missing in sorted(required - collected):
                    prerequisite = find_action_for_evidence(missing)
                    if prerequisite and prerequisite.get("kind") != "BLOCKED":
                        return prerequisite
                return None
            if not set(getattr(action, "required_flags", ())).issubset(state.flags):
                return None
            return {
                "kind": "FIELD", "reason": None,
                "actionLabel": _public_action_label(action_id, action),
                "location": _public_scene_label(action, action_id),
                "locationId": _public_scene_location_id(action, action_id),
                "characterId": None, "characterName": None,
                "sourceEvidenceIds": sorted(required), "chapter": "CH02",
            }

    return None


def _needs_seomiran_video_presentation(state):
    collected = _collected_ids(state)
    return (
        "E16" in collected
        and "C08" in state.unlocked_characters
        and "E16" not in state.presented.get("C08", [])
        and "E14" in state.presented.get("C08", [])
    )


def protected_contact_guidance(state, *, npc_names=None):
    """Read-only instructions for the existing approved consent path.

    Never create the contact flag, grant consent, reveal protected contents,
    or change the final reconstruction gate. Actual approval stays server-side.
    """
    from crimescene.scenario.e30_contact import (
        CONTACT_REQUEST_FLAG, CONTACT_NPC, CONTACT_PAIR, meets_contact_requirements,
    )
    if not meets_contact_requirements(state):
        return None
    if CONTACT_REQUEST_FLAG in state.flags:
        label = "본인 동의 진술 확인"
        instruction = (
            "서미란 면담 화면에서 열람 동의 창이 표시되면 내용을 읽고 동의 여부를 선택하세요. "
            "동의 및 승인 조건이 충족되면 화면에 나타나는 진술 확보 버튼을 확인하세요."
        )
    else:
        label = "승인서·접수증 동시 제시"
        instruction = (
            "면담실에서 서미란에게 학적 변경 승인서와 우편 접수 기록을 "
            "같은 질문에 함께 제시하세요. 승인되면 열람 동의 절차를 확인할 수 있습니다."
        )
    return {
        "kind": "NPC_DIALOGUE", "reason": None, "actionLabel": label,
        "location": "면담실", "locationId": "interview", "characterId": CONTACT_NPC,
        "characterName": (npc_names or {}).get(CONTACT_NPC) or "서미란",
        "sourceEvidenceIds": sorted(CONTACT_PAIR), "chapter": "CH04",
        "instruction": instruction,
    }


def build_investigation_guide(
    state,
    *,
    objective_rules=(),
    inference_rules=(),
    action_candidates=None,
    approved_action_ids=frozenset(),
    dialogue_only_actions=frozenset(),
    dialogue_mode=False,
    npc_names=None,
    evidence_labels=None,
    objective_labels=None,
    chapter_rules=None,
    advanceable_chapters=(),
    chapter_blockers=None,
):
    """Build a safe, release-bound next-action projection.

    The projection contains only public labels and already collected evidence
    IDs. It never returns an uncollected target ID or a private release row.
    Objective, inference, acquisition, and dialogue rules are supplied by the
    approved runtime instead of being reimplemented here.
    """

    from crimescene.scenario.investigation_progress import (
        collected_evidence,
        objective_status,
        project_objective_rule,
    )

    if state is None:
        raise TypeError("state가 필요합니다.")

    acquired = set(collected_evidence(state))
    flags = set(state.flags)
    unlocked = set(state.unlocked_characters)
    candidates = action_candidates or {}
    approved = set(approved_action_ids)
    if not approved:
        approved = set(candidates)

    actions = {
        action_id: action
        for action_id, action in candidates.items()
        if action_id in approved
        and getattr(action, "chapter", None) == state.current_chapter
    }

    # The current objective remains chapter-scoped, but a blocked CH04 gate
    # must still point a player back to an already-unlocked branch.  Keep this
    # second view read-only and limited to approved actions in revisitable
    # chapters; it is only a navigation projection, never a new gate.
    from crimescene.scenario.chapter_progress import can_revisit_investigation_chapter

    revisitable_chapters = {state.current_chapter}
    revisitable_chapters.update(
        chapter for chapter in state.unlocked_chapters
        if can_revisit_investigation_chapter(state, chapter)
    )
    cross_actions = {
        action_id: action
        for action_id, action in candidates.items()
        if action_id in approved
        and getattr(action, "chapter", None) in revisitable_chapters
    }

    projected_rules = (
        project_objective_rule(rule)
        for rule in objective_rules
    )

    rules = tuple(
        rule for rule in projected_rules
        if rule.chapter == state.current_chapter
    )

    objective_rows = [
        (rule, objective_status(state, rule))
        for rule in rules
    ]
    active_rows = [
        item for item in objective_rows
        if item[1] == "ACTIVE"
    ]
    incomplete_rows = [
        item for item in objective_rows
        if item[1] != "COMPLETED"
    ]
    selected = (active_rows or incomplete_rows or objective_rows)
    selected = sorted(
        selected,
        key=lambda item: (
            0 if item[1] == "ACTIVE" else 1,
            objective_priority(getattr(item[0], "objective_id", "")),
            getattr(item[0], "objective_id", ""),
        ),
    )
    selected_rule, selected_status = selected[0] if selected else (None, None)

    visited = set()

    def find_action_for_evidence(evidence_id, trail=(), pool=None):
        pool = actions if pool is None else pool
        options = [
            (action_id, action)
            for action_id, action in pool.items()
            if getattr(action, "evidence_id", None) == evidence_id
            and action_id not in trail
        ]
        options.sort(key=lambda item: item[0])

        for action_id, action in options:
            step = resolve_action(action_id, action, (*trail, action_id), pool)
            if step is not None:
                return step

        return None

    def resolve_action(action_id, action, trail=(), pool=None):
        if action_id in visited:
            return None

        if getattr(action, "evidence_id", None) in acquired:
            return None

        missing_required = sorted(
            set(getattr(action, "required_evidence", ())) - acquired
        )
        for evidence_id in missing_required:
            prerequisite = find_action_for_evidence(
                evidence_id,
                trail,
                pool,
            )
            if prerequisite is not None:
                return prerequisite

        any_evidence = set(getattr(action, "any_evidence", ()))
        if any_evidence and not any_evidence.intersection(acquired):
            for evidence_id in sorted(any_evidence):
                prerequisite = find_action_for_evidence(
                    evidence_id,
                    trail,
                    pool,
                )
                if prerequisite is not None:
                    return prerequisite

        missing_flags = sorted(
            set(getattr(action, "required_flags", ())) - flags
        )
        if missing_flags:
            return {
                "kind": "BLOCKED",
                "reason": "선행 조사 또는 추론을 먼저 완료하세요.",
                "actionLabel": _public_action_label(action_id, action),
                "location": _public_scene_label(action, action_id),
                "locationId": _public_scene_location_id(action, action_id),
                "characterId": None,
                "characterName": None,
                "sourceEvidenceIds": sorted(
                    acquired.intersection(
                        set(getattr(action, "required_evidence", ()))
                    )
                ),
            }

        character_id = getattr(action, "required_character", None)
        if character_id and character_id not in unlocked:
            return {
                "kind": "BLOCKED",
                "reason": "관련 인물의 공개 조건을 먼저 확인하세요.",
                "actionLabel": _public_action_label(action_id, action),
                "location": "면담실",
                "locationId": "interview",
                "characterId": None,
                "characterName": None,
                "sourceEvidenceIds": sorted(
                    acquired.intersection(
                        set(getattr(action, "required_evidence", ()))
                    )
                ),
            }

        visited.add(action_id)
        is_dialogue = (
            dialogue_mode is True
            and action_id in set(dialogue_only_actions)
        )

        return {
            "kind": "NPC_DIALOGUE" if is_dialogue else (
                "NPC_ACTION" if character_id else "FIELD"
            ),
            "reason": None,
            "actionLabel": _public_action_label(action_id, action),
            "location": "면담실" if character_id else _public_scene_label(action, action_id),
            "locationId": (
                "interview" if character_id
                else _public_scene_location_id(action, action_id)
            ),
            "characterId": character_id,
            "characterName": (
                _public_npc_name(character_id, npc_names)
                if character_id else None
            ),
            "sourceEvidenceIds": sorted(
                acquired.intersection(
                    set(getattr(action, "required_evidence", ()))
                    | set(getattr(action, "any_evidence", ()))
                )
            ),
            "chapter": getattr(action, "chapter", None),
        }

    expanded_live = (
        state.case_id == "CASE-001"
        and state.content_version == "case001_1120"
        and state.phase == "INVESTIGATION"
        and state.outcome in (None, "ONGOING")
        and state.current_chapter in state.unlocked_chapters
    )
    display_title = None
    display_objective_id = None
    step = None
    if selected_rule is not None:
        targets = sorted(
            set(getattr(selected_rule, "target_evidence", ())) - acquired
        )
        for target in targets:
            step = find_action_for_evidence(target)
            if step is not None:
                break

    comparisons = []
    for rule in inference_rules:
        if getattr(rule, "chapter", None) != state.current_chapter:
            continue
        inference_id = getattr(rule, "inference_id", None)
        if inference_id in flags:
            continue
        evidence_ids = set(getattr(rule, "evidence_ids", ()))
        required_flags = set(getattr(rule, "required_flags", ()))
        if (
            evidence_ids
            and evidence_ids.issubset(acquired)
            and required_flags.issubset(flags)
        ):
            comparisons.append(tuple(sorted(evidence_ids)))

    # Approved comparisons from a revisitable branch are actionable too.  A
    # player can submit them without changing chapters; do not include an
    # uncollected or already-completed rule.
    cross_comparisons = []
    for rule in inference_rules:
        rule_chapter = getattr(rule, "chapter", None)
        if rule_chapter == state.current_chapter or rule_chapter not in revisitable_chapters:
            continue
        inference_id = getattr(rule, "inference_id", None)
        if inference_id in flags:
            continue
        evidence_ids = set(getattr(rule, "evidence_ids", ()))
        required_flags = set(getattr(rule, "required_flags", ()))
        if evidence_ids and evidence_ids.issubset(acquired) and required_flags.issubset(flags):
            cross_comparisons.append(tuple(sorted(evidence_ids)))

    target_rule = (chapter_rules or {}).get("CH04") if hasattr(chapter_rules, "get") else None
    readiness = None
    if (
        target_rule is not None
        or "CH04" in set(advanceable_chapters)
        or "CH04" in set(state.unlocked_chapters)
        or bool((chapter_blockers or {}).get("CH04"))
    ):
        readiness = {
            "targetChapter": "CH04",
            "ready": "CH04" in set(advanceable_chapters) or "CH04" in set(state.unlocked_chapters),
            "blockers": list((chapter_blockers or {}).get("CH04", ())),
            "revisitChapter": None,
            "mandatory": True,
        }
    if target_rule is not None and readiness is not None and not readiness["ready"]:
        missing_evidence = set(getattr(target_rule, "required_evidence", ())) - acquired
        readiness["missingEvidenceCount"] = len(missing_evidence)
        missing_flags = set(getattr(target_rule, "required_flags", ())) - flags
        # The CH03 release path deliberately compares E20/E26 before the
        # later E27 document can be collected. Keep this order explicit so a
        # missing final evidence slot does not mask the approved inference.
        audit_comparison = None
        if (
            state.current_chapter == "CH03"
            and {"E20", "E26"}.issubset(acquired)
            and "INF_POST_EVENT_DELETE" not in flags
        ):
            audit_comparison = next(
                (pair for pair in [*comparisons, *cross_comparisons]
                 if set(pair) == {"E20", "E26"}),
                None,
            )

        if audit_comparison is not None:
            readiness["nextAction"] = {
                "kind": "COMPARISON",
                "actionLabel": "승인된 증거 비교",
                "location": "증거 비교 화면",
                "locationId": None,
                "characterId": None,
                "characterName": None,
                "sourceEvidenceIds": list(audit_comparison),
                "chapter": state.current_chapter,
                "toolId": "evidence",
            }
        elif missing_evidence:
            cross_step = None
            for evidence_id in sorted(missing_evidence):
                cross_step = find_action_for_evidence(evidence_id, pool=cross_actions)
                if cross_step is not None:
                    break
            if cross_step is not None:
                readiness["revisitChapter"] = cross_step.get("chapter")
                readiness["nextAction"] = cross_step
        elif missing_flags:
            for comparison in [*comparisons, *cross_comparisons]:
                readiness["nextAction"] = {
                    "kind": "COMPARISON",
                    "actionLabel": "승인된 증거 비교",
                    "location": "증거 비교 화면",
                    "locationId": None,
                    "characterId": None,
                    "characterName": None,
                    "sourceEvidenceIds": list(comparison),
                    "chapter": state.current_chapter,
                    "toolId": "evidence",
                }
                break
        if readiness.get("nextAction") is None and readiness["blockers"]:
            readiness["nextAction"] = {
                "kind": "BLOCKED",
                "actionLabel": "필수 후속 조사",
                "location": "현재 공개된 조사 장소",
                "locationId": None,
                "characterId": None,
                "characterName": None,
                "sourceEvidenceIds": [],
                "chapter": state.current_chapter,
            }
    if readiness is not None:
        readiness.setdefault("missingEvidenceCount", 0)
    if readiness is not None and readiness.get("nextAction") and readiness["nextAction"].get("chapter") != state.current_chapter:
        readiness["revisitChapter"] = readiness["nextAction"].get("chapter")

    # A chapter gate is a mandatory server-owned path.  When the ordinary
    # objective list is complete (or absent), continue with the next approved
    # gate action instead of returning a generic "no next action" message.
    if (
        state.current_chapter == "CH03"
        and isinstance(readiness, dict)
        and not readiness.get("ready")
        and isinstance(readiness.get("nextAction"), dict)
        and (
            selected_rule is None
            or selected_status == "COMPLETED"
        )
    ):
        step = readiness["nextAction"]

    # Official CH02 interview and evidence presentation are separate approved
    # transitions.  The field action for E18 is deliberately not suggested
    # until the interview flag is present, and a collected video is surfaced
    # as a presentation task instead of repeating a refusal.
    if expanded_live and state.current_chapter == "CH01" and "E11" not in acquired and "E20" in acquired:
        if step is None or getattr(selected_rule, "objective_id", None) == "OBJ_FIND_STUDENT_RECORD":
            visited.discard("inspect-e11-a")
            album = find_action_for_evidence("E11")
            if album is not None and album.get("kind") == "FIELD":
                step = album
                display_title = "학생 기록 조사"
                display_objective_id = "GUIDANCE_CH01_ALBUM"

    if state.current_chapter == "CH02":
        if not _is_official_seomiran_interview_complete(state):
            interview_step = _seomiran_interview_step(
                state,
                actions=actions,
                find_action_for_evidence=lambda eid: find_action_for_evidence(eid, pool=cross_actions),
                npc_names=npc_names,
            )
            if interview_step is not None:
                step = interview_step
                if expanded_live:
                    display_title = step["actionLabel"]
                    display_objective_id = "GUIDANCE_CH02_INTERVIEW_CHAIN"
            elif expanded_live and step and step.get("actionLabel") in {
                "학적 관련 기록 조사", "학적 기록 진술 확인", "우편 접수 기록 조사",
            }:
                # The required approved field step is not available. Do not
                # fall back to a later, currently locked route.
                step = None
        elif _needs_seomiran_video_presentation(state):
            step = {
                "kind": "NPC_DIALOGUE",
                "reason": None,
                "actionLabel": "영상 원본 제시",
                "location": "면담실",
                "locationId": "interview",
                "characterId": "C08",
                "characterName": _public_npc_name("C08", npc_names),
                "sourceEvidenceIds": ["E16"],
                "chapter": "CH02",
            }

    # CCTV record must be checked with the actual security NPC, not by
    # repeatedly submitting an unrelated comparison.
    if (
        expanded_live and state.current_chapter == "CH03"
        and "E22" not in acquired and "C04" in unlocked
        and "inspect-e22-a" in actions
        and (
            getattr(selected_rule, "objective_id", None) == "OBJ_FIND_SHUTDOWN_REASON"
            or ("E21" in acquired and "E28" not in acquired and (
                step is None or step.get("kind") in {"COMPARISON", "BLOCKED"}
            ))
        )
    ):
        security = resolve_action("inspect-e22-a", actions["inspect-e22-a"])
        if security is not None and security.get("kind") in {"NPC_ACTION", "NPC_DIALOGUE"}:
            step = security
        else:
            # The same route may already have been resolved during this call.
            if step and step.get("characterId") == "C04":
                security = step
        if security is not None and security.get("characterId") == "C04":
            step = security
            step["characterName"] = (npc_names or {}).get("C04") or "최민석"
            step["instruction"] = "면담실에서 최민석에게 CCTV 중단 경위를 질문하고 관련 자료 확인 항목을 조사하세요."
            display_title = "CCTV 중단 원인 조사"
            display_objective_id = "OBJ_FIND_SHUTDOWN_REASON"

    # A current-chapter comparison is itself an actionable next step.  Do not
    # leave the player with the fallback text when no field objective remains.
    if step is None and comparisons:
        comparison = next(
            (pair for pair in comparisons if state.current_chapter == "CH02" and set(pair) == {"E14", "E16", "E18"}),
            comparisons[0],
        )
        step = {
            "kind": "COMPARISON",
            "reason": None,
            "actionLabel": "승인된 증거 비교",
            "location": "증거 비교 화면",
            "locationId": None,
            "characterId": None,
            "characterName": None,
            "sourceEvidenceIds": list(comparison),
            "chapter": state.current_chapter,
            "toolId": "evidence",
        }

    if expanded_live:
        consent_step = protected_contact_guidance(state, npc_names=npc_names)
        if consent_step is not None:
            # This is optional DEEP follow-up. Existing ending rules remain unchanged.
            step = consent_step
            display_title = "본인 동의 진술 확인 (심화 조사)"
            display_objective_id = "GUIDANCE_CH04_CONSENT"
        elif step is not None and state.current_chapter == "CH02" and step.get("kind") == "COMPARISON" and set(step.get("sourceEvidenceIds", ())) == {"E14", "E16", "E18"}:
            display_title = "2016년 기록 교차 검토"
            display_objective_id = "GUIDANCE_CH02_REVIEW"
        elif step is not None and selected_status in {None, "COMPLETED", "LOCKED"} and state.current_chapter in {"CH01", "CH02", "CH04"}:
            display_title = step.get("actionLabel") or "후속 조사"
            display_objective_id = "GUIDANCE_NEXT_ACTION"

    e28_acquired = "E28" in acquired
    followup_interview = (
        e28_acquired
        and "C06" in unlocked
        and (
            "E28" not in state.presented.get("C06", [])
            or "K-C06-02" not in state.disclosed_cards
        )
    )

    objective_id = (
        getattr(selected_rule, "objective_id", None)
        if selected_rule is not None else None
    )
    objective_title = (
        (objective_labels or {}).get(objective_id)
        or "현재 수사 목표"
    )

    if display_title:
        objective_title = display_title
        objective_id = display_objective_id or objective_id
        selected_status = "ACTIVE"
    elif expanded_live and state.current_chapter == "CH04" and step is None and selected_status in {None, "COMPLETED"}:
        objective_title = "최종 추리 준비"

    if (
        expanded_live and state.current_chapter == "CH03"
        and isinstance(step, dict) and step.get("kind") == "COMPARISON"
        and set(step.get("sourceEvidenceIds") or ()) == {"E20", "E26"}
    ):
        objective_id = "GUIDANCE_CH03_AUDIT_COMPARISON"
        objective_title = "파일 삭제 기록 교차 검토"
        selected_status = "ACTIVE"

    next_chapter = (
        "CH02" if (
            expanded_live and state.current_chapter == "CH01"
            and step is None and selected_status in {None, "COMPLETED"}
            and {"E11", "E20"}.issubset(acquired)
            and "CH02" in set(advanceable_chapters)
        ) else None
    )
    if (
        expanded_live and state.current_chapter == "CH00"
        and "CH01" in set(advanceable_chapters)
    ):
        next_chapter = "CH01"
        objective_id = "GUIDANCE_CH00_INITIAL"
        objective_title = "수사 시작"
        selected_status = "ACTIVE"

    final_preparation = (
        expanded_live and state.current_chapter == "CH04"
        and step is None and selected_status in {None, "COMPLETED"}
        and isinstance(readiness, dict) and readiness.get("ready") is True
    )
    from crimescene.scenario.expanded_ending import FINAL_FLAG

    return {
        "nextChapter": next_chapter,
        "finalPreparation": final_preparation,
        "reconstructionCompleted": FINAL_FLAG in flags,
        "objectiveId": objective_id,
        "objectiveTitle": objective_title,
        "objectiveStatus": selected_status,
        "currentChapter": state.current_chapter,
        "step": step,
        "comparisons": comparisons,
        "followupInterview": followup_interview,
        "objectiveCompleted": selected_status == "COMPLETED",
        "sourceEvidenceIds": sorted(
            set(
                item
                for item in (step or {}).get("sourceEvidenceIds", [])
            )
        ),
        "chapterReadiness": readiness,
        "comparisonsAcrossChapters": cross_comparisons,
        "evidenceLabels": dict(evidence_labels or {}),
    }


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


def _guide_question(text):
    if text in {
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
        "힌트줘",
        "다음에어디로가야해",
        "누구에게물어봐야해",
        "사진속인물조사어떻게완료해",
        "사진을찾았는데왜목표가안끝나",
        "사진속인물조사가안끝나",
        "주청에게이미물어봤는데",
        "누구에게질문해야해",
        "어떤증거를제시해야해",
        "어떤자료를비교해야해",
        "왜비교해도새로운결과가없어",
        "왜진행이안돼",
        "지금뭘해야할지모르겠어요",
        "지금뭐해야할지모르겠어요",
        "뭘해야할지모르겠어요",
        "더구체적으로알려줘",
    }:
        return True

    return (
        "비교" in text
        and ("증거" in text or "자료" in text or "E" in text)
        and ("어떤" in text or "왜" in text or "안" in text)
    )


def render_investigation_guide(context):
    """Render only the safe projection built from approved runtime rules."""

    guide = context.get("investigationGuide")
    if not isinstance(guide, dict):
        return None

    title = guide.get("objectiveTitle") or "현재 수사 목표"
    status = guide.get("objectiveStatus")
    step = guide.get("step")
    ids = list(guide.get("sourceEvidenceIds") or ())
    evidence_labels = guide.get("evidenceLabels")

    def evidence_name(evidence_id):
        return public_evidence_label(evidence_id, evidence_labels)

    def evidence_names(evidence_ids):
        return [evidence_name(evidence_id) for evidence_id in evidence_ids]

    parts = [f"현재 목표: {title}"]
    next_chapter = guide.get("nextChapter")
    final_preparation = guide.get("finalPreparation") is True

    if next_chapter == "CH01":
        parts.append("프롤로그를 완료했습니다. 다음 챕터 메뉴에서 CH01로 이동하여 수사를 시작하세요.")
    elif next_chapter == "CH02":
        parts.append(
            "현재 챕터의 필수 조사를 완료했습니다. "
            "다음 챕터 메뉴에서 CH02로 이동해 2016년 학생 기록 조사를 진행하세요."
        )
    elif final_preparation:
        if guide.get("reconstructionCompleted"):
            parts.append("사건 재구성을 완료했습니다. 확보한 근거를 검토하고 범인 지목 화면에서 최종 추리를 진행하세요.")
        else:
            parts.append("다음 행동: 사건 재구성 화면에서 동기, 접근 가능성, 시간대, 은폐 정황의 핵심 근거를 정리하세요. 재구성을 완료한 후 범인 지목을 진행하세요.")
    elif isinstance(step, dict) and step.get("instruction"):
        parts.append("다음 행동: " + step["instruction"])
    elif (status == "COMPLETED" or guide.get("objectiveCompleted")) and not isinstance(step, dict):
        parts.append(
            "이 목표에 연결된 공개 자료 조사는 완료되었습니다. "
            "공개된 기록을 교차 검증하고 다음 미완료 목표를 확인하세요."
        )
    elif isinstance(step, dict):
        kind = step.get("kind")
        label = step.get("actionLabel") or "관련 조사"
        location = step.get("location") or "현재 공개된 조사 장소"
        character = step.get("characterName") or "관련 인물"

        if kind == "NPC_DIALOGUE":
            if label in {"영상 원본 제시", "학적 변경 경위 공식 면담"}:
                parts.append(
                    f"다음 행동: {location}에서 {character}에게 "
                    f"{with_particle(label, '을/를')} 진행하세요."
                )
            else:
                parts.append(
                    f"다음 행동: {location}에서 {character}에게 "
                    "관련 자료에 대해 질문하고, 확보한 자료를 제시해 "
                    "승인된 진술을 확인하세요."
                )
            parts.append(
                "직접 자료 확인 버튼이 막히면 같은 면담 화면에서 "
                "질문 또는 증거 제시 경로를 이용하세요."
            )
        elif kind == "NPC_ACTION":
            parts.append(
                f"다음 행동: {location}에서 {with_particle(character, '을/를')} 선택하고 "
                f"{with_particle(label, '을/를')} 진행하세요."
            )
        elif kind == "BLOCKED":
            parts.append(
                f"현재는 {with_particle(label, '을/를')} 바로 진행할 수 없습니다. "
                f"{step.get('reason') or '공개된 선행 조건을 먼저 확인하세요.'}"
            )
        elif kind == "COMPARISON":
            parts.append(
                f"다음 행동: {location}에서 {with_particle(label, '을/를')} "
                "진행하세요."
            )
        else:
            parts.append(
                f"다음 행동: {location}에서 {with_particle(label, '을/를')} 진행하세요."
            )
    else:
        parts.append(
            "현재 공개된 조사 상태에서 바로 수행할 다음 행동을 찾지 못했습니다. "
            "목표와 장소 접근 상태를 다시 확인하세요."
        )

    comparisons = [
        tuple(item) for item in guide.get("comparisons", ())
        if isinstance(item, (list, tuple))
    ]
    if comparisons:
        ids.extend(
            evidence_id
            for comparison in comparisons[:3]
            for evidence_id in comparison
            if evidence_id not in ids
        )
        parts.append(
            "확보한 자료 중 승인된 비교 조합이 있습니다: "
            + ", ".join(
                " + ".join(evidence_names(item))
                for item in comparisons[:3]
            )
            + ". 증거 비교 화면에서 하나씩 검토하세요."
        )

    # Preserve the read-only follow-up status, but do not mix optional
    # earlier interview advice into an already available final action.
    if guide.get("followupInterview") and not final_preparation:
        parts.append(
            "사진 자료 조사는 완료되어도 주청의 승인된 후속 진술 확인이 "
            "남아 있을 수 있습니다. 이미 확인한 면담을 반복하지 말고 "
            "확보한 알리바이 자료를 제시해 후속 진술을 확인하세요."
        )

    readiness = guide.get("chapterReadiness")
    # A later gate must not replace an executable current-chapter action.
    # Preserve the underlying readiness projection for other consumers.
    if final_preparation or next_chapter == "CH01" or (
        guide.get("currentChapter") in {"CH01", "CH02"}
        and (next_chapter or (isinstance(step, dict) and step.get("kind") != "BLOCKED"))
    ):
        readiness = None
    if isinstance(readiness, dict) and readiness.get("targetChapter") == "CH04":
        if readiness.get("ready"):
            if guide.get("currentChapter") == "CH04":
                if not (isinstance(step, dict) and step.get("instruction")):
                    parts.append("최종 추리 단계에서 사건 재구성 및 지목을 진행할 수 있습니다.")
            else:
                parts.append("최종 추리 단계로 이동할 준비가 되었습니다. 다음 챕터에서 진행하세요.")
        else:
            blockers = [str(item) for item in readiness.get("blockers", ()) if item]
            next_action = readiness.get("nextAction")
            revisit = readiness.get("revisitChapter")
            # Keep cross-chapter and blocked prerequisites visible. When the
            # current action and gate action are executable in CH03, avoid
            # repeating the same gate text or comparison in multiple sections.
            local_ch03 = (
                guide.get("currentChapter") == "CH03"
                and isinstance(step, dict) and step.get("kind") != "BLOCKED"
                and isinstance(next_action, dict) and next_action.get("kind") != "BLOCKED"
                and next_action.get("chapter") == "CH03"
                and revisit in (None, "CH03")
            )
            if local_ch03:
                same_action = all(
                    step.get(key) == next_action.get(key)
                    for key in ("kind", "actionLabel", "locationId", "characterId")
                ) and set(step.get("sourceEvidenceIds", ())) == set(next_action.get("sourceEvidenceIds", ()))
                compare_ids = next_action.get("sourceEvidenceIds", ())
                comparison_already_shown = (
                    next_action.get("kind") == "COMPARISON" and bool(compare_ids)
                    and any(set(compare_ids) == set(pair) for pair in comparisons[:3])
                )
                if not same_action and not comparison_already_shown:
                    if next_action.get("kind") == "COMPARISON" and compare_ids:
                        parts.append("이후 필수 비교: " + " + ".join(evidence_names(compare_ids)) + ".")
                    elif next_action.get("actionLabel"):
                        location = next_action.get("location") or "공개된 조사 장소"
                        label = next_action["actionLabel"]
                        parts.append(f"이후 필수 조사: {location}에서 {with_particle(label, '을/를')} 진행하세요.")
            elif blockers:
                parts.append("CH04 준비 상태: " + " ".join(dict.fromkeys(blockers)))
            if isinstance(next_action, dict) and not local_ch03:
                if revisit and revisit != context.get("chapter"):
                    parts.append(
                        f"다음 필수 조사는 {revisit} 재방문에서 이어집니다. "
                        "챕터 이동 메뉴에서 해당 기록 조사를 선택하세요."
                    )
                elif next_action.get("kind") == "COMPARISON":
                    ids_for_compare = next_action.get("sourceEvidenceIds", ())
                    if ids_for_compare:
                        parts.append(
                            "다음 필수 단계는 확보한 자료의 승인된 비교입니다: "
                            + " + ".join(evidence_names(ids_for_compare))
                            + "."
                        )
                elif next_action.get("actionLabel"):
                    parts.append(
                        "다음 필수 행동: "
                        + str(next_action["actionLabel"])
                        + "."
                    )

    rendered = reply(parts, ids)
    if isinstance(step, dict):
        rendered["nextLocationId"] = step.get("locationId")
        rendered["nextCharacterId"] = step.get("characterId")
        rendered["nextActionLabel"] = step.get("actionLabel")
        rendered["nextToolId"] = step.get("toolId")
    else:
        rendered["nextLocationId"] = None
        rendered["nextCharacterId"] = None
        rendered["nextActionLabel"] = None
        rendered["nextToolId"] = None

    if isinstance(readiness, dict):
        rendered["targetChapter"] = readiness.get("targetChapter")
        rendered["chapterReady"] = bool(readiness.get("ready"))
        rendered["chapterBlockers"] = list(readiness.get("blockers", ()))
        rendered["revisitChapter"] = readiness.get("revisitChapter")
        next_action = readiness.get("nextAction")
        if isinstance(next_action, dict) and not rendered.get("nextLocationId") and not (
            guide.get("currentChapter") == "CH03" and isinstance(step, dict)
            and step.get("kind") != "BLOCKED" and next_action.get("chapter") == "CH03"
            and step.get("toolId")
        ):
            rendered["nextLocationId"] = next_action.get("locationId")
            rendered["nextCharacterId"] = next_action.get("characterId")
            rendered["nextActionLabel"] = next_action.get("actionLabel")
            rendered["nextToolId"] = next_action.get("toolId")
        elif isinstance(next_action, dict) and not rendered.get("nextToolId"):
            rendered["nextToolId"] = next_action.get("toolId")
    else:
        rendered["nextToolId"] = None

    return rendered


def rule_based_guidance(context, question):
    """Return a deterministic plan without invoking an LLM.

    The same verified dialogue/action planners used by the detective agent are
    used here so an Ollama outage does not remove the player's only route to a
    next-action explanation.
    """

    if not isinstance(context, dict) or not isinstance(question, str):
        raise TypeError("context와 question이 필요합니다.")

    normalized = compact(question).rstrip(".?!")
    if _guide_question(normalized):
        guided = render_investigation_guide(context)
        if guided is not None:
            return guided

    verified = try_verified_dialogue_reply(context, question)

    if verified is not None:
        return verified

    planned = try_reply(context, question, [])

    if planned is not None:
        return planned

    return render_plan(context)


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
        "힌트줘",
        "다음에어디로가야해",
        "누구에게물어봐야해",
        "사진속인물조사어떻게완료해",
        "어떤증거를비교해야해",
        "왜진행이안돼",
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
