"""Safe, player-visible metadata for the investigation relationship graph.

The relationship graph is backed by approved relationship records, but the
record itself contains more information than a player is allowed to see.  The
helpers in this module intentionally project only labels and references that
are already public in the current session.  They never inspect hidden edges or
turn an LLM hypothesis into a graph edge.
"""

from collections.abc import Iterable
from typing import Literal

from crimescene.scenario.schemas.relationship import RelationshipSourceEdge

PublicRelationshipStatus = Literal[
    "VERIFIED_FACT",
    "CHARACTER_CLAIM",
    "PLANNED_EVENT",
    "CO_MENTION",
    "VERIFIED_CONFLICT",
]

PublicRelationshipType = Literal[
    "classmate",
    "teacher_student",
    "work",
    "foundation",
    "family",
    "meeting",
    "planned_meeting",
    "accompaniment",
    "evidence",
    "co_mention",
    "conflict",
    "documented_relation",
]


def public_relationship_status(
    truth_status: str,
    relation: str,
    *,
    candidate_kind: str | None = None,
) -> PublicRelationshipStatus:
    """Classify an already approved edge without adding a new fact.

    ``candidate_kind`` is used by the public-record projection because those
    edges do not have a trusted Neo4j ``truth_status``.  Free-form relation
    text is only used to label a relation that the server has already exposed;
    it is never used to create one.
    """

    if candidate_kind == "PLANNED":
        return "PLANNED_EVENT"
    if candidate_kind == "CO_MENTION":
        return "CO_MENTION"

    text = relation.casefold()
    if any(token in text for token in ("불일치", "모순", "충돌", "conflict")):
        return "VERIFIED_CONFLICT"
    if any(token in text for token in ("예정", "계획", "planned")):
        return "PLANNED_EVENT"
    if truth_status in {"witness_statement", "uncorroborated_claim", "hypothesis"}:
        return "CHARACTER_CLAIM"
    return "VERIFIED_FACT"


def public_relationship_type(
    relation: str,
    *,
    status: PublicRelationshipStatus,
) -> PublicRelationshipType:
    """Return a conservative, display-only category for a public relation."""

    text = relation.casefold()
    if status == "PLANNED_EVENT":
        return "planned_meeting"
    if status == "CO_MENTION":
        return "co_mention"
    if status == "VERIFIED_CONFLICT":
        return "conflict"
    if any(token in text for token in ("동창", "졸업", "classmate", "alumni")):
        return "classmate"
    if any(token in text for token in ("교사", "학생", "교직", "teacher", "student")):
        return "teacher_student"
    if any(token in text for token in ("재단", "foundation")):
        return "foundation"
    if any(token in text for token in ("가족", "부모", "형제", "family")):
        return "family"
    if any(token in text for token in ("동행", "accompan", "escort")):
        return "accompaniment"
    if any(token in text for token in ("만남", "만났다", "면담", "meeting")):
        return "meeting"
    if any(token in text for token in ("업무", "회사", "연락", "창업", "work", "contact")):
        return "work"
    if any(token in text for token in ("증거", "자료", "evidence")):
        return "evidence"
    return "documented_relation"


def public_temporal_context(incident_year: int | None) -> str:
    """Keep the historical/current distinction explicit and conservative."""

    if incident_year in {2016, 2026}:
        return str(incident_year)
    return "UNKNOWN"


def public_statement_character_ids(
    edge: RelationshipSourceEdge,
    visible_ids: Iterable[str],
) -> list[str]:
    """Expose only unlocked speakers for a claim-backed relation.

    ``asserted_by`` is a server-side source field, not a transcript.  The UI
    therefore uses the IDs only as optional links back to an interview; it does
    not expose source document IDs or hidden speaker IDs.
    """

    visible = set(visible_ids)
    status = public_relationship_status(edge.truth_status, edge.relation)
    if status != "CHARACTER_CLAIM":
        return []
    return sorted(
        speaker_id
        for speaker_id in edge.asserted_by
        if speaker_id in visible and speaker_id.startswith("C")
    )


def public_inference_refs(
    evidence_ids: Iterable[str],
    state,
) -> list[str]:
    """Link an edge only to an exact, already recorded public inference.

    Inference IDs are internal identifiers and are never returned.  A stable
    revision reference is enough for the existing inference-history screen and
    avoids claiming that a merely overlapping evidence set proved a relation.
    """

    evidence = frozenset(evidence_ids)
    if not evidence or evidence.intersection({"E26", "E30"}):
        return []
    acquired = {
        evidence_id
        for evidence_id, item in getattr(state, "evidence", {}).items()
        if getattr(item, "stage", None) in {"found", "resolved"}
    }
    if not evidence.issubset(acquired):
        return []
    refs = {
        f"수사 기록 v{record.revision}"
        for record in getattr(state, "inference_history", ())
        if frozenset(record.evidence_ids) == evidence
        and not evidence.intersection({"E26", "E30"})
    }
    return sorted(refs)

