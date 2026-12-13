"""Read-only aggregate audit of the deployed Neo4j relationship graph.

Run this with the same Python environment and environment variables as the
running FastAPI service:

    python scripts/audit_relationship_graph_runtime_readonly.py

The command performs only read transactions and prints aggregate counts.  It
does not expose node IDs, relationship labels, source documents, protected
evidence, credentials, or player sessions, and it never writes to Neo4j.
"""

from __future__ import annotations

import argparse
import json
from typing import Any

from neo4j import GraphDatabase

from crimescene.settings import settings


def _aggregate(tx, case_id: str) -> dict[str, int]:
    nodes = tx.run(
        """
        MATCH (node)
        RETURN count(node) AS total,
               sum(CASE WHEN node.case_id = $case_id THEN 1 ELSE 0 END) AS case_total
        """,
        case_id=case_id,
    ).single()
    relationships = tx.run(
        """
        MATCH ()-[relation]->()
        RETURN count(relation) AS total,
               sum(CASE WHEN relation.case_id = $case_id THEN 1 ELSE 0 END) AS case_total
        """,
        case_id=case_id,
    ).single()

    if nodes is None or relationships is None:
        raise RuntimeError("Neo4j aggregate query returned no result")

    return {
        "totalNodes": int(nodes["total"] or 0),
        "caseNodes": int(nodes["case_total"] or 0),
        "totalRelationships": int(relationships["total"] or 0),
        "caseRelationships": int(relationships["case_total"] or 0),
    }


def audit_runtime_graph(case_id: str = "CASE-001") -> dict[str, Any]:
    """Verify connectivity and read aggregate counts from the live graph."""

    driver = GraphDatabase.driver(
        settings.neo4j_uri,
        auth=(settings.neo4j_user, settings.neo4j_password.get_secret_value()),
        connection_timeout=10,
    )
    try:
        driver.verify_connectivity()
        with driver.session() as session:
            counts = session.execute_read(_aggregate, case_id)
    finally:
        driver.close()

    return {
        "source": "runtime_neo4j_read_only",
        "caseId": case_id,
        "connectivity": "verified",
        "readOnly": True,
        **counts,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="CASE-001 live Neo4j aggregate audit (read-only)",
    )
    parser.add_argument("--case-id", default="CASE-001")
    args = parser.parse_args()
    print(json.dumps(audit_runtime_graph(args.case_id), ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
