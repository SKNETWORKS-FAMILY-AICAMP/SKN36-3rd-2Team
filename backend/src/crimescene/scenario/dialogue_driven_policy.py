"""Opt-in, release-bound dialogue-driven investigation."""

import os
from collections.abc import Mapping

from crimescene.scenario.schemas.game_state import (
    GamePhase,
    GameState,
)

MODE_FLAG = "ACT_DIALOGUE_DRIVEN_V1"

PROTECTED_EVIDENCE = frozenset({
    "E17", "E26", "E27", "E29", "E30",
})

DENIAL_DETAIL = (
    "먼저 이 인물에게 해당 자료와 관련된 "
    "질문을 하여 진술을 확인하세요."
)


def dialogue_mode_enabled() -> bool:
    return (
        os.getenv(
            "CRIMESCENE_ENABLE_DIALOGUE_DRIVEN",
            "false",
        ).strip().lower()
        in {"true", "1", "yes"}
    )


def build_dialogue_only_actions(
    *,
    contracts: Mapping,
    actions: Mapping,
    approved_actions: frozenset,
) -> frozenset[str]:
    """Use only an exact, already-approved NPC acquisition route."""

    selected = set()

    for action_id, action in actions.items():

        if action_id not in approved_actions:
            continue

        if not action.required_character:
            continue

        if action.evidence_id in PROTECTED_EVIDENCE:
            continue

        # Do not remove independent alternative routes.
        if len(action.route_ids) != 1:
            continue

        route_id = next(iter(action.route_ids))
        contract = contracts.get(route_id)

        if not isinstance(contract, Mapping):
            continue

        if (
            contract.get("character_id")
            != action.required_character
            or contract.get("chapter")
            != action.chapter
            or contract.get("evidence_id")
            != action.evidence_id
            or contract.get("action_flag")
            != action.action_flag
            or contract.get("requires_grounded_reply")
            is not True
            or not isinstance(contract.get("card_id"), str)
            or not contract["card_id"].strip()
        ):
            continue

        selected.add(action_id)

    return frozenset(selected)


def pin_dialogue_mode(
    state: GameState,
    *,
    enabled: bool,
    actions: frozenset,
    interview_gate: bool = False,
) -> GameState:
    """Pin new sessions only; never migrate existing saves."""

    if (
        enabled is not True
        or (not actions and interview_gate is not True)
        or state.content_version != "case001_1120"
        or state.phase != GamePhase.PROLOGUE
        or state.revision != 0
        or MODE_FLAG in state.flags
    ):
        return state

    return GameState.model_validate({
        **state.model_dump(),
        "flags": [*state.flags, MODE_FLAG],
    })


def requires_npc_dialogue(
    state: GameState,
    *,
    action_id: str,
    evidence_id: str,
    actions: frozenset,
    enabled: bool,
) -> bool:
    """Prevent direct collection before approved dialogue acquisition."""

    if (
        enabled is not True
        or state.content_version != "case001_1120"
        or state.phase != GamePhase.INVESTIGATION
        or state.outcome not in (None, "ONGOING")
        or MODE_FLAG not in state.flags
        or action_id not in actions
    ):
        return False

    if evidence_id in PROTECTED_EVIDENCE:
        return False

    existing = state.evidence.get(evidence_id)

    # Already acquired evidence remains idempotently accessible.
    return (
        existing is None
        or existing.stage not in {"found", "resolved"}
    )


# CASE001_FINAL_INTERVIEW_V11

FINAL_INTERVIEW_RELEASE_CHECKSUM = (
    "sha256:9a78e6720b754c673e70d147362c079b644"
    "c4d2053a6a498b6aa62b3a80c66b2"
)

INTERVIEW_RELEASE_CHECKSUMS = frozenset({
    FINAL_INTERVIEW_RELEASE_CHECKSUM,
    "sha256:bd551c61d3b9f6099d31d26f65567b840d26e9c5ffc71089bca6485136545c27",
})

FINAL_INTERVIEW_NPC = "C06"
FINAL_INTERVIEW_EVIDENCE = "E28"
FINAL_INTERVIEW_CARD = "K-C06-02"

FINAL_INTERVIEW_DETAIL = (
    "확보한 알리바이 자료를 주청에게 직접 제시하고 "
    "사건 당일 행적에 관한 진술을 확인하세요."
)


def approved_final_interview(manifest: Mapping) -> bool:
    """Enable only on the reviewed immutable content release."""

    from crimescene.api.staging_release_approval import (
        manifest_checksum,
    )

    if manifest_checksum(manifest) not in INTERVIEW_RELEASE_CHECKSUMS:
        return False

    if (
        manifest.get("case_id") != "CASE-001"
        or manifest.get("content_version") != "case001_1120"
        or manifest.get("scope") != "LOCAL_INTEGRATION_TEST"
    ):
        return False

    cards = manifest.get("approved_npc_cards", {})
    evidence = manifest.get("approved_evidence", {})

    card = cards.get(FINAL_INTERVIEW_CARD, {})

    return (
        FINAL_INTERVIEW_EVIDENCE in evidence
        and card.get("card_id") == FINAL_INTERVIEW_CARD
        and card.get("character_id") == FINAL_INTERVIEW_NPC
        and card.get("release_mode") == "AFTER_PRESENTATION"
        and card.get("source_condition")
        == f"P:{FINAL_INTERVIEW_EVIDENCE}"
        and card.get("presentation_evidence_id")
        == FINAL_INTERVIEW_EVIDENCE
    )


def final_interview_blocked(
    state: GameState,
    *,
    target_chapter: str,
    enabled: bool,
    approved: bool,
) -> bool:
    """Require a verified interview before the first CH04 entry."""

    if (
        enabled is not True
        or approved is not True
        or MODE_FLAG not in state.flags
        or state.case_id != "CASE-001"
        or state.content_version != "case001_1120"
        or state.phase != GamePhase.INVESTIGATION
        or state.outcome not in (None, "ONGOING")
        or target_chapter != "CH04"
        or "CH04" in state.unlocked_chapters
        or state.current_chapter not in {"CH02", "CH03"}
    ):
        return False

    evidence = state.evidence.get(FINAL_INTERVIEW_EVIDENCE)

    # Missing physical evidence is handled by the original chapter rule.
    if evidence is None or evidence.stage not in {"found", "resolved"}:
        return False

    return not (
        FINAL_INTERVIEW_NPC in state.unlocked_characters
        and FINAL_INTERVIEW_EVIDENCE
        in state.presented.get(FINAL_INTERVIEW_NPC, [])
        and FINAL_INTERVIEW_CARD in state.disclosed_cards
    )


# CASE001_ALIBI_CONFLICT_V12

INITIAL_ALIBI_FLAG = "ACT_C02_INITIAL_ALIBI_VERIFIED"
ALIBI_CONFLICT_FLAG = "ACT_C02_C06_ALIBI_CONFLICT"

INITIAL_ALIBI_SOURCE = "PUBLIC-K-C02-05-ALIBI"


def record_verified_alibi(
    state: GameState,
    *,
    character_id: str,
    reply,
    responses=(),
    evidence_turn: bool = False,
) -> GameState:
    """Record verified statements without exposing private canon."""

    if (
        state.case_id != "CASE-001"
        or state.content_version != "case001_1120"
        or state.phase != GamePhase.INVESTIGATION
        or state.outcome not in (None, "ONGOING")
        or MODE_FLAG not in state.flags
        or character_id not in state.unlocked_characters
        or character_id not in {"C02", "C06"}
        or reply.grounded is not True
    ):
        return state

    from crimescene.chat.npc_approved_responses import (
        authorized_responses,
    )

    flags = set(state.flags)

    # The initial claim is not a public knowledge card.
    # Only an authorized public speech projection can verify it.
    if (
        character_id == "C02"
        and state.current_chapter == "CH01"
        and not evidence_turn
        and INITIAL_ALIBI_SOURCE in reply.source_ids
        and INITIAL_ALIBI_FLAG not in flags
    ):
        permitted = authorized_responses(
            responses,
            state,
            character_id,
        )

        if any(
            item.source_id == INITIAL_ALIBI_SOURCE
            and item.card_id == "K-C02-05"
            and item.intent == "ALIBI"
            for item in permitted
        ):
            flags.add(INITIAL_ALIBI_FLAG)

    evidence = state.evidence.get("E28")

    # A conflict is not a deduction of guilt.
    # Both independently verified statements must exist.
    if (
        INITIAL_ALIBI_FLAG in flags
        and evidence is not None
        and evidence.stage in {"found", "resolved"}
        and "E28" in state.presented.get("C06", [])
        and "K-C06-02" in state.disclosed_cards
        and "C06" in state.unlocked_characters
    ):
        flags.add(ALIBI_CONFLICT_FLAG)

    if flags == set(state.flags):
        return state

    return GameState.model_validate({
        **state.model_dump(),
        "flags": sorted(flags),
        "revision": state.revision + 1,
    })


# CASE001_DETECTIVE_GUIDANCE_V13

def detective_dialogue_progress(
    state: GameState,
    *,
    enabled: bool,
    approved: bool,
    transcripts_excluded: bool,
    counseling_approved: bool = False,
) -> str | None:
    """Expose only minimal investigation progress to the internal partner."""

    if (
        enabled is not True
        or approved is not True
        or MODE_FLAG not in state.flags
        or state.case_id != "CASE-001"
        or state.content_version != "case001_1120"
        or state.phase != GamePhase.INVESTIGATION
        or state.outcome not in (None, "ONGOING")
    ):
        return None

    if (
        state.current_chapter == "CH01"
        and INITIAL_ALIBI_FLAG not in state.flags
        and "C02" in state.unlocked_characters
        and not transcripts_excluded
    ):
        return "INITIAL_ALIBI_PENDING"

    if counseling_interview_blocked(
        state,
        action_id="inspect-e16-a",
        enabled=enabled,
        approved=counseling_approved,
    ):
        return "COUNSELING_INTERVIEW_PENDING"

    evidence = state.evidence.get("E28")

    if (
        evidence is None
        or evidence.stage not in {"found", "resolved"}
        or "C06" not in state.unlocked_characters
    ):
        return None

    verified = (
        "E28" in state.presented.get("C06", [])
        and "K-C06-02" in state.disclosed_cards
    )

    # A pending task does not disclose any testimony.
    if not verified:
        return "WITNESS_INTERVIEW_PENDING"

    # Preserve the protected-transcript boundary.
    if transcripts_excluded:
        return None

    if ALIBI_CONFLICT_FLAG in state.flags:
        return "ALIBI_CONFLICT_VERIFIED"

    return "WITNESS_INTERVIEW_VERIFIED"


# CASE001_COUNSELING_INTERVIEW_V14

COUNSELING_NPC = "C05"
COUNSELING_EVIDENCE = "E15"
COUNSELING_CARD = "K-C05-05"

COUNSELING_INTERVIEW_DETAIL = (
    "확보한 상담 연락 기록을 정유라에게 제시하고 "
    "당시 상담 경위에 관한 진술을 먼저 확인하세요."
)


def approved_counseling_interview(manifest: Mapping) -> bool:
    """Validate the existing approved post-presentation card."""

    from crimescene.api.staging_release_approval import (
        manifest_checksum,
    )

    if manifest_checksum(manifest) not in INTERVIEW_RELEASE_CHECKSUMS:
        return False

    cards = manifest.get("approved_npc_cards", {})
    evidence = manifest.get("approved_evidence", {})
    actions = manifest.get("approved_investigation_actions", {})

    card = cards.get(COUNSELING_CARD, {})
    action = actions.get("inspect-e16-a", {})

    return (
        manifest.get("case_id") == "CASE-001"
        and manifest.get("content_version") == "case001_1120"
        and manifest.get("scope") == "LOCAL_INTEGRATION_TEST"
        and COUNSELING_EVIDENCE in evidence
        and "E16" in evidence
        and card.get("card_id") == COUNSELING_CARD
        and card.get("character_id") == COUNSELING_NPC
        and card.get("release_mode") == "AFTER_PRESENTATION"
        and card.get("source_condition") == "P:E15"
        and card.get("presentation_evidence_id") == "E15"
        and action.get("chapter") == "CH02"
        and action.get("character_id") == "C09"
        and action.get("evidence_id") == "E16"
        and action.get("route_ids") == ["E16-A"]
    )


def counseling_interview_verified(state: GameState) -> bool:
    evidence = state.evidence.get(COUNSELING_EVIDENCE)

    return (
        evidence is not None
        and evidence.stage in {"found", "resolved"}
        and COUNSELING_NPC in state.unlocked_characters
        and COUNSELING_EVIDENCE
        in state.presented.get(COUNSELING_NPC, [])
        and COUNSELING_CARD in state.disclosed_cards
    )


def counseling_interview_blocked(
    state: GameState,
    *,
    action_id: str,
    enabled: bool,
    approved: bool,
) -> bool:
    """Require the counseling interview before new E16 acquisition."""

    if (
        enabled is not True
        or approved is not True
        or MODE_FLAG not in state.flags
        or state.case_id != "CASE-001"
        or state.content_version != "case001_1120"
        or state.phase != GamePhase.INVESTIGATION
        or state.outcome not in (None, "ONGOING")
        or state.current_chapter != "CH02"
        or action_id != "inspect-e16-a"
    ):
        return False

    acquired = {
        eid
        for eid, item in state.evidence.items()
        if item.stage in {"found", "resolved"}
    }

    if "E16" in acquired:
        return False

    # Preserve the original physical evidence requirements.
    if not {"E11", "E15"}.issubset(acquired):
        return False

    return not counseling_interview_verified(state)
