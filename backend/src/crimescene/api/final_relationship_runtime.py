"""Independent, release-bound final relationship publication."""

import hashlib
import json
import os
import re
from pathlib import Path

from crimescene.db.expanded_neo4j_ingest import build_snapshot
from crimescene.api.chapter_interlude_runtime import canonical_sha
from crimescene.api.public_relationship_projection import (
    public_relationship_type,
)
from crimescene.scenario.schemas.game_state import GamePhase


PEOPLE = frozenset(
    [f"C{i:02d}" for i in range(1, 11)] + ["V01"]
)

STATUSES = frozenset({
    "VERIFIED_FACT",
    "CHARACTER_CLAIM",
    "PLANNED_EVENT",
    "CO_MENTION",
    "VERIFIED_CONFLICT",
})


def validate_relationship_rows(rows, snapshot):
    if not isinstance(rows, list) or not 1 <= len(rows) <= 24:
        raise PermissionError("Invalid final relationship rows")

    result = []
    pairs = set()

    for row in rows:
        if not isinstance(row, dict) or set(row) != {
            "source_edge_id", "source_sha256",
            "label", "confirmation_status",
        }:
            raise PermissionError("Invalid relationship contract")

        edge_id = row["source_edge_id"]

        if not isinstance(edge_id, str):
            raise PermissionError("Invalid relationship identifier")

        original = snapshot.get(edge_id)

        if (
            original is None
            or original["kind"] != "npc_relationship"
            or original["source_sha256"] != row["source_sha256"]
        ):
            raise PermissionError("Relationship source mismatch")

        source = original["source_id"]
        target = original["target_id"]

        if source not in PEOPLE or target not in PEOPLE or source == target:
            raise PermissionError("Invalid relationship endpoints")

        pair = tuple(sorted((source, target)))

        if pair in pairs:
            raise PermissionError("Duplicate final relationship")

        pairs.add(pair)

        label = row["label"]
        status = row["confirmation_status"]

        if (
            not isinstance(label, str)
            or not 1 <= len(label.strip()) <= 120
            or re.search(r"E[0-9]{2}", label, re.IGNORECASE)
            or any(word in label for word in (
                "사용자 결정", "바이블", "SC-", "INTERNAL_"
            ))
            or not isinstance(status, str)
            or status not in STATUSES
        ):
            raise PermissionError("Invalid public relationship label")

        year = original["incident_year"]

        result.append({
            "id": f"final_{edge_id}",
            "sourceId": source,
            "targetId": target,
            "relation": label.strip(),
            "relationType": public_relationship_type(
                label,
                status=status,
            ),
            "confirmationStatus": status,
            "temporalContext": str(year),
            "incidentYear": year,
            "evidenceIds": [],
            "statementCharacterIds": [],
            "inferenceRefs": [],
        })

    return tuple(result)


def configure_final_relationships(
    *, app, manifest, release_version, release_root, catalog_path
):
    app.state.final_relationship_edges = ()

    expected = os.getenv(
        "CRIMESCENE_FINAL_RELATIONSHIP_APPROVAL_SHA256", ""
    ).strip()

    if not expected:
        print("FINAL RELATIONSHIPS: DISABLED")
        return 0

    if not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise PermissionError("Invalid final relationship approval digest")

    path = Path(release_root) / "final_relationship_approval.json"

    if path.is_symlink():
        raise PermissionError("Invalid relationship approval path")

    with path.open("rb") as stream:
        raw = stream.read(100001)

    if len(raw) > 100000 or hashlib.sha256(raw).hexdigest() != expected:
        raise PermissionError("Final relationship approval mismatch")

    approval = json.loads(raw)

    if (
        not isinstance(approval, dict)
        or set(approval) != {
            "case_id", "content_version",
            "base_release_version", "base_manifest_sha256",
            "approval_ref", "relationships",
        }
        or approval["case_id"] != "CASE-001"
        or approval["content_version"] != "case001_1120"
        or approval["base_release_version"] != release_version
        or approval["base_manifest_sha256"] != canonical_sha(manifest)
        or not isinstance(approval["approval_ref"], str)
        or not approval["approval_ref"].strip()
        or approval["approval_ref"].upper() == "PENDING"
    ):
        raise PermissionError("Invalid final relationship approval")

    catalog = json.loads(
        Path(catalog_path).read_text(encoding="utf-8-sig")
    )

    _, snapshot = build_snapshot(catalog)

    edges = validate_relationship_rows(
        approval["relationships"],
        snapshot,
    )

    app.state.final_relationship_edges = edges

    print("FINAL RELATIONSHIPS:", len(edges), "VERIFIED")

    return len(edges)


def project_final_relationships(state, edges, visible_ids):
    # The final report never changes the investigation disclosure policy.
    if (
        state.case_id != "CASE-001"
        or state.content_version != "case001_1120"
        or state.phase != GamePhase.FINISHED
        or state.ending_code != "DEEP"
        or state.outcome != "SUCCESS"
        or state.deep_eligible is not True
    ):
        return ()

    return tuple(
        dict(edge)
        for edge in edges
        if {edge["sourceId"], edge["targetId"]}.issubset(visible_ids)
    )
