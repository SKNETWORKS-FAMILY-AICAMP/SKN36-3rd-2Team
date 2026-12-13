"""Read-only relationship graph audit for AWS Session Manager.

Run this from the deployed backend working directory with the same Python
environment as the service.  It deliberately prints aggregate counts only;
no relation IDs, labels, source documents, protected evidence, or player
session data are emitted.

The script does not create an app, open a write transaction, or mutate Neo4j,
Django, Qdrant, or SQLite.  It is safe to run against a release candidate
before a browser session is opened.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from crimescene.api.public_relationship_projection import (
    public_relationship_status,
    public_relationship_type,
)
from crimescene.scenario.schemas.relationship import RelationshipSourceEdge


PROTECTED_EVIDENCE = frozenset({"E26", "E30"})


@dataclass(frozen=True)
class RelationshipAudit:
    approved_relationship_count: int
    relation_type_counts: dict[str, int]
    status_counts: dict[str, int]
    conditional_without_evidence_policy: int
    conditional_without_publication_policy: int
    protected_reference_count: int
    duplicate_edge_ids: int


def audit_edges(edges: list[RelationshipSourceEdge]) -> RelationshipAudit:
    """Summarize validated relationship records without exposing their values."""

    ids = [edge.edge_id for edge in edges]
    types = Counter()
    statuses = Counter()
    no_evidence = 0
    no_publication = 0
    protected = 0

    for edge in edges:
        status = public_relationship_status(edge.truth_status, edge.relation)
        types[public_relationship_type(edge.relation, status=status)] += 1
        statuses[status] += 1
        if edge.access_scope == "conditional" and not edge.required_evidence:
            no_evidence += 1
        if edge.access_scope == "conditional" and not (
            edge.required_evidence
            or edge.required_presentations
            or edge.required_flags
            or edge.required_ending
        ):
            no_publication += 1
        references = (
            set(edge.required_evidence)
            | {value.rsplit(":", 1)[-1] for value in edge.required_presentations}
            | {edge.source_id, edge.target_id}
        )
        protected += int(bool(PROTECTED_EVIDENCE.intersection(references)))

    return RelationshipAudit(
        approved_relationship_count=len(edges),
        relation_type_counts=dict(sorted(types.items())),
        status_counts=dict(sorted(statuses.items())),
        conditional_without_evidence_policy=no_evidence,
        conditional_without_publication_policy=no_publication,
        protected_reference_count=protected,
        duplicate_edge_ids=len(ids) - len(set(ids)),
    )


def load_edges(path: Path) -> list[RelationshipSourceEdge]:
    """Load a reviewed relationship export for offline validation only."""

    payload: Any = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, list):
        raise ValueError("관계 검토 export는 배열이어야 합니다.")
    return [RelationshipSourceEdge.model_validate(item) for item in payload]


def main() -> None:
    parser = argparse.ArgumentParser(description="CASE-001 relationship graph read-only audit")
    parser.add_argument("--reviewed-export", type=Path, required=True, help="승인된 관계 export JSON 경로")
    args = parser.parse_args()
    result = audit_edges(load_edges(args.reviewed_export))
    print(json.dumps(asdict(result), ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()

