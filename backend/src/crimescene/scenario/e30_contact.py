"""Server-owned prerequisite for protected testimony."""

from crimescene.scenario.schemas.game_state import (
    GamePhase,
    GameState,
)

CONTACT_REQUEST_FLAG = "ACT_E30_CONTACT_REQUEST_VERIFIED"

CONTACT_NPC = "C08"

CONTACT_PAIR = frozenset({"E14", "E18"})

REQUIRED_EVIDENCE = frozenset({"E14", "E16", "E18"})

REQUIRED_INFERENCE = "INF_2016_FORCED_DEPARTURE"


def meets_contact_requirements(state: GameState) -> bool:
    if (
        state.case_id != "CASE-001"
        or state.content_version != "case001_1120"
        or state.phase != GamePhase.INVESTIGATION
        or state.outcome not in (None, "ONGOING")
        or state.current_chapter != "CH04"
        or "CH04" not in state.unlocked_chapters
        or CONTACT_NPC not in state.unlocked_characters
    ):
        return False

    acquired = {
        eid
        for eid, evidence in state.evidence.items()
        if evidence.stage in {"found", "resolved"}
    }

    return (
        REQUIRED_EVIDENCE.issubset(acquired)
        and REQUIRED_INFERENCE in state.flags
        and "E30" not in acquired
    )


def record_contact_request(
    state: GameState,
    *,
    active_character_id: str,
    presented_evidence_ids: tuple[str, ...],
) -> GameState:
    """Record an accepted same-turn pair, not subject consent."""

    if (
        active_character_id != CONTACT_NPC
        or len(presented_evidence_ids) != 2
        or frozenset(presented_evidence_ids) != CONTACT_PAIR
        or not meets_contact_requirements(state)
        or CONTACT_REQUEST_FLAG in state.flags
    ):
        return state

    if not CONTACT_PAIR.issubset(
        state.presented.get(CONTACT_NPC, [])
    ):
        return state

    return GameState.model_validate({
        **state.model_dump(mode="python"),
        "flags": [
            *state.flags,
            CONTACT_REQUEST_FLAG,
        ],
        "revision": state.revision + 1,
    })



def is_contact_pair(character_id, evidence_ids):
    return (
        character_id == CONTACT_NPC
        and isinstance(evidence_ids, tuple)
        and len(evidence_ids) == 2
        and frozenset(evidence_ids) == CONTACT_PAIR
    )


def approve_contact_route(
    state,
    *,
    character_id,
    evidence_ids,
    approval_check,
):
    import logging

    logger = logging.getLogger(__name__)

    if not is_contact_pair(character_id, evidence_ids):
        return False

    if not meets_contact_requirements(state):
        acquired = {
            eid
            for eid, evidence in state.evidence.items()
            if evidence.stage in {"found", "resolved"}
        }

        logger.warning(
            "E30_CONTACT_DENIED "
            "phase=%s chapter=%s chapter_unlocked=%s "
            "npc_unlocked=%s missing_evidence=%s "
            "inference_verified=%s already_acquired=%s",
            state.phase,
            state.current_chapter,
            "CH04" in state.unlocked_chapters,
            CONTACT_NPC in state.unlocked_characters,
            sorted(REQUIRED_EVIDENCE - acquired),
            REQUIRED_INFERENCE in state.flags,
            "E30" in acquired,
        )
        return False

    if not callable(approval_check):
        logger.warning(
            "E30_CONTACT_DENIED reason=APPROVAL_NOT_CONFIGURED"
        )
        return False

    try:
        approved = approval_check(state) is True

        logger.warning(
            "E30_CONTACT_APPROVAL approved=%s",
            approved,
        )
        return approved

    except Exception as exc:
        logger.warning(
            "E30_CONTACT_DENIED reason=APPROVAL_ERROR type=%s",
            type(exc).__name__,
        )
        return False


def contact_pair_recipients(
    state,
    *,
    character_id,
    evidence_ids,
    recipients,
    approved=False,
):
    """Grant presentation only, never knowledge disclosure."""

    result = dict(recipients)

    if (
        approved is not True
        or not is_contact_pair(character_id, evidence_ids)
        or not meets_contact_requirements(state)
    ):
        return result

    for eid in CONTACT_PAIR:
        result[eid] = (
            frozenset(result.get(eid, ()))
            | frozenset({CONTACT_NPC})
        )

    return result
