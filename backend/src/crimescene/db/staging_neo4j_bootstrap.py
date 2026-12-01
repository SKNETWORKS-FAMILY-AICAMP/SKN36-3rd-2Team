"""Bootstrap an isolated AWS staging Neo4j graph."""

import argparse
import hashlib
import json
from pathlib import Path

from neo4j import GraphDatabase

from crimescene.db.expanded_neo4j_ingest import (
    apply_snapshot,
    build_snapshot,
    read_snapshot,
)
from crimescene.settings import settings

EXPECTED_NODES = 42
EXPECTED_EDGES = 111
EXPECTED_URI = "bolt://127.0.0.1:7687"


def load_source(catalog_path: Path, expected_sha256: str):
    raw = catalog_path.read_bytes()

    if hashlib.sha256(raw).hexdigest() != expected_sha256:
        raise ValueError("Catalog checksum mismatch")

    catalog = json.loads(raw.decode("utf-8-sig"))

    if (
        catalog.get("case_id") != "CASE-001"
        or catalog.get("content_version") != "case001_1120"
        or catalog.get("runtime_enabled") is not False
    ):
        raise PermissionError("Invalid staging catalog")

    nodes, edges = build_snapshot(catalog)

    if (
        len(nodes) != EXPECTED_NODES
        or len(edges) != EXPECTED_EDGES
    ):
        raise ValueError("Unexpected graph snapshot size")

    print("CATALOG SHA256: PASS")
    print("CATALOG IDENTITY: PASS")
    print("EXPECTED NODES:", len(nodes))
    print("EXPECTED RELATIONSHIPS:", len(edges))

    return nodes, edges


def graph_counts(tx):
    nodes = tx.run(
        "MATCH (n) RETURN count(n) AS count"
    ).single(strict=True)["count"]

    edges = tx.run(
        "MATCH ()-[r]->() RETURN count(r) AS count"
    ).single(strict=True)["count"]

    return nodes, edges


def inspect_graph(tx, nodes, edges):
    current = read_snapshot(tx)
    counts = graph_counts(tx)

    if counts == (0, 0) and not any(current):
        return "EMPTY"

    if (
        current == (nodes, edges)
        and counts == (len(nodes), len(edges))
    ):
        return "VERIFIED"

    raise PermissionError(
        "Existing or unrelated graph data detected"
    )


def write_graph(tx, nodes, edges):
    state = inspect_graph(tx, nodes, edges)

    if state == "VERIFIED":
        return "UNCHANGED"

    # Reuse the existing transactional snapshot writer.
    apply_snapshot(tx, nodes, edges)

    if inspect_graph(tx, nodes, edges) != "VERIFIED":
        raise RuntimeError("Graph verification failed")

    return "CREATED"


def bootstrap(catalog_path, expected_sha256, *, apply=False):
    if settings.app_env.strip().lower() != "staging":
        raise PermissionError("Staging environment required")

    if settings.neo4j_uri != EXPECTED_URI:
        raise PermissionError("Dedicated loopback Neo4j required")

    password = settings.neo4j_password.get_secret_value()

    if not password:
        raise PermissionError("Neo4j credential unavailable")

    nodes, edges = load_source(
        catalog_path,
        expected_sha256,
    )

    with GraphDatabase.driver(
        EXPECTED_URI,
        auth=(settings.neo4j_user, password),
        connection_timeout=10,
    ) as driver:
        driver.verify_connectivity()

        with driver.session(database="neo4j") as session:
            state = session.execute_read(
                inspect_graph,
                nodes,
                edges,
            )

            print("INITIAL GRAPH STATE:", state)

            if not apply:
                print(
                    "PLAN:",
                    "CREATE SNAPSHOT"
                    if state == "EMPTY"
                    else "NO CHANGES",
                )

                print("DRY RUN ONLY - NO DATABASE CHANGES")
                return

            result = session.execute_write(
                write_graph,
                nodes,
                edges,
            )

            final_state = session.execute_read(
                inspect_graph,
                nodes,
                edges,
            )

            if final_state != "VERIFIED":
                raise RuntimeError("Final graph verification failed")

            print("RESULT:", result)
            print("FINAL NODES:", len(nodes))
            print("FINAL RELATIONSHIPS:", len(edges))
            print("PUBLICATION APPROVAL: UNCHANGED")
            print("SUCCESS: Staging Neo4j bootstrap completed")


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--catalog",
        type=Path,
        required=True,
    )

    parser.add_argument(
        "--catalog-sha256",
        required=True,
    )

    mode = parser.add_mutually_exclusive_group()

    mode.add_argument("--validate-only", action="store_true")
    mode.add_argument("--apply", action="store_true")

    args = parser.parse_args()

    try:
        if args.validate_only:
            load_source(
                args.catalog,
                args.catalog_sha256,
            )

            print("DATABASE MUTATION: NONE")
            print("SUCCESS: Source validation completed")
            return

        bootstrap(
            args.catalog,
            args.catalog_sha256,
            apply=args.apply,
        )

    except Exception as exc:
        print(f"FAIL: {type(exc).__name__}")
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
