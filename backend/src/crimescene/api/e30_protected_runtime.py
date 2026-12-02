"""Fail-closed access control for protected testimony."""

from collections.abc import Callable

from crimescene.scenario.e30_acquisition import (
    EVIDENCE_ID,
    SAFETY_FLAG,
)
from crimescene.scenario.e30_contact import (
    CONTACT_NPC,
    CONTACT_REQUEST_FLAG,
    REQUIRED_EVIDENCE,
    REQUIRED_INFERENCE,
)
from crimescene.scenario.schemas.game_state import GameState


SubjectApprovalCheck = Callable[[GameState], bool]


def can_read_protected_testimony(
    state: GameState,
    subject_approval_check: SubjectApprovalCheck | None = None,
) -> bool:
    """Allow access only to acquired and independently approved testimony."""

    if not isinstance(state, GameState):
        return False

    if (
        state.case_id != "CASE-001"
        or state.content_version != "case001_1120"
        or "CH04" not in state.unlocked_chapters
        or CONTACT_NPC not in state.unlocked_characters
        or state.e30_player_consent is not True
        or CONTACT_REQUEST_FLAG not in state.flags
        or REQUIRED_INFERENCE not in state.flags
        or SAFETY_FLAG not in state.flags
    ):
        return False

    acquired = {
        evidence_id
        for evidence_id, evidence in state.evidence.items()
        if evidence.stage in {"found", "resolved"}
    }

    if (
        EVIDENCE_ID not in acquired
        or not REQUIRED_EVIDENCE.issubset(acquired)
    ):
        return False

    # Player consent must never substitute for subject approval.
    if not callable(subject_approval_check):
        return False

    try:
        return subject_approval_check(state) is True
    except Exception:
        return False
