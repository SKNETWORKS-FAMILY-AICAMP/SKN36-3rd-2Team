"""Read-only NPC discussion of player-authorized evidence."""

import logging
import re
from collections.abc import Sequence

from crimescene.chat.npc_evidence_dialogue import (
    EvidenceDialogueContext,
)
from crimescene.retriever.authorized_multisource_context import (
    AuthorizedMultisourceItem,
)
from crimescene.scenario.document_access import (
    select_authorized_player_documents,
)
from crimescene.scenario.evidence_disclosure import (
    redact_uncollected_evidence_references,
)
from crimescene.scenario.policy_evaluator import PolicyEvaluator
from crimescene.scenario.schemas.document import PlayerDocument
from crimescene.scenario.schemas.game_state import GamePhase, GameState


# More restrictive than ordinary evidence display.
PROTECTED_IDS = frozenset({"E26", "E27", "E29", "E30"})
PROTECTED_REFERENCE = re.compile(
    r"(?<![A-Za-z0-9])E(?:26|27|29|30)(?![A-Za-z0-9])",
    re.IGNORECASE,
)

MAX_DOCUMENTS = 4
MAX_CONTEXT_BYTES = 12000


def build_shared_evidence_items(
    *,
    state: GameState,
    character_id: str,
    comparison: EvidenceDialogueContext,
    documents: Sequence[PlayerDocument],
    evaluator: PolicyEvaluator,
) -> tuple[AuthorizedMultisourceItem, ...]:
    """Use selected public documents, never hidden NPC knowledge."""

    if not isinstance(comparison, EvidenceDialogueContext):
        raise TypeError("EvidenceDialogueContext required")

    # Presentation and comparison share the same public
    # document policy. Ordinary presentations must already
    # exist in the server-owned GameState.
    comparison.validate(state, character_id)

    if (
        state.phase != GamePhase.INVESTIGATION
        or state.current_chapter == "CH00"
    ):
        if comparison.comparison_only:
            raise PermissionError("Investigation required")
        return ()

    selected = frozenset(comparison.evidence_ids)

    if selected & PROTECTED_IDS:
        if comparison.comparison_only:
            raise PermissionError("Protected comparison unavailable")
        # Preserve the original protected evidence dialogue path.
        return ()

    collected = frozenset(
        eid
        for eid, item in state.evidence.items()
        if item.stage in {"found", "resolved"}
    )

    if not selected.issubset(collected):
        raise PermissionError("Evidence not collected")

    eligible = []

    for document in documents:
        if not isinstance(document, PlayerDocument):
            raise TypeError("Trusted document required")

        references = set(document.source_evidence_ids)
        dependencies = (
            references | set(document.required_evidence)
        )

        if (
            document.case_id != state.case_id
            or document.content_version != state.content_version
            or document.state_version != state.content_version
            or document.family != "evidence"
            or document.access_scope != "collected_evidence"
            or document.protected_fact_ids
            or document.required_ending is not None
            or not references
            or not references.issubset(selected)
            or not dependencies.issubset(collected)
            or dependencies & PROTECTED_IDS
            or PROTECTED_REFERENCE.search(
                document.title + " " + document.body
            )
        ):
            continue

        eligible.append(document)

    approved = {
        item.doc_id: item
        for item in select_authorized_player_documents(
            eligible,
            state,
            evaluator,
        )
    }

    items = []
    seen = set()
    used_bytes = 0

    for document in sorted(eligible, key=lambda d: d.doc_id):
        if document.doc_id in seen:
            raise ValueError("Duplicate comparison document")

        seen.add(document.doc_id)

        visible = approved.get(document.doc_id)

        if visible is None:
            continue

        title = redact_uncollected_evidence_references(
            visible.title,
            collected,
        )
        body = redact_uncollected_evidence_references(
            visible.content,
            collected,
        )

        content = (
            "플레이어가 제시한 공개 자료\n"
            + title
            + "\n"
            + body
        )

        size = len(content.encode("utf-8"))

        if used_bytes + size > MAX_CONTEXT_BYTES:
            continue

        items.append(
            AuthorizedMultisourceItem(
                kind="chunk",
                item_id=document.point_id,
                source_id=document.doc_id,
                score=1.0,
                methods=("catalog",),
                content=content,
                truth_status="documented_in_game",
            )
        )

        used_bytes += size

        if len(items) >= MAX_DOCUMENTS:
            break

    logging.getLogger(__name__).warning(
        "NPC_SHARED_EVIDENCE npc=%s mode=%s selected=%d "
        "eligible=%d authorized=%d included=%d",
        character_id,
        "comparison" if comparison.comparison_only else "presentation",
        len(selected),
        len(eligible),
        len(approved),
        len(items),
    )

    return tuple(items)
