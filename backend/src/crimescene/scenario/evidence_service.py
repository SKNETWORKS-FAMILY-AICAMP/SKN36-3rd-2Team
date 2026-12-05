"""Issue #28 - 증거 수집 및 NPC 해금 원자적 처리."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from crimescene.scenario.acquisition_policy import AcquisitionPolicy
from crimescene.scenario.evidence_collection import (
    CollectionProgress,
    collect_evidence,
)
from crimescene.scenario.npc_unlock import (
    NPCUnlockRule,
    find_unlockable_npcs,
)
from crimescene.scenario.policy_evaluator import PolicyEvaluator
from crimescene.scenario.schemas.evidence import EvidenceRule
from crimescene.scenario.schemas.game_state import GameState
from crimescene.trigger.atomic_dialogue import SQLiteCase001Repository


@dataclass(frozen=True, slots=True)
class EvidenceServiceResult:
    """증거 획득 및 인물 해금 결과."""

    state: GameState
    created: bool
    unlocked_npcs: tuple[str, ...]
    progress: CollectionProgress


def collect_evidence_atomic(
    *,
    session_id: str,
    evidence_id: str,
    active_character_id: str,
    repository: SQLiteCase001Repository,
    evidence_rules: Mapping[str, EvidenceRule],
    acquisition_policy_ids: Mapping[str, str],
    evaluator: PolicyEvaluator,
    unlock_rules: Mapping[str, NPCUnlockRule],
    django_prerequisites: tuple[str, ...] = (),
    stage_events: Callable[[GameState], GameState] | None = None,
    approved_routes: Mapping[str, AcquisitionPolicy] | None = None,
) -> EvidenceServiceResult:
    """증거 획득과 NPC 해금을 검증 후 한 번에 저장합니다."""

    if not isinstance(repository, SQLiteCase001Repository):
        raise TypeError("올바른 SQLite 저장소가 필요합니다.")

    if not isinstance(evidence_id, str):
        raise TypeError("증거 ID는 문자열이어야 합니다.")

    # 서버 DB에 저장된 최신 상태를 기준으로 처리합니다.
    state = repository.load_state(session_id)

    selection = repository.load_selection(session_id)

    if (
        selection is None
        or selection[0] != active_character_id
        or selection[1] != state.revision
    ):
        raise PermissionError("현재 선택된 NPC가 아닙니다.")

    rule = evidence_rules.get(evidence_id)

    # 증거 보유자가 아닌 NPC를 통한 획득을 차단합니다.
    if isinstance(rule, EvidenceRule) and rule.holder != active_character_id:
        raise PermissionError("해당 NPC가 보유한 증거가 아닙니다.")

    # Django에서 승인한 선행 조건도 최신 SQLite 상태로 검증합니다.
    # 기존 증거 수집 정책을 대체하지 않고 추가 제약으로 적용합니다.
    if evidence_id not in state.evidence:
        for prerequisite_id in django_prerequisites:
            previous = state.evidence.get(prerequisite_id)

            if previous is None or previous.stage not in {"found", "resolved"}:
                raise PermissionError(
                    "Django 선행 증거 수집 조건을 충족하지 않았습니다."
                )

    # 1. 증거 수집 조건 및 점수 검증
    collection = collect_evidence(
        state=state,
        evidence_id=evidence_id,
        evidence_rules=evidence_rules,
        acquisition_policy_ids=acquisition_policy_ids,
        evaluator=evaluator,
        active_character_id=active_character_id,
        approved_routes=approved_routes,
    )

    # 중복 수집은 상태와 revision을 변경하지 않습니다.
    if not collection.created:
        return EvidenceServiceResult(
            state=state,
            created=False,
            unlocked_npcs=(),
            progress=collection.progress,
        )

    # 2. 증거 획득 후 NPC 해금 조건 평가
    from crimescene.scenario.expanded_npc_unlock import (
        apply_staged_npc_unlock,
        staged_npc_unlock_enabled,
    )

    staged_access = (
        state.content_version == "case001_1120"
        and staged_npc_unlock_enabled()
    )

    # Never mix legacy unlock rules with the expanded policy.
    new_unlocks = (
        ()
        if staged_access
        else find_unlockable_npcs(
            collection.state,
            unlock_rules,
        )
    )

    # 3. 증거·점수·해금 정보를 하나의 상태로 구성
    updated = GameState.model_validate(
        {
            **collection.state.model_dump(),
            "unlocked_characters": [
                *collection.state.unlocked_characters,
                *new_unlocks,
            ],
        }
    )

    if staged_access:
        updated = apply_staged_npc_unlock(updated)

    new_unlocks = tuple(
        npc_id
        for npc_id in updated.unlocked_characters
        if npc_id not in state.unlocked_characters
    )

    # 4. 이벤트 큐를 저장 예정 GameState에 반영합니다.
    if stage_events is not None:
        updated = stage_events(updated)

    # 5. 증거, 점수, NPC 해금, 이벤트 큐를 동시에 저장합니다.
    committed = repository.commit_state(
        expected_state=state,
        updated_state=updated,
    )
    return EvidenceServiceResult(
        state=committed,
        created=True,
        unlocked_npcs=new_unlocks,
        progress=collection.progress,
    )
