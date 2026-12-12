"""Build an isolated evidence-body revision without granting publication."""

import argparse
import copy
import hashlib
import json
import shutil
import tempfile
from pathlib import Path

from crimescene.ingest.case001_dataset import (
    load_case001_hybrid_records,
)
from crimescene.ingest.chunking_config import ChunkingConfig
from crimescene.ingest.expanded_dataset import load_verified_dataset

REVISION2_COLLECTION = "case001_rag_1120_revision2"
REVISION3_COLLECTION = "case001_rag_1120_revision3"

BASE_MANIFEST_SHA256 = (
    "351bca885be0b66b53f517449860a52f2"
    "d622694e62c4364f272232f8305dda9"
)

ALLOWED_IDS = frozenset(
    f"E{i:02d}"
    for i in range(11, 30)
    if i != 26
)

DATA_FILES = (
    "player_documents.jsonl",
    "npc_knowledge_cards.jsonl",
    "access_policies.json",
)


def file_hash(path):
    return hashlib.sha256(
        path.read_bytes()
    ).hexdigest()


def body_hash(value):
    return hashlib.sha256(
        value.encode("utf-8")
    ).hexdigest()


def read_json(path):
    return json.loads(
        path.read_text(encoding="utf-8-sig")
    )


def read_documents(root):
    return [
        json.loads(line)
        for line in (
            root / "player_documents.jsonl"
        ).read_text(
            encoding="utf-8-sig"
        ).splitlines()
        if line.strip()
    ]


def write_json(path, value):
    path.write_text(
        json.dumps(
            value,
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        ) + "\n",
        encoding="utf-8",
    )


def check_parent(parent):
    parent = Path(parent)

    if file_hash(
        parent / "manifest.json"
    ) != BASE_MANIFEST_SHA256:
        raise PermissionError(
            "Active revision2 manifest mismatch"
        )

    load_verified_dataset(
        parent,
        expected_collection=REVISION2_COLLECTION,
    )

    return read_json(parent / "manifest.json")


def revision_metadata(parent_manifest):
    return {
        **parent_manifest["revision"],
        "id": "revision3",
        "parent_manifest_sha256": BASE_MANIFEST_SHA256,
        "review_status": "PENDING",
    }


def validate_revision3(parent, target):
    """Allow only reviewed body, search text and content hash changes."""

    parent = Path(parent)
    target = Path(target)

    base_manifest = check_parent(parent)

    load_verified_dataset(
        target,
        expected_collection=REVISION3_COLLECTION,
    )

    new_manifest = read_json(target / "manifest.json")

    if (
        new_manifest.get("revision")
        != revision_metadata(base_manifest)
        or new_manifest.get("runtime_enabled") is not False
        or new_manifest.get("status") != "STAGING_ONLY"
    ):
        raise PermissionError("Invalid revision3 metadata")

    editable_manifest_keys = {
        "revision",
        "collection",
        "file_hashes",
        "chunks",
    }

    if (
        {
            key: value
            for key, value in base_manifest.items()
            if key not in editable_manifest_keys
        }
        != {
            key: value
            for key, value in new_manifest.items()
            if key not in editable_manifest_keys
        }
    ):
        raise PermissionError(
            "Unapproved dataset manifest change"
        )

    # Preserve all NPC cards and access policies byte-for-byte.
    for filename in DATA_FILES[1:]:
        if file_hash(parent / filename) != file_hash(
            target / filename
        ):
            raise PermissionError(
                f"Protected dataset file changed: {filename}"
            )

    old_docs = read_documents(parent)
    new_docs = read_documents(target)

    if len(old_docs) != len(new_docs):
        raise PermissionError("Document count changed")

    changed = {}
    editable_fields = {
        "body",
        "search_text",
        "content_hash",
    }

    for old, new in zip(old_docs, new_docs):
        if old.get("doc_id") != new.get("doc_id"):
            raise PermissionError(
                "Document identity or order changed"
            )

        ids = old.get("source_evidence_ids", [])

        if "E30" in new.get("source_evidence_ids", []):
            raise PermissionError(
                "Protected E30 document prohibited"
            )

        if len(ids) != 1 or ids[0] not in ALLOWED_IDS:
            if old != new:
                raise PermissionError(
                    "Protected document changed"
                )
            continue

        eid = ids[0]

        if eid in changed:
            raise PermissionError(
                "Duplicate revised evidence"
            )

        if (
            {
                key: value
                for key, value in old.items()
                if key not in editable_fields
            }
            != {
                key: value
                for key, value in new.items()
                if key not in editable_fields
            }
        ):
            raise PermissionError(
                "Evidence access metadata changed"
            )

        body = new["body"]

        if (
            not isinstance(body, str)
            or not body.strip()
            or body == old["body"]
            or len(body) > 1200
            or new["content_hash"] != body_hash(body)
            or new["search_text"]
            != new["title"] + "\n" + body
        ):
            raise PermissionError(
                f"Invalid evidence body: {eid}"
            )

        changed[eid] = {
            "doc_id": old["doc_id"],
            "old_body_sha256": body_hash(old["body"]),
            "new_body_sha256": body_hash(body),
        }

    if set(changed) != ALLOWED_IDS:
        raise PermissionError(
            "Incomplete evidence body revision"
        )

    return {
        "dataset_revision": "revision3",
        "base_manifest_sha256": BASE_MANIFEST_SHA256,
        "manifest_sha256": file_hash(
            target / "manifest.json"
        ),
        "documents": changed,
    }


def build_revision3(parent, review_path, output):
    """Create a pending-review candidate, never an approved release."""

    parent = Path(parent)
    output = Path(output)

    if output.exists():
        raise FileExistsError(
            "Candidate already exists"
        )

    base_manifest = check_parent(parent)

    review = read_json(Path(review_path))

    if (
        review.get("case_id") != "CASE-001"
        or review.get("content_version") != "case001_1120"
        or review.get("status") != "REVIEW_CANDIDATE"
        or review.get("runtime_enabled") is not False
    ):
        raise PermissionError(
            "Invalid evidence review candidate"
        )

    items = review["items"]

    by_id = {
        item["evidence_id"]: item
        for item in items
    }

    if (
        len(items) != 20
        or len(by_id) != 20
        or set(by_id) != ALLOWED_IDS | {"E26", "E30"}
        or any(
            item.get("publishable") is not False
            for item in items
        )
    ):
        raise PermissionError(
            "Evidence review coverage mismatch"
        )

    docs = read_documents(parent)
    changed = set()

    for doc in docs:
        ids = doc["source_evidence_ids"]

        if len(ids) != 1 or ids[0] not in ALLOWED_IDS:
            continue

        eid = ids[0]
        item = by_id[eid]

        if (
            item["title"] != doc["title"]
            or item["original_body"].strip()
            != doc["body"]
        ):
            raise PermissionError(
                f"Review source differs from active document: {eid}"
            )

        if eid in changed:
            raise PermissionError(
                "Duplicate source document"
            )

        body = item["proposed_body"].strip()

        doc["body"] = body
        doc["search_text"] = (
            doc["title"] + "\n" + body
        )
        doc["content_hash"] = body_hash(body)

        changed.add(eid)

    if changed != ALLOWED_IDS:
        raise PermissionError(
            "Expected 18 revised documents"
        )

    output.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with tempfile.TemporaryDirectory(
        prefix="revision3-build-",
        dir=output.parent,
    ) as temporary:

        target = Path(temporary) / "dataset"
        target.mkdir()

        for filename in DATA_FILES[1:]:
            shutil.copyfile(
                parent / filename,
                target / filename,
            )

        with (
            target / "player_documents.jsonl"
        ).open("w", encoding="utf-8", newline="\n") as f:
            for doc in docs:
                f.write(
                    json.dumps(
                        doc,
                        ensure_ascii=False,
                    ) + "\n"
                )

        manifest = copy.deepcopy(base_manifest)

        manifest["collection"] = REVISION3_COLLECTION
        manifest["revision"] = revision_metadata(
            base_manifest
        )

        records = load_case001_hybrid_records(
            target,
            config=ChunkingConfig.model_validate(
                manifest["chunking"]
            ),
        )

        manifest["chunks"] = len(records)

        manifest["file_hashes"] = {
            name: file_hash(target / name)
            for name in DATA_FILES
        }

        write_json(
            target / "manifest.json",
            manifest,
        )

        contract = validate_revision3(
            parent,
            target,
        )

        if output.exists():
            raise FileExistsError(
                "Candidate already exists"
            )

        target.rename(output)

    return contract


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--base",
        type=Path,
        required=True,
    )

    parser.add_argument(
        "--review",
        type=Path,
        required=True,
    )

    parser.add_argument(
        "--output",
        type=Path,
        required=True,
    )

    args = parser.parse_args()

    contract = build_revision3(
        args.base,
        args.review,
        args.output,
    )

    print("=== REVISION3 CANDIDATE ===")
    print("BASE MANIFEST: VERIFIED")
    print("UPDATED DOCUMENTS:", len(contract["documents"]))
    print("NPC CARDS: UNCHANGED")
    print("ACCESS POLICIES: UNCHANGED")
    print("E26-A: UNCHANGED")
    print("E30: EXCLUDED")
    print("DATASET CHECKSUM: VERIFIED")
    print("RUNTIME ACTIVATION: DISABLED")
    print("QDRANT MODIFICATION: NONE")
    print("REVIEW CONTRACT:")
    print(json.dumps(contract, indent=2))
    print("RESULT: PASS")


if __name__ == "__main__":
    main()
