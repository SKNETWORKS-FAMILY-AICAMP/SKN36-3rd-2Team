"""CASE-001 서버 측 챕터 해금 및 전환 엔진."""

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from crimescene.scenario.schemas.game_state import (
    ChapterCode,
    GamePhase,
    GameState,
)
from crimescene.trigger.atomic_dialogue import SQLiteCase001Repository

CHAPTER_ORDER: tuple[ChapterCode, ...] = (
    "CH00",
    "CH01",
    "CH02",
    "CH03",
    "CH04",
)

VALID_EVIDENCE_STAGES = frozenset({"found", "resolved"})

# Issue #223: expanded NPC access is public from CH01.
EXPANDED_PUBLIC_NPC_IDS = tuple(
    f"C{i:02d}" for i in range(1, 11)
)


@dataclass(frozen=True, slots=True)
class ChapterUnlockRule:
    """서버에서만 등록하는 챕터 해금 조건."""

    target_chapter: ChapterCode
    required_evidence: frozenset[str] = field(default_factory=frozenset)
    required_flags: frozenset[str] = field(default_factory=frozenset)
    required_presentations: frozenset[str] = field(default_factory=frozenset)
    requires_completed_prologue: bool = False

    def __post_init__(self):
        if self.target_chapter not in CHAPTER_ORDER[1:]:
            raise ValueError("올바르지 않은 해금 대상 챕터입니다.")

        requirements = (
            self.required_evidence,
            self.required_flags,
            self.required_presentations,
        )

        if any(not isinstance(items, frozenset) for items in requirements):
            raise TypeError("해금 조건은 frozenset이어야 합니다.")

        # 조건이 없는 챕터를 실수로 공개하지 않도록 차단합니다.
        if type(self.requires_completed_prologue) is not bool:
            raise TypeError("Invalid prologue requirement")

        if self.requires_completed_prologue and self.target_chapter != "CH01":
            raise ValueError("Prologue gate is restricted to CH01")

        if not any(requirements) and not self.requires_completed_prologue:
            raise ValueError("최소 하나의 해금 조건이 필요합니다.")

        evidence_pattern = r"E(?:0[1-9]|[12][0-9]|30)"
        presentation_pattern = rf"C(?:0[1-9]|10):{evidence_pattern}"

        if any(
            not isinstance(item, str) or re.fullmatch(evidence_pattern, item) is None
            for item in self.required_evidence
        ):
            raise ValueError("올바르지 않은 필수 증거입니다.")

        if any(
            not isinstance(item, str) or not item.strip()
            for item in self.required_flags
        ):
            raise ValueError("올바르지 않은 필수 플래그입니다.")

        if any(
            not isinstance(item, str)
            or re.fullmatch(presentation_pattern, item) is None
            for item in self.required_presentations
        ):
            raise ValueError("올바르지 않은 증거 제시 조건입니다.")


def next_chapter_choices(
    state: GameState,
) -> tuple[ChapterCode, ...]:
    """Return candidate chapters for the pinned content version."""

    current = state.current_chapter

    if state.content_version == "case001_v7_1":
        index = CHAPTER_ORDER.index(current)
        return CHAPTER_ORDER[index + 1:index + 2]

    unlocked = set(state.unlocked_chapters)

    if {"CH02", "CH03", "CH04"}.issubset(unlocked):
        if current == "CH04":
            return ("CH02",)
        if current == "CH02":
            return ("CH04",)

    if current == "CH00":
        return ("CH01",)

    if current == "CH01":
        return tuple(
            chapter
            for chapter in ("CH02", "CH03")
            if chapter not in unlocked
        )

    if current in ("CH02", "CH03"):
        remaining = tuple(
            chapter
            for chapter in ("CH02", "CH03")
            if chapter not in unlocked
        )

        if remaining:
            return remaining

        if "CH04" not in unlocked:
            return ("CH04",)

    return ()



def can_revisit_investigation_chapter(
    state: GameState,
    target_chapter: ChapterCode,
) -> bool:
    """Permit revisits only between unlocked expanded branches."""
    return (
        state.case_id == "CASE-001"
        and state.content_version == "case001_1120"
        and state.phase == GamePhase.INVESTIGATION
        and state.outcome in (None, "ONGOING")
        and target_chapter != state.current_chapter
        and target_chapter in state.unlocked_chapters
        and {"CH02", "CH03"}.issubset(state.unlocked_chapters)
        and (
            (
                "CH04" not in state.unlocked_chapters
                and state.current_chapter in {"CH02", "CH03"}
                and target_chapter in {"CH02", "CH03"}
            )
            or (
                "CH04" in state.unlocked_chapters
                and {state.current_chapter, target_chapter} == {"CH02", "CH04"}
            )
        )
    )


CH03_SCHOLARSHIP_REVISIT_GUIDANCE = '2016년 기록 조사(CH02)로 돌아가 남은 장학금 기록 대조 퍼즐을 먼저 완료하세요. 완료 후 CH03으로 돌아오세요.'


def chapter_blocked_detail(
    state: GameState,
    rule: ChapterUnlockRule,
) -> str:
    """Return spoiler-free guidance without changing unlock rules."""

    default = "챕터 진행 조건이 충족되지 않았습니다."

    if state.content_version != "case001_1120":
        return default

    collected = {
        evidence_id
        for evidence_id, evidence in state.evidence.items()
        if evidence.stage in VALID_EVIDENCE_STAGES
    }

    missing = rule.required_evidence - collected

    # Keep the existing unlock rule intact while exposing the concrete next
    # step for the approved CH03 -> CH04 audit chain.
    if (
        state.current_chapter == "CH03"
        and rule.target_chapter == "CH04"
        and "E26" in rule.required_evidence
    ):
        if "E26" not in collected and "E20" in collected:
            return "신기범 사무실의 컴퓨터에서 파일 기록을 조회하세요."
        if (
            {"E20", "E26"}.issubset(collected)
            and "INF_POST_EVENT_DELETE" not in state.flags
        ):
            return (
                "일정 알림·미발송 메일과 파일 삭제 감사 로그를 비교하고 "
                "승인된 추론을 제출하세요."
            )
        if (
            "E27" in rule.required_evidence
            and "E27" not in collected
            and "INF_POST_EVENT_DELETE" in state.flags
        ):
            if (
                "E17" in missing
                and can_revisit_investigation_chapter(state, "CH02")
            ):
                return CH03_SCHOLARSHIP_REVISIT_GUIDANCE
            return "2층 기록실의 보관 문서를 대조하세요."

    if missing:
        return (
            f"다음 챕터 진행에 필요한 "
            f"단서가 {len(missing)}개 남았습니다. "
            "공개된 장소와 인물을 조사하세요."
        )

    if not rule.required_flags.issubset(state.flags):
        return (
            "공개된 자료를 비교하고 "
            "관련 인물을 추가 조사하세요."
        )

    for presentation in rule.required_presentations:
        npc_id, evidence_id = presentation.split(":", 1)

        if (
            evidence_id not in collected
            or evidence_id not in state.presented.get(npc_id, [])
        ):
            return "확보한 증거를 관련 인물에게 제시하세요."

    return default


def advance_chapter(
    state: GameState,
    *,
    rule: ChapterUnlockRule | None,
) -> GameState:
    """신뢰된 서버 규칙을 충족하면 다음 챕터 상태를 생성합니다."""

    if not isinstance(state, GameState):
        raise TypeError("GameState가 필요합니다.")

    if state.case_id != "CASE-001":
        raise ValueError("지원하지 않는 사건입니다.")

    if state.phase != GamePhase.INVESTIGATION:
        raise PermissionError("조사 단계에서만 챕터를 진행할 수 있습니다.")

    if state.outcome not in (None, "ONGOING"):
        raise PermissionError("종료된 게임에서는 챕터를 진행할 수 없습니다.")

    choices = next_chapter_choices(state)

    if not choices:
        raise PermissionError("No next chapter available")

    if not isinstance(rule, ChapterUnlockRule):
        raise PermissionError("Chapter rule required")

    next_chapter = rule.target_chapter

    revisit = can_revisit_investigation_chapter(state, next_chapter)

    if next_chapter not in choices and not revisit:
        raise PermissionError("Chapter transition not allowed")

    if state.content_version == "case001_v7_1":
        current_index = CHAPTER_ORDER.index(
            state.current_chapter
        )

        expected_unlocked = list(
            CHAPTER_ORDER[:current_index + 1]
        )

        if state.unlocked_chapters != expected_unlocked:
            raise ValueError("Invalid legacy chapter history")

    if rule.requires_completed_prologue and (
        state.content_version != "case001_1120"
        or state.current_chapter != "CH00"
    ):
        raise PermissionError("Invalid prologue transition")

    if next_chapter in state.unlocked_chapters and not revisit:
        raise PermissionError("Chapter already unlocked")

    collected = {
        evidence_id
        for evidence_id, evidence in state.evidence.items()
        if evidence.stage in VALID_EVIDENCE_STAGES
    }

    if not rule.required_evidence.issubset(collected):
        raise PermissionError("필수 증거를 획득하지 않았습니다.")

    if not rule.required_flags.issubset(set(state.flags)):
        raise PermissionError("필수 스토리 조건이 충족되지 않았습니다.")

    for presentation in rule.required_presentations:
        npc_id, evidence_id = presentation.split(":", 1)

        if evidence_id not in collected or evidence_id not in state.presented.get(
            npc_id, []
        ):
            raise PermissionError("필수 증거 제시 기록이 없습니다.")

    from crimescene.scenario.expanded_npc_unlock import (
        apply_staged_npc_unlock,
        staged_npc_unlock_enabled,
    )

    # NPC access and confidential information access are separate.
    unlocked_characters = list(state.unlocked_characters)

    if (
        state.content_version == "case001_1120"
        and next_chapter in {"CH01", "CH02", "CH03", "CH04"}
        and not staged_npc_unlock_enabled()
    ):
        unlocked_characters = list(EXPANDED_PUBLIC_NPC_IDS)

    # 검증된 상태만 생성하고 기존 객체는 변경하지 않습니다.
    updated = GameState.model_validate(
        {
            **state.model_dump(mode="python"),
            "current_chapter": next_chapter,
            "unlocked_characters": unlocked_characters,
            "unlocked_chapters": (
                list(state.unlocked_chapters)
                if revisit
                else [*state.unlocked_chapters, next_chapter]
            ),
            "revision": state.revision + 1,
        }
    )

    return apply_staged_npc_unlock(updated)


def advanceable_chapters(
    state: GameState,
    *,
    rules: Mapping | None,
    dialogue_enabled: bool = False,
    interview_approved: bool = False,
) -> tuple[ChapterCode, ...]:
    """Read-only projection of the same transition gates used by POST.

    No repository writes, content service calls, or story queue staging.
    Includes permitted revisits; clients distinguish them via unlockedChapters.
    """
    from crimescene.scenario.dialogue_driven_policy import final_interview_blocked

    if not isinstance(rules, Mapping):
        return ()
    choices = next_chapter_choices(state)
    if not choices:
        return ()

    available = []
    for target in CHAPTER_ORDER[1:]:
        if target not in choices and not can_revisit_investigation_chapter(state, target):
            continue
        rule = rules.get(target)
        if not isinstance(rule, ChapterUnlockRule) or rule.target_chapter != target:
            continue
        if final_interview_blocked(
            state, target_chapter=target,
            enabled=dialogue_enabled, approved=interview_approved,
        ):
            continue
        try:
            # The canonical pure transition function performs all state checks.
            advance_chapter(state, rule=rule)
        except (PermissionError, ValueError):
            continue
        available.append(target)
    return tuple(available)


def chapter_blockers(
    state: GameState,
    *,
    rules: Mapping | None,
    dialogue_enabled: bool = False,
    interview_approved: bool = False,
) -> dict[str, list[str]]:
    """Return spoiler-safe guidance without changing authorization."""

    from crimescene.scenario.dialogue_driven_policy import (
        final_interview_blocked,
    )

    if not isinstance(rules, Mapping):
        return {}

    available = advanceable_chapters(
        state,
        rules=rules,
        dialogue_enabled=dialogue_enabled,
        interview_approved=interview_approved,
    )

    result = {}

    for target in next_chapter_choices(state):
        if target in available:
            continue

        rule = rules.get(target)

        if not isinstance(rule, ChapterUnlockRule):
            continue

        if rule.target_chapter != target:
            continue

        reasons = [chapter_blocked_detail(state, rule)]

        if final_interview_blocked(
            state,
            target_chapter=target,
            enabled=dialogue_enabled,
            approved=interview_approved,
        ):
            reasons.append(
                "필수 증인 면담과 관련 증거 제시를 완료하세요."
            )

        result[target] = reasons

    return result


def advance_chapter_atomic(
    repository: SQLiteCase001Repository,
    session_id: str,
    *,
    rule: ChapterUnlockRule | None,
    expected_revision: int | None = None,
    stage_events: Callable[[GameState], GameState] | None = None,
    stage_interlude: (
        Callable[[GameState, GameState, str], GameState] | None
    ) = None,
) -> GameState:
    """챕터 전환과 이벤트 큐를 원자적으로 저장합니다."""

    if not isinstance(repository, SQLiteCase001Repository):
        raise TypeError("게임 상태 저장소가 필요합니다.")

    if expected_revision is not None and (
        type(expected_revision) is not int
        or expected_revision < 0
    ):
        raise ValueError("올바르지 않은 revision입니다.")

    current = repository.load_state(session_id)

    if (
        expected_revision is not None
        and current.revision != expected_revision
    ):
        raise ValueError("GameState revision이 일치하지 않습니다.")

    updated = advance_chapter(current, rule=rule)

    # Select only after the original chapter rules have passed.
    if stage_interlude is not None:
        from crimescene.scenario.chapter_interlude import (
            select_chapter_interlude,
        )

        episode = select_chapter_interlude(current, updated)

        if episode is not None:
            updated = stage_interlude(
                current,
                updated,
                episode,
            )

    # 새 챕터에서 허용되는 이벤트만 평가합니다.
    if stage_events is not None:
        updated = stage_events(updated)

    return repository.commit_state(
        expected_state=current,
        updated_state=updated,
    )
