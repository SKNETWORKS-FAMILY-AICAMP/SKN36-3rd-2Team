"""Isolated CASE-001 revision3 vector ingestion."""

import argparse
from pathlib import Path

from ollama import Client
from qdrant_client import QdrantClient

from crimescene.db.qdrant_collection import (
    ensure_qdrant_collection,
)
from crimescene.db.qdrant_sync import sync_qdrant_records
from crimescene.ingest.evidence_body_revision import (
    validate_revision3,
)
from crimescene.ingest.expanded_dataset import (
    load_verified_dataset,
)
from crimescene.ingest.ollama_embedder import OllamaEmbedder
from crimescene.retriever.versioned_retrieval import (
    REVISION3_COLLECTION,
)

EXPECTED_MANIFEST = (
    '8ed28df65ff49366da1635ef1fa61ddba35d1a83b40735dea8b50452c8de083b'
)


def collection_counts(client):
    return {
        item.name: client.count(
            collection_name=item.name,
            exact=True,
        ).count
        for item in client.get_collections().collections
        if item.name != REVISION3_COLLECTION
    }


def ingest_revision3(base, root, *, apply=False):
    if type(apply) is not bool:
        raise TypeError("Invalid apply mode")

    contract = validate_revision3(base, root)

    if contract["manifest_sha256"] != EXPECTED_MANIFEST:
        raise PermissionError(
            "Unexpected revision3 candidate"
        )

    records, docs, cards, policies = load_verified_dataset(
        root,
        expected_collection=REVISION3_COLLECTION,
    )

    if len(docs) != 29:
        raise ValueError("Document count mismatch")

    if len(contract["documents"]) != 18:
        raise ValueError("Revision coverage mismatch")

    print("DATASET INTEGRITY: PASS")
    print("DOCUMENTS:", len(docs))
    print("NPC CARDS:", len(cards))
    print("POLICIES:", len(policies))
    print("EXPECTED POINTS:", len(records))

    client = QdrantClient(
        url="http://127.0.0.1:6333",
        timeout=120,
    )

    try:
        before = collection_counts(client)

        print("EXISTING COLLECTIONS:", sorted(before))
        print("TARGET COLLECTION:", REVISION3_COLLECTION)

        exists = client.collection_exists(
            REVISION3_COLLECTION
        )

        if not exists and not apply:
            print("PLAN: CREATE REVISION3")
            print("PLAN ADD:", len(records))
            print("PLAN UPDATE: 0")
            print("PLAN DELETE: 0")
            print("DATABASE MODIFICATION: NONE")
            print("RESULT: DRY RUN PASS")
            return

        if not exists:
            ensure_qdrant_collection(
                client,
                collection_name=REVISION3_COLLECTION,
            )

        ollama = Client(
            host="http://127.0.0.1:11434",
            timeout=120,
        )

        embedder = OllamaEmbedder(
            model="bge-m3",
            vector_size=1024,
            client=ollama,
        )

        options = {
            "client": client,
            "embedder": embedder,
            "document_ids": {
                doc.doc_id for doc in docs
            },
            "npc_card_ids": {
                card["id"] for card in cards
            },
            "valid_policy_ids": set(policies),
            "collection_name": REVISION3_COLLECTION,
        }

        plan = sync_qdrant_records(
            records,
            dry_run=True,
            **options,
        )

        print("PLAN ADD:", len(plan.added))
        print("PLAN UPDATE:", len(plan.updated))
        print("PLAN DELETE:", len(plan.deleted))
        print("PLAN SPARSE UPDATE:", len(plan.sparse_updated))
        print("PLAN UNCHANGED:", len(plan.unchanged))

        if (
            plan.updated
            or plan.deleted
            or plan.sparse_updated
        ):
            raise PermissionError(
                "Existing revision3 mutation prohibited"
            )

        current_count = client.count(
            collection_name=REVISION3_COLLECTION,
            exact=True,
        ).count

        if current_count != len(plan.unchanged):
            raise PermissionError(
                "Unexpected existing revision3 points"
            )

        if not apply:
            print("DATABASE MODIFICATION: NONE")
            print("RESULT: DRY RUN PASS")
            return

        if plan.added:
            ollama.show("bge-m3")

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
            raise RuntimeError(
                "Final revision3 snapshot mismatch"
            )

        count = client.count(
            collection_name=REVISION3_COLLECTION,
            exact=True,
        ).count

        if count != len(records):
            raise RuntimeError(
                "Revision3 point count mismatch"
            )

        if collection_counts(client) != before:
            raise RuntimeError(
                "Other collection count changed"
            )

        print("DENSE VECTOR SYNC: PASS")
        print("SPARSE VECTOR SYNC: PASS")
        print("FINAL POINTS:", count)
        print("FINAL CHANGES:", final.total_changes)
        print("OTHER COLLECTION COUNTS: UNCHANGED")
        print("PUBLICATION: DISABLED")
        print("RESULT: PASS")

    finally:
        client.close()


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--base",
        type=Path,
        required=True,
    )

    parser.add_argument(
        "--root",
        type=Path,
        required=True,
    )

    parser.add_argument(
        "--apply",
        action="store_true",
    )

    args = parser.parse_args()

    ingest_revision3(
        args.base,
        args.root,
        apply=args.apply,
    )


if __name__ == "__main__":
    main()
