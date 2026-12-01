"""Bootstrap a dedicated AWS staging Qdrant collection."""

import argparse
import hashlib
import json
from pathlib import Path

from ollama import Client
from qdrant_client import QdrantClient

from crimescene.api.expanded_rag_binding import resolve_rag_binding
from crimescene.db.expanded_qdrant_ingest import validate_revision2
from crimescene.db.qdrant_collection import ensure_qdrant_collection
from crimescene.db.qdrant_sync import sync_qdrant_records
from crimescene.ingest.expanded_dataset import load_verified_dataset
from crimescene.ingest.ollama_embedder import OllamaEmbedder
from crimescene.settings import settings

COLLECTION = "case001_rag_1120_revision2"
RELEASE_VERSION = "v0.15.0"
EXPECTED_RECORDS = 138


def load_source(content_root: Path, fixture_sha256: str):
    fixture = (
        content_root
        / "case001_aws_staging_export/content.fixture.json"
    )

    raw = fixture.read_bytes()

    if hashlib.sha256(raw).hexdigest() != fixture_sha256:
        raise ValueError("Content fixture checksum mismatch")

    rows = json.loads(raw.decode("utf-8"))

    releases = [
        row["fields"]
        for row in rows
        if row["model"] == "content.contentrelease"
        and row["fields"]["version"] == RELEASE_VERSION
    ]

    if len(releases) != 1:
        raise ValueError("Expected exactly one source release")

    release = releases[0]
    manifest = release["manifest"]

    digest = hashlib.sha256(
        json.dumps(
            manifest,
            sort_keys=True,
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()

    if (
        release["checksum"] != f"sha256:{digest}"
        or manifest.get("case_id") != "CASE-001"
        or manifest.get("content_version") != "case001_1120"
        or manifest.get("scope") != "LOCAL_INTEGRATION_TEST"
    ):
        raise PermissionError("Invalid source release")

    # Preserve the original release and dataset binding.
    # Importing data does not grant staging publication approval.
    dataset_root, collection = resolve_rag_binding(
        manifest,
        content_root / "case001_1120_rag",
    )

    if collection != COLLECTION:
        raise PermissionError("Unexpected collection binding")

    records, docs, cards, policies = load_verified_dataset(
        dataset_root,
        expected_collection=COLLECTION,
    )

    validate_revision2(
        dataset_root,
        docs,
        cards,
        policies,
    )

    if len(records) != EXPECTED_RECORDS:
        raise ValueError("Unexpected RAG record count")

    print("SOURCE RELEASE CHECKSUM: PASS")
    print("RAG BINDING: PASS")
    print("EXPECTED RECORDS:", len(records))

    return records, docs, cards, policies


def bootstrap(content_root, fixture_sha256, *, apply=False):
    if settings.app_env.strip().lower() != "staging":
        raise PermissionError("Staging environment required")

    records, docs, cards, policies = load_source(
        content_root,
        fixture_sha256,
    )

    client = QdrantClient(
        url="http://127.0.0.1:6333",
        timeout=120,
    )

    try:
        existing = {
            item.name
            for item in client.get_collections().collections
        }

        # Never operate against a legacy or shared Qdrant instance.
        if existing - {COLLECTION}:
            raise PermissionError("Unexpected existing collections")

        exists = COLLECTION in existing

        print("EXISTING COLLECTIONS:", len(existing))
        print("TARGET COLLECTION:", COLLECTION)

        if not exists and not apply:
            print("PLAN: CREATE COLLECTION")
            print("PLAN: ADD", len(records))
            print("PLAN: DELETE 0")
            print("DRY RUN ONLY - NO DATABASE CHANGES")
            return

        ensure_qdrant_collection(
            client,
            collection_name=COLLECTION,
        )

        ollama = Client(
            host="http://127.0.0.1:11434",
            timeout=120,
        )

        ollama.show("bge-m3")

        embedder = OllamaEmbedder(
            model="bge-m3",
            vector_size=1024,
            client=ollama,
        )

        options = {
            "client": client,
            "embedder": embedder,
            "document_ids": {doc.doc_id for doc in docs},
            "npc_card_ids": {card["id"] for card in cards},
            "valid_policy_ids": set(policies),
            "collection_name": COLLECTION,
        }

        plan = sync_qdrant_records(
            records,
            dry_run=True,
            **options,
        )

        print("ADD:", len(plan.added))
        print("UPDATE:", len(plan.updated))
        print("SPARSE UPDATE:", len(plan.sparse_updated))
        print("DELETE:", len(plan.deleted))
        print("UNCHANGED:", len(plan.unchanged))

        if plan.updated or plan.deleted or plan.sparse_updated:
            raise PermissionError("Existing data mutation prohibited")

        current_count = client.count(
            collection_name=COLLECTION,
            exact=True,
        ).count

        if current_count != len(plan.unchanged):
            raise ValueError("Unexpected existing points")

        if not apply:
            print("DRY RUN ONLY - NO DATABASE CHANGES")
            return

        sync_qdrant_records(
            records,
            dry_run=False,
            allow_delete=False,
            **options,
        )

        final = sync_qdrant_records(
            records,
            dry_run=True,
            **options,
        )

        if final.total_changes != 0:
            raise RuntimeError("Final snapshot mismatch")

        count = client.count(
            collection_name=COLLECTION,
            exact=True,
        ).count

        if count != EXPECTED_RECORDS:
            raise RuntimeError("Final point count mismatch")

        print("FINAL POINTS:", count)
        print("FINAL CHANGES:", final.total_changes)
        print("PUBLICATION APPROVAL: UNCHANGED")
        print("SUCCESS: Staging Qdrant bootstrap completed")

    finally:
        client.close()


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--content-root",
        type=Path,
        required=True,
    )

    parser.add_argument(
        "--fixture-sha256",
        required=True,
    )

    mode = parser.add_mutually_exclusive_group()

    mode.add_argument("--validate-only", action="store_true")
    mode.add_argument("--apply", action="store_true")

    args = parser.parse_args()

    try:
        if args.validate_only:
            load_source(
                args.content_root,
                args.fixture_sha256,
            )

            print("NETWORK ACCESS: NOT REQUIRED")
            print("DATABASE MUTATION: NONE")
            print("SUCCESS: Source validation completed")
            return

        bootstrap(
            args.content_root,
            args.fixture_sha256,
            apply=args.apply,
        )

    except Exception as exc:
        print(f"FAIL: {type(exc).__name__}")
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
