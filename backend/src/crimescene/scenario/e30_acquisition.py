"""Server-only protected testimony acquisition."""

from collections.abc import Callable, Mapping

from crimescene.scenario.e30_contact import (
    CONTACT_REQUEST_FLAG,
    meets_contact_requirements,
)
from crimescene.scenario.evidence_collection import (
    EvidenceCollectionResult,
    get_collection_progress,
)
from crimescene.scenario.schemas.evidence import EvidenceRule
from crimescene.scenario.schemas.game_state import (
    EvidenceState,
    GamePhase,
    GameState,
)


EVIDENCE_ID = "E30"
EVIDENCE_SCORE = 3
SAFETY_FLAG = "consent_and_safety_verified"


def acquire_protected_testimony(
    state: GameState,
    *,
    expected_revision: int,
    evidence_rules: Mapping[str, EvidenceRule],
    subject_approval_check: Callable[[GameState], bool] | None = None,
) -> EvidenceCollectionResult:
    """Stage protected evidence only after independent approval."""

    if not isinstance(state, GameState):
        raise TypeError("GameState required")

    if (
        type(expected_revision) is not int
        or state.revision != expected_revision
    ):
        raise ValueError("Game state changed")

    if (
        state.case_id != "CASE-001"
        or state.content_version != "case001_1120"
        or state.phase != GamePhase.INVESTIGATION
        or state.outcome not in (None, "ONGOING")
        or state.current_chapter != "CH04"
        or not state.e30_player_consent
        or CONTACT_REQUEST_FLAG not in state.flags
    ):
        raise PermissionError("Protected testimony unavailable")

    rule = evidence_rules.get(EVIDENCE_ID)

    if (
        not isinstance(rule, EvidenceRule)
        or rule.score != EVIDENCE_SCORE
        or rule.holder != "C08"
    ):
        raise PermissionError("Invalid protected evidence contract")

    progress = get_collection_progress(state, evidence_rules)

    if progress.score != state.score:
        raise ValueError("Evidence score mismatch")

    # The consent UI approval must not be used here.
    approved = False

    if callable(subject_approval_check):
        try:
            approved = subject_approval_check(state) is True
        except Exception:
            approved = False

    if not approved:
        raise PermissionError("Subject approval unavailable")

    if EVIDENCE_ID in state.evidence:
        if SAFETY_FLAG not in state.flags:
            raise PermissionError("Invalid protected evidence state")

        return EvidenceCollectionResult(
            state=state,
            created=False,
            progress=progress,
        )

    if (
        not meets_contact_requirements(state)
        or SAFETY_FLAG in state.flags
    ):
        raise PermissionError("Protected prerequisites unavailable")

    updated = GameState.model_validate({
        **state.model_dump(),
        "evidence": {
            **state.evidence,
            EVIDENCE_ID: EvidenceState(stage="found", acquired_by="consent"),
        },
        "flags": [
            *state.flags,
            SAFETY_FLAG,
        ],
        "score": progress.score + rule.score,
        "revision": state.revision + 1,
    })

    return EvidenceCollectionResult(
        state=updated,
        created=True,
        progress=get_collection_progress(
            updated,
            evidence_rules,
        ),
    )
