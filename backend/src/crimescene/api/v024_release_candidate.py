"""Build a reviewed v0.24.0 release candidate without activating it.

The command consumes an already-approved base manifest (from the local file or
the local Django content API), a catalog and a reviewer-supplied delta.  It
never changes a release/approval record.  Dry-run is the default; ``--write``
is required to emit the candidate manifest.
"""

from __future__ import annotations

import argparse
import copy
import csv
import hashlib
import json
import os
from pathlib import Path

from crimescene.api.expanded_acquisition_runtime import (
    LEGACY_PUBLICATION_IDS,
    build_legacy_acquisition_candidate,
)
from crimescene.scenario.schemas.access_policy import AccessPolicy

CONTENT_VERSION = "case001_1120"
PROTECTED_IDS = frozenset({"E26", "E27", "E29", "E30"})
EXCLUDED_NPC_CARD_IDS = frozenset({"K-C10-10"})
HEX64 = set("0123456789abcdef")
RAG_COLLECTIONS = {
    "revision1": "case001_rag_1120_revision1",
    "revision2": "case001_rag_1120_revision2",
    "revision3": "case001_rag_1120_revision3",
}
REVIEW_KEYS = frozenset({
    "catalog_sha256",
    "approved_legacy_publication_ids",
    "approved_evidence",
    "approved_acquisition_routes",
    "approved_investigation_actions",
    "approved_npc_cards",
    "approved_npc_responses",
    "approved_npc_fixed_responses",
    "approved_presentation_stage_rules",
    "approved_response_intent_bindings",
    "approved_e26_sections",
    "rag_binding",
    "approved_evidence_body_revision",
})


def canonical_bytes(value):
    return json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def manifest_checksum(manifest) -> str:
    return "sha256:" + sha256_bytes(canonical_bytes(manifest))


def candidate_checksum(manifest) -> str:
    value = copy.deepcopy(manifest)
    value.pop("candidate_manifest_sha256", None)
    return manifest_checksum(value)


def _require_sha(value, field):
    if (
        not isinstance(value, str)
        or len(value) != 64
        or set(value.lower()) - HEX64
        or value != value.lower()
    ):
        raise ValueError(f"Invalid {field}")


def _load_json(path: Path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Invalid input file: {path}")
    with path.open("r", encoding="utf-8-sig") as handle:
        return json.load(handle)


def _load_base_manifest_from_django(release_version, token_env):
    token = os.environ.get(token_env, "").strip()
    if len(token) < 32:
        raise PermissionError(
            f"Django service token is required in {token_env}"
        )
    from crimescene.api.expanded_release_runtime import load_release_manifest

    return load_release_manifest(token, release_version)


def _reviewed_delta(review):
    if not isinstance(review, dict) or review.get("reviewed") is not True:
        raise PermissionError("Reviewer confirmation is required")
    if set(review) - {"reviewed", "base_manifest_sha256", "changes"}:
        raise ValueError("Unknown review field")
    delta = review.get("changes")
    if not isinstance(delta, dict):
        raise ValueError("Review changes are required")
    unknown = set(delta) - REVIEW_KEYS
    if unknown:
        raise ValueError("Unknown review change key")
    return delta


def _resolve_source_hash(change, source_root: Path | None):
    digest = change.get("source_sha256")
    source_file = change.get("source_file")
    if source_file is not None:
        if source_root is None:
            raise ValueError("source_root is required for source_file")
        root_input = Path(source_root)
        if root_input.is_symlink() or not root_input.is_dir():
            raise ValueError("Invalid source_root")
        root = root_input.resolve(strict=True)
        relative = Path(source_file)
        if relative.is_absolute() or any(
            part in {"", ".", ".."} for part in relative.parts
        ):
            raise ValueError("Invalid source_file")
        raw_path = root_input / relative
        current = raw_path.parent
        while current != root_input:
            if current.is_symlink():
                raise ValueError("Symlink source parent")
            current = current.parent
        if raw_path.is_symlink() or not raw_path.is_file():
            raise ValueError("Invalid source_file")
        path = raw_path.resolve(strict=True)
        if root not in path.parents:
            raise ValueError("Source path escapes root")
        digest = sha256_bytes(path.read_bytes())
    _require_sha(digest, "source_sha256")
    return digest


def _prepare_npc_response_changes(changes, source_root):
    results = []
    for item in changes:
        if not isinstance(item, dict):
            raise ValueError("Invalid NPC response change")
        prepared = copy.deepcopy(item)
        prepared["source_sha256"] = _resolve_source_hash(
            prepared, source_root
        )
        text = prepared.get("text")
        if not isinstance(text, str) or not text.strip():
            raise ValueError("NPC response text is required")
        prepared["text_sha256"] = sha256_bytes(text.encode("utf-8"))
        policy = prepared.get("policy")
        if not isinstance(policy, dict):
            raise ValueError("NPC response policy is required")
        prepared["policy_sha256"] = sha256_bytes(canonical_bytes(policy))
        results.append(prepared)
    return results


def _prepare_card_changes(changes, source_root):
    results = []
    for item in changes:
        if not isinstance(item, dict):
            raise ValueError("Invalid NPC card change")
        prepared = copy.deepcopy(item)
        prepared["source_sha256"] = _resolve_source_hash(
            prepared, source_root
        )
        body = prepared.get("body")
        if not isinstance(body, str) or not body.strip():
            raise ValueError("NPC card body is required")
        prepared["body_sha256"] = sha256_bytes(body.encode("utf-8"))
        policy = prepared.get("policy")
        if not isinstance(policy, dict):
            raise ValueError("NPC card policy is required")
        prepared["policy_sha256"] = sha256_bytes(canonical_bytes(policy))
        results.append(prepared)
    return results


def _prepare_card_mapping(changes, source_root):
    if not isinstance(changes, dict):
        raise ValueError("Invalid approved_npc_cards")
    prepared = {}
    for card_id, value in changes.items():
        if not isinstance(value, dict):
            raise ValueError("Invalid NPC card contract")
        item = copy.deepcopy(value)
        item.setdefault("card_id", card_id)
        if item["card_id"] != card_id:
            raise ValueError("NPC card key mismatch")
        item["source_sha256"] = _resolve_source_hash(item, source_root)
        body = item.get("body")
        if isinstance(body, str) and body.strip():
            item["body_sha256"] = sha256_bytes(body.encode("utf-8"))
        else:
            _require_sha(item.get("body_sha256"), "body_sha256")
        policy = item.get("policy")
        if isinstance(policy, dict):
            item["policy_sha256"] = sha256_bytes(canonical_bytes(policy))
        else:
            _require_sha(item.get("policy_sha256"), "policy_sha256")
        prepared[card_id] = item
    return prepared


def _validate_e07(candidate, catalog):
    approved = candidate.get("approved_evidence", {})
    if "E07" not in approved:
        return
    contract = approved["E07"]
    if (
        not isinstance(contract, dict)
        or contract.get("score") != 2
        or contract.get("required_evidence") != ["E03", "E04"]
        or not isinstance(contract.get("legacy_document_id"), str)
        or not isinstance(contract.get("legacy_content_hash"), str)
    ):
        raise PermissionError("E07 evidence contract mismatch")
    if "E07" not in candidate.get("approved_legacy_publication_ids", []):
        raise PermissionError("E07 requires explicit legacy approval")
    item = catalog.get("evidence", {}).get("E07")
    if not isinstance(item, dict) or item.get("origin") != "case001_v7_1":
        raise ValueError("E07 catalog origin mismatch")
    rule = item.get("legacy_rule")
    if (
        not isinstance(rule, dict)
        or rule.get("score") != 2
        or rule.get("holder") != "C08"
        or rule.get("prerequisites") != ["E03", "E04"]
        or rule.get("presentation") != ["C08:E04"]
    ):
        raise PermissionError("E07 legacy rule mismatch")
    policy = candidate.get("approved_acquisition_routes", {}).get("E07")
    if not isinstance(policy, dict):
        raise ValueError("E07 acquisition route is required")
    built = build_legacy_acquisition_candidate(
        "E07", item, publication_ids={*LEGACY_PUBLICATION_IDS, "E07"}
    )
    if policy != built:
        raise PermissionError("E07 acquisition route mismatch")


def _merge_existing_safe(current, additions, key):
    if not isinstance(additions, dict):
        raise ValueError(f"Invalid {key}")
    result = copy.deepcopy(current or {})
    for item_id, value in additions.items():
        if item_id in result:
            if result[item_id] != value:
                raise PermissionError(
                    f"Existing {key} contract changed: {item_id}"
                )
            raise ValueError(f"Duplicate {key} contract: {item_id}")
        result[item_id] = copy.deepcopy(value)
    return result


def _merge_response_safe(current, additions):
    if not isinstance(additions, list):
        raise ValueError("Invalid approved_npc_responses")
    existing = list(current or [])
    seen = set()
    for item in existing:
        if not isinstance(item, dict):
            raise ValueError("Invalid approved NPC response")
        identity = (item.get("card_id"), item.get("intent"))
        if identity in seen:
            raise ValueError("Duplicate approved NPC response")
        seen.add(identity)
    for item in additions:
        if not isinstance(item, dict):
            raise ValueError("Invalid approved NPC response")
        identity = (item.get("card_id"), item.get("intent"))
        if identity in seen:
            raise ValueError("Duplicate approved NPC response")
        seen.add(identity)
        existing.append(copy.deepcopy(item))
    return existing


def _policy_is_at_least_as_restrictive(response_policy, card_policy):
    """Ensure a response cannot weaken its card's publication gate."""
    response = AccessPolicy.model_validate(response_policy)
    card = AccessPolicy.model_validate(card_policy)
    for field in (
        "required_evidence",
        "required_presentations",
        "required_flags",
        "required_topics",
        "required_disclosed_cards",
    ):
        if not set(getattr(response, field)) >= set(getattr(card, field)):
            return False
    if response.required_character != card.required_character:
        return False
    if card.required_ending is not None and (
        response.required_ending != card.required_ending
    ):
        return False
    if card.required_npc_stage is not None and (
        response.required_npc_stage is None
        or response.required_npc_stage < card.required_npc_stage
    ):
        return False
    return True


def _preflight_dataset(dataset_root, candidate, base_manifest):
    """Validate the immutable dataset selected by the candidate binding."""
    from crimescene.ingest.expanded_dataset import load_verified_dataset

    binding = candidate.get("rag_binding")
    if not isinstance(binding, dict) or set(binding) != {
        "dataset_revision", "collection", "manifest_sha256"
    }:
        raise PermissionError("Candidate RAG binding is required")
    revision = binding["dataset_revision"]
    if (
        revision not in RAG_COLLECTIONS
        or binding.get("collection") != RAG_COLLECTIONS[revision]
    ):
        raise PermissionError("Unapproved RAG revision")
    _require_sha(binding["manifest_sha256"], "rag manifest checksum")
    root_input = Path(dataset_root)
    if root_input.is_symlink() or (
        root_input.exists() and not root_input.is_dir()
    ):
        raise ValueError("Invalid dataset root")
    parent_input = root_input.parent
    if parent_input.is_symlink() or not parent_input.is_dir():
        raise ValueError("Invalid dataset root parent")
    parent = parent_input.resolve(strict=True)
    target = parent / (
        f"case001_1120_rag_{revision}"
    )
    manifest_path = target / "manifest.json"
    if target.is_symlink() or not manifest_path.is_file() or manifest_path.is_symlink():
        raise ValueError("RAG dataset manifest unavailable")
    actual_manifest_sha = sha256_bytes(manifest_path.read_bytes())
    if actual_manifest_sha != binding["manifest_sha256"]:
        raise ValueError("RAG manifest checksum mismatch")
    dataset_manifest = json.loads(
        manifest_path.read_text(encoding="utf-8-sig")
    )
    if (
        dataset_manifest.get("collection") != binding["collection"]
        or dataset_manifest.get("status") != "STAGING_ONLY"
        or dataset_manifest.get("runtime_enabled") is not False
        or not isinstance(dataset_manifest.get("file_hashes"), dict)
    ):
        raise PermissionError("Invalid immutable RAG dataset")
    records, documents, cards, policies = load_verified_dataset(
        target,
        expected_collection=binding["collection"],
    )

    base_evidence = set(base_manifest.get("approved_evidence", {}))
    new_evidence = set(candidate.get("approved_evidence", {})) - base_evidence
    for evidence_id in new_evidence:
        matches = [
            document for document in documents
            if evidence_id in document.source_evidence_ids
        ]
        if not matches:
            raise PermissionError(
                f"Approved evidence missing from RAG dataset: {evidence_id}"
            )
        if evidence_id == "E07":
            document = matches[0]
            if (
                document.doc_id != "CASE001-DOC-E07-SEALED"
                or document.family != "evidence"
                or document.access_scope != "collected_evidence"
                or document.policy_id != "POL-1120-LEGACY-CASE001-DOC-E07-SEALED"
                or document.protected_fact_ids
                or document.required_ending is not None
            ):
                raise PermissionError("Unsafe E07 RAG document")
            if document.policy_id not in policies:
                raise PermissionError("E07 RAG policy missing")

    base_cards = set(base_manifest.get("approved_npc_cards", {}))
    new_cards = set(candidate.get("approved_npc_cards", {})) - base_cards
    dataset_cards = {card.get("id"): card for card in cards}
    dataset_card_ids = set(dataset_cards)
    if not new_cards.issubset(dataset_card_ids):
        raise PermissionError("Approved NPC card missing from RAG dataset")
    for card_id in new_cards:
        contract = candidate["approved_npc_cards"][card_id]
        card = dataset_cards[card_id]
        policy = policies.get(card.get("policy_id"))
        if (
            contract.get("card_id") != card_id
            or contract.get("character_id") != card.get("character_id")
            or contract.get("content_version") != "case001_1120"
            or contract.get("scope") != "LOCAL_INTEGRATION_TEST"
            or contract.get("policy_id") != card.get("policy_id")
            or contract.get("body_sha256")
            != sha256_bytes(card.get("body", "").encode("utf-8"))
            or policy is None
            or contract.get("policy_sha256")
            != sha256_bytes(
                canonical_bytes(policy.model_dump(mode="json"))
            )
        ):
            raise PermissionError("NPC card contract does not match dataset")

    base_response_ids = {
        (item.get("card_id"), item.get("intent"))
        for item in base_manifest.get("approved_npc_responses", [])
    }
    for item in candidate.get("approved_npc_responses", []):
        identity = (item.get("card_id"), item.get("intent"))
        if identity not in base_response_ids and item.get("card_id") not in dataset_card_ids:
            raise PermissionError("Approved NPC response card missing from RAG dataset")
        if identity not in base_response_ids:
            card = dataset_cards[item["card_id"]]
            card_policy = policies.get(card.get("policy_id"))
            if card_policy is None or not _policy_is_at_least_as_restrictive(
                item.get("policy"), card_policy
            ):
                raise PermissionError("NPC response weakens card policy")
    return target, records, documents, cards, policies


def _validate_excluded_npc_cards(candidate, base_manifest):
    base_cards = set(base_manifest.get("approved_npc_cards", {}))
    new_cards = set(candidate.get("approved_npc_cards", {})) - base_cards
    if EXCLUDED_NPC_CARD_IDS.intersection(new_cards):
        raise PermissionError("Excluded NPC card cannot be approved")
    base_response_ids = {
        (item.get("card_id"), item.get("intent"))
        for item in base_manifest.get("approved_npc_responses", [])
    }
    for item in candidate.get("approved_npc_responses", []):
        identity = (item.get("card_id"), item.get("intent"))
        if (
            identity not in base_response_ids
            and item.get("card_id") in EXCLUDED_NPC_CARD_IDS
        ):
            raise PermissionError("Excluded NPC response cannot be approved")


def _load_unique_npc_source(source_root):
    root = Path(source_root)
    if root.is_symlink() or not root.is_dir():
        raise ValueError("Invalid source_root")
    paths = list(root.rglob("08_NPC_KNOWLEDGE_CARDS.csv"))
    if len(paths) != 1 or paths[0].is_symlink():
        raise ValueError("NPC source file mismatch")
    source_file = paths[0]
    root_resolved = root.resolve(strict=True)
    current = source_file.parent
    while current != root:
        if current.is_symlink():
            raise ValueError("Symlink NPC source parent")
        current = current.parent
    if root_resolved not in source_file.resolve(strict=True).parents:
        raise ValueError("NPC source path escapes root")
    with source_file.open(encoding="utf-8-sig", newline="") as handle:
        rows = {}
        for row in csv.DictReader(handle):
            card_id = row.get("card_id")
            if not card_id or card_id in rows:
                raise ValueError("Duplicate NPC source card")
            rows[card_id] = row
    return (
        source_file,
        sha256_bytes(source_file.read_bytes()),
        rows,
    )


def _review_card_contract(
    *, card_id, card, policy, source_row, source_file, source_root, source_sha256
):
    if not isinstance(card, dict) or not isinstance(policy, AccessPolicy):
        raise ValueError(f"Missing dataset contract: {card_id}")
    if (
        source_row.get("npc_id") != card.get("character_id")
        or source_row.get("내용", "").strip() != card.get("body")
    ):
        raise PermissionError(f"NPC source/dataset mismatch: {card_id}")
    relative_source = source_file.relative_to(Path(source_root)).as_posix()
    contract = {
        "card_id": card_id,
        "character_id": card.get("character_id"),
        "content_version": CONTENT_VERSION,
        "scope": "LOCAL_INTEGRATION_TEST",
        "policy_id": card.get("policy_id"),
        "source_file": relative_source,
        "source_sha256": source_sha256,
        "body_sha256": sha256_bytes(card.get("body", "").encode("utf-8")),
        "policy_sha256": sha256_bytes(
            canonical_bytes(policy.model_dump(mode="json"))
        ),
        "source_condition": source_row.get("공개조건"),
    }
    if card_id == "K-C10-02":
        if (
            contract["source_condition"] != "P:E20"
            or policy.required_evidence != ["E20"]
            or policy.required_presentations != ["C10:E20"]
            or policy.required_npc_stage not in (None, 1, 2)
        ):
            raise PermissionError("K-C10-02 source/policy contract mismatch")
        contract.update({
            "release_mode": "AFTER_PRESENTATION",
            "presentation_evidence_id": "E20",
        })
    elif card_id == "K-C10-08":
        if (
            contract["source_condition"] != "P:E17+E27 (3단계)"
            or policy.required_evidence != ["E17", "E27"]
            or policy.required_presentations != ["C10:E17", "C10:E27"]
            or policy.required_npc_stage != 3
        ):
            raise PermissionError("K-C10-08 source/policy contract mismatch")
        contract.update({
            "release_mode": "AFTER_PRESENTATION_MULTI_STAGE",
            "presentation_evidence_ids": ["E17", "E27"],
            "required_npc_stage": 3,
            "requires_multiple_presentation": True,
        })
    else:
        raise ValueError(f"Unsupported review card: {card_id}")
    return contract


def build_review_template(
    *, base_manifest, catalog, catalog_bytes, source_root, dataset_root
):
    """Build an unapproved, hash-bound review draft from local runtime data."""
    if (
        not isinstance(base_manifest, dict)
        or base_manifest.get("case_id") != "CASE-001"
        or base_manifest.get("content_version") != CONTENT_VERSION
        or base_manifest.get("scope") != "LOCAL_INTEGRATION_TEST"
    ):
        raise ValueError("Invalid base manifest")
    source_file, source_sha256, source_rows = _load_unique_npc_source(
        source_root
    )
    from crimescene.ingest.expanded_dataset import load_verified_dataset

    dataset_root = Path(dataset_root)
    parent = dataset_root.parent.resolve(strict=True)
    target = parent / "case001_1120_rag_revision3"
    manifest_path = target / "manifest.json"
    if not manifest_path.is_file() or manifest_path.is_symlink():
        raise ValueError("Revision3 dataset manifest unavailable")
    dataset_manifest = _load_json(manifest_path)
    if (
        dataset_manifest.get("collection") != RAG_COLLECTIONS["revision3"]
        or dataset_manifest.get("status") != "STAGING_ONLY"
        or dataset_manifest.get("runtime_enabled") is not False
    ):
        raise PermissionError("Invalid revision3 dataset")
    _, documents, cards, policies = load_verified_dataset(
        target,
        expected_collection=RAG_COLLECTIONS["revision3"],
    )

    e07 = next(
        (doc for doc in documents if doc.source_evidence_ids == ["E07"]),
        None,
    )
    if (
        e07 is None
        or e07.doc_id != "CASE001-DOC-E07-SEALED"
        or e07.policy_id != "POL-1120-LEGACY-CASE001-DOC-E07-SEALED"
        or e07.access_scope != "collected_evidence"
        or e07.protected_fact_ids
        or e07.required_ending is not None
        or e07.policy_id not in policies
    ):
        raise PermissionError("Unsafe or missing E07 dataset contract")
    e07_catalog = catalog.get("evidence", {}).get("E07")
    if (
        not isinstance(e07_catalog, dict)
        or e07_catalog.get("origin") != "case001_v7_1"
        or e07_catalog.get("legacy_rule", {}).get("score") != 2
    ):
        raise PermissionError("E07 catalog contract unavailable")
    e07_route = build_legacy_acquisition_candidate(
        "E07",
        e07_catalog,
        publication_ids={*LEGACY_PUBLICATION_IDS, "E07"},
    )

    dataset_cards = {card.get("id"): card for card in cards}
    card_contracts = {}
    for card_id in ("K-C10-02", "K-C10-08"):
        card = dataset_cards.get(card_id)
        row = source_rows.get(card_id)
        if card is None or row is None:
            raise PermissionError(f"Missing dataset/source card: {card_id}")
        policy = policies.get(card.get("policy_id"))
        card_contracts[card_id] = _review_card_contract(
            card_id=card_id,
            card=card,
            policy=policy,
            source_row=row,
            source_file=source_file,
            source_root=source_root,
            source_sha256=source_sha256,
        )

    binding = {
        "dataset_revision": "revision3",
        "collection": RAG_COLLECTIONS["revision3"],
        "manifest_sha256": sha256_bytes(manifest_path.read_bytes()),
    }
    changes = {
        "catalog_sha256": sha256_bytes(catalog_bytes),
        "approved_legacy_publication_ids": (
            [] if "E07" in base_manifest.get(
                "approved_legacy_publication_ids", []
            ) else ["E07"]
        ),
        "approved_evidence": (
            {} if "E07" in base_manifest.get("approved_evidence", {})
            else {
                "E07": {
                    "score": 2,
                    "required_evidence": ["E03", "E04"],
                    "legacy_document_id": e07.doc_id,
                    "legacy_content_hash": e07.content_hash,
                }
            }
        ),
        "approved_acquisition_routes": (
            {} if "E07" in base_manifest.get("approved_evidence", {})
            else {"E07": e07_route}
        ),
        "approved_npc_cards": {
            card_id: contract
            for card_id, contract in card_contracts.items()
            if card_id not in base_manifest.get("approved_npc_cards", {})
        },
        "rag_binding": binding,
    }
    if "approved_evidence_body_revision" not in base_manifest:
        from crimescene.ingest.evidence_body_revision import validate_revision3

        parent_revision = parent / "case001_1120_rag_revision2"
        changes["approved_evidence_body_revision"] = validate_revision3(
            parent_revision, target
        )
    return {
        "reviewed": False,
        "base_manifest_sha256": manifest_checksum(base_manifest).split(":", 1)[1],
        "changes": changes,
    }


def build_candidate(
    *,
    base_manifest,
    catalog,
    review,
    catalog_bytes,
    source_root=None,
    dataset_root=None,
    release_version="v0.24.0",
):
    if (
        not isinstance(base_manifest, dict)
        or base_manifest.get("case_id") != "CASE-001"
        or base_manifest.get("content_version") != CONTENT_VERSION
        or base_manifest.get("scope") != "LOCAL_INTEGRATION_TEST"
    ):
        raise ValueError("Invalid base manifest")
    if not isinstance(catalog, dict) or not isinstance(catalog.get("evidence"), dict):
        raise ValueError("Invalid catalog")

    delta = _reviewed_delta(review)
    candidate = copy.deepcopy(base_manifest)
    expected_base = review.get("base_manifest_sha256")
    if expected_base is not None:
        _require_sha(expected_base, "base_manifest_sha256")
        if expected_base != manifest_checksum(base_manifest).split(":", 1)[1]:
            raise ValueError("Base manifest checksum mismatch")
    before_protected = {
        key: copy.deepcopy(candidate.get(key))
        for key in ("approved_evidence", "approved_acquisition_routes", "approved_investigation_actions", "approved_e26_sections")
    }
    before_contracts = {
        key: copy.deepcopy(candidate.get(key))
        for key in (
            "approved_evidence",
            "approved_acquisition_routes",
            "approved_investigation_actions",
            "approved_npc_cards",
            "approved_npc_responses",
            "approved_npc_fixed_responses",
            "approved_presentation_stage_rules",
            "approved_response_intent_bindings",
            "approved_evidence_body_revision",
        )
    }

    catalog_digest = sha256_bytes(catalog_bytes)
    expected_catalog = delta.get("catalog_sha256", catalog_digest)
    _require_sha(expected_catalog, "catalog_sha256")
    if expected_catalog != catalog_digest:
        raise ValueError("Catalog checksum mismatch")
    candidate["catalog_sha256"] = catalog_digest

    if "approved_legacy_publication_ids" in delta:
        additions = delta["approved_legacy_publication_ids"]
        if (
            not isinstance(additions, list)
            or len(additions) != len(set(additions))
            or set(additions).intersection(
                candidate.get("approved_legacy_publication_ids", [])
            )
        ):
            raise ValueError("Invalid or duplicate legacy approval")
        candidate["approved_legacy_publication_ids"] = sorted(set(
            candidate.get("approved_legacy_publication_ids", [])
        ).union(additions))

    for key in (
        "approved_evidence",
        "approved_acquisition_routes",
        "approved_investigation_actions",
        "approved_npc_fixed_responses",
        "approved_presentation_stage_rules",
        "approved_response_intent_bindings",
        "approved_evidence_body_revision",
    ):
        if key in delta:
            candidate[key] = _merge_existing_safe(
                candidate.get(key), delta[key], key
            )

    if "approved_e26_sections" in delta:
        if delta["approved_e26_sections"] != ["A"]:
            raise PermissionError("Only Section A can be reviewed")
        candidate["approved_e26_sections"] = ["A"]

    if "rag_binding" in delta:
        if (
            not isinstance(delta["rag_binding"], dict)
            or (
                candidate.get("rag_binding") is not None
                and candidate.get("rag_binding") != delta["rag_binding"]
            )
        ):
            raise PermissionError("Existing RAG binding changed")
        candidate["rag_binding"] = copy.deepcopy(delta["rag_binding"])

    candidate["approved_npc_responses"] = copy.deepcopy(
        candidate.get("approved_npc_responses", [])
    )
    if "approved_npc_responses" in delta:
        additions = _prepare_npc_response_changes(
            delta["approved_npc_responses"], source_root
        )
        candidate["approved_npc_responses"] = _merge_response_safe(
            candidate["approved_npc_responses"], additions
        )

    if "approved_npc_cards" in delta:
        additions = _prepare_card_mapping(
            delta["approved_npc_cards"], source_root
        )
        candidate["approved_npc_cards"] = _merge_existing_safe(
            candidate.get("approved_npc_cards"), additions, "approved_npc_cards"
        )
    elif "approved_npc_cards" not in candidate:
        candidate["approved_npc_cards"] = {}

    for key, original in before_contracts.items():
        if isinstance(original, dict):
            for item_id, value in original.items():
                if candidate.get(key, {}).get(item_id) != value:
                    raise PermissionError(
                        f"Existing {key} contract changed: {item_id}"
                    )
        elif isinstance(original, list):
            if candidate.get(key, [])[:len(original)] != original:
                raise PermissionError(
                    f"Existing {key} contract changed"
                )

    approved = candidate.get("approved_evidence")
    routes = candidate.get("approved_acquisition_routes")
    if not isinstance(approved, dict) or not isinstance(routes, dict):
        raise ValueError("Evidence and acquisition approvals must be objects")
    if set(approved) != set(routes):
        raise ValueError("Evidence/acquisition coverage mismatch")
    if not set(before_protected["approved_evidence"] or {}).issubset(approved):
        raise PermissionError("Existing approved evidence was removed")
    for key in PROTECTED_IDS:
        if candidate.get("approved_evidence", {}).get(key) != before_protected["approved_evidence"].get(key):
            raise PermissionError("Protected evidence contract changed")
        if candidate.get("approved_acquisition_routes", {}).get(key) != before_protected["approved_acquisition_routes"].get(key):
            raise PermissionError("Protected acquisition contract changed")
    _validate_e07(candidate, catalog)
    _validate_excluded_npc_cards(candidate, base_manifest)
    new_evidence = set(candidate.get("approved_evidence", {})) - set(
        base_manifest.get("approved_evidence", {})
    )
    new_cards = set(candidate.get("approved_npc_cards", {})) - set(
        base_manifest.get("approved_npc_cards", {})
    )
    new_responses = len(candidate.get("approved_npc_responses", [])) - len(
        base_manifest.get("approved_npc_responses", [])
    )
    if (new_evidence or new_cards or new_responses) and dataset_root is None:
        raise ValueError("Dataset root is required for new approvals")
    if dataset_root is not None:
        _preflight_dataset(dataset_root, candidate, base_manifest)
    candidate["candidate_only"] = True
    candidate["candidate_release_version"] = release_version
    candidate["candidate_manifest_sha256"] = candidate_checksum(candidate)
    return candidate


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    base_group = parser.add_mutually_exclusive_group(required=True)
    base_group.add_argument("--base-manifest", type=Path)
    base_group.add_argument("--base-release-version")
    parser.add_argument("--catalog", type=Path, required=True)
    parser.add_argument("--review", type=Path)
    parser.add_argument("--prepare-review-output", type=Path)
    parser.add_argument("--source-root", type=Path)
    parser.add_argument("--dataset-root", type=Path)
    parser.add_argument("--release-version", default="v0.24.0")
    parser.add_argument(
        "--service-token-env",
        default="DJANGO_CONTENT_SERVICE_TOKEN",
    )
    parser.add_argument("--output", type=Path)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)

    if args.prepare_review_output is not None and (
        args.review is not None or args.write or args.output is not None
    ):
        parser.error(
            "--prepare-review-output cannot be combined with --review, "
            "--write, or --output"
        )
    if args.prepare_review_output is None and args.review is None:
        parser.error("--review is required unless preparing a review draft")
    if args.write and args.output is None:
        parser.error("--output is required with --write")
    if args.output and args.output.exists():
        raise SystemExit("Refusing existing output")

    if args.base_manifest is not None:
        base = _load_json(args.base_manifest)
    else:
        base = _load_base_manifest_from_django(
            args.base_release_version,
            args.service_token_env,
        )
    catalog_bytes = args.catalog.read_bytes()
    catalog = json.loads(catalog_bytes.decode("utf-8-sig"))
    if args.prepare_review_output is not None:
        output = args.prepare_review_output
        if output.exists():
            raise SystemExit("Refusing existing review output")
        draft = build_review_template(
            base_manifest=base,
            catalog=catalog,
            catalog_bytes=catalog_bytes,
            source_root=args.source_root,
            dataset_root=args.dataset_root,
        )
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(canonical_bytes(draft) + b"\n")
        print(json.dumps({
            "reviewed": False,
            "draft_path": str(output),
            "candidate_evidence": sorted(
                draft["changes"].get("approved_evidence", {})
            ),
            "candidate_npc_cards": sorted(
                draft["changes"].get("approved_npc_cards", {})
            ),
        }, ensure_ascii=False, sort_keys=True, indent=2))
        return
    review = _load_json(args.review)
    candidate = build_candidate(
        base_manifest=base,
        catalog=catalog,
        review=review,
        catalog_bytes=catalog_bytes,
        source_root=args.source_root,
        dataset_root=args.dataset_root,
        release_version=args.release_version,
    )
    summary = {
        "dry_run": not args.write,
        "candidate_only": True,
        "catalog_sha256": candidate["catalog_sha256"],
        "candidate_manifest_sha256": candidate["candidate_manifest_sha256"],
        "approved_evidence": sorted(candidate["approved_evidence"]),
    }
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True, indent=2))
    if args.write:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_bytes(canonical_bytes(candidate) + b"\n")


if __name__ == "__main__":
    main()
