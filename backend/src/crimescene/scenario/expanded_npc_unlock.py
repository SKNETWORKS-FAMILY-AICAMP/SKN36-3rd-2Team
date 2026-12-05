"""Staged NPC access policy for CASE-001 expanded content."""

import os

from crimescene.scenario.schemas.game_state import GamePhase, GameState


ALL_NPCS = tuple(f"C{i:02d}" for i in range(1, 11))

# Each group of evidence is an OR condition.
EVIDENCE_UNLOCK_GROUPS = (
    (frozenset({"E01", "E11"}), ("C02", "C04", "C05", "C07")),
    (frozenset({"E04"}), ("C03", "C09")),
    (frozenset({"E02"}), ("C06",)),
    (frozenset({"E19"}), ("C08", "C10")),
)

BRANCH_CHAPTERS = frozenset({"CH02", "CH03", "CH04"})


def staged_npc_unlock_enabled() -> bool:
    value = os.getenv(
        "CRIMESCENE_ENABLE_STAGED_NPC_UNLOCK", "false"
    ).strip().lower()

    if value in {"1", "true", "yes"}:
        return True

    if value in {"0", "false", "no"}:
        return False

    raise ValueError("Invalid staged NPC unlock configuration")


def apply_staged_npc_unlock(state: GameState) -> GameState:
    """Expand NPC access without changing evidence, flags or revision."""

    if not isinstance(state, GameState):
        raise TypeError("GameState required")

    if (
        state.case_id != "CASE-001"
        or state.content_version != "case001_1120"
        or state.phase != GamePhase.INVESTIGATION
        or state.outcome not in (None, "ONGOING")
        or state.current_chapter == "CH00"
        or state.current_chapter not in state.unlocked_chapters
        or not staged_npc_unlock_enabled()
    ):
        return state

    eligible = {"C01"}

    collected = {
        evidence_id
        for evidence_id, evidence in state.evidence.items()
        if evidence.stage in {"found", "resolved"}
    }

    for required, characters in EVIDENCE_UNLOCK_GROUPS:
        if required.intersection(collected):
            eligible.update(characters)

    # Preserve access to every mandatory branch investigation.
    if BRANCH_CHAPTERS.intersection(state.unlocked_chapters):
        eligible.update(ALL_NPCS)

    existing = set(state.unlocked_characters)

    additions = [
        npc for npc in ALL_NPCS
        if npc in eligible and npc not in existing
    ]

    if not additions:
        return state

    return GameState.model_validate({
        **state.model_dump(mode="python"),
        "unlocked_characters": [
            *state.unlocked_characters,
            *additions,
        ],
    })
