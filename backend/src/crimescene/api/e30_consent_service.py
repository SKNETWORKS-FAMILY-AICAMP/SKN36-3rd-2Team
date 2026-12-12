"""Issue #192 - explicit player consent for protected E30 content."""

import hashlib
import json
from collections.abc import Callable

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field

from crimescene.scenario.schemas.game_state import (
    GamePhase,
    GameState,
)


from crimescene.scenario.e30_contact import (
    CONTACT_REQUEST_FLAG,
    REQUIRED_EVIDENCE,
    meets_contact_requirements,
)

ApprovalCheck = Callable[[GameState], bool]


class E30ConsentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    expectedRevision: int = Field(ge=0)
    consent: bool


def meets_e30_consent_prerequisites(state: GameState) -> bool:
    """Check server-owned progression state only."""

    return (
        meets_contact_requirements(state)
        and CONTACT_REQUEST_FLAG in state.flags
    )


def has_e30_approval(
    state: GameState,
    approval_check: ApprovalCheck | None,
) -> bool:
    """Fail closed unless a trusted server approval provider is wired."""

    if not meets_e30_consent_prerequisites(state):
        return False

    if not callable(approval_check):
        return False

    try:
        return approval_check(state) is True

    except Exception:
        # Approval failure must never grant access.
        return False


def build_e30_consent_review_key(
    release_version: str,
    release_checksum: str,
    review_version: str,
) -> str:
    payload = json.dumps(
        [
            release_version,
            release_checksum,
            review_version,
        ],
        ensure_ascii=False,
        separators=(",", ":"),
    )

    return hashlib.sha256(
        payload.encode("utf-8")
    ).hexdigest()


def resolve_inherited_e30_review_key(
    release_version: str,
    release_checksum: str,
    review_version: str,
    *,
    equivalence_verified: bool,
) -> str:
    """Preserve consent only for one verified immutable transition."""

    if (
        release_version != "v0.23.0"
        or release_checksum != "sha256:bd551c61d3b9f6099d31d26f65567b840d26e9c5ffc71089bca6485136545c27"
        or review_version != "v0.23.1"
        or equivalence_verified is not True
    ):
        raise PermissionError(
            "Unverified consent contract inheritance"
        )

    return build_e30_consent_review_key(
        "v0.22.0",
        "sha256:9a78e6720b754c673e70d147362c079b644c4d2053a6a498b6aa62b3a80c66b2",
        "v0.22.1",
    )


def is_e30_consent_current(
    state: GameState,
    review_key: str | None = None,
) -> bool:
    return (
        state.e30_player_consent is True
        and state.e30_consent_review_key == review_key
    )


def bind_e30_subject_approval(
    approval_check: ApprovalCheck | None,
    review_key: str | None,
) -> ApprovalCheck | None:
    if not callable(approval_check):
        return None

    def check(state: GameState) -> bool:
        if not is_e30_consent_current(state, review_key):
            return False

        return approval_check(state) is True

    return check


def e30_consent_available(
    state: GameState,
    approval_check: ApprovalCheck | None = None,
    *,
    review_key: str | None = None,
) -> bool:
    if is_e30_consent_current(state, review_key):
        return False

    return has_e30_approval(state, approval_check)


def grant_e30_player_consent(
    state: GameState,
    *,
    expected_revision: int,
    consent: bool,
    approval_check: ApprovalCheck | None = None,
    review_key: str | None = None,
) -> GameState:
    """Record player consent without granting evidence or story flags."""

    headers = {"Cache-Control": "private, no-store"}

    if consent is not True:
        raise HTTPException(
            422,
            "Explicit consent required",
            headers=headers,
        )

    if state.revision != expected_revision:
        raise HTTPException(
            409,
            "Game state changed",
            headers=headers,
        )

    if not has_e30_approval(state, approval_check):
        raise HTTPException(
            409,
            "Consent unavailable",
            headers=headers,
        )

    # Repeated requests with the current revision are idempotent.
    if is_e30_consent_current(state, review_key):
        return state

    return GameState.model_validate({
        **state.model_dump(mode="python"),
        "e30_player_consent": True,
        "e30_consent_review_key": review_key,
        "revision": state.revision + 1,
    })
