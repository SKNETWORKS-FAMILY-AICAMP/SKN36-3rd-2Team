"""Build a reviewed v0.24.0 release candidate without activating it.

The command consumes an already-approved base manifest (from the local file or
the local Django content API), a catalog and a reviewer-supplied delta.  It
never changes a release/approval record.  Dry-run is the default; ``--write``
is required to emit the candidate manifest.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
from pathlib import Path

from crimescene.api.expanded_acquisition_runtime import (
    LEGACY_PUBLICATION_IDS,
    build_legacy_acquisition_candidate,
)
from crimescene.scenario.acquisition_policy import AcquisitionPolicy


CONTENT_VERSION = "case001_1120"
PROTECTED_IDS = frozenset({"E26", "E27", "E29", "E30"})
HEX64 = set("0123456789abcdef")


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
    delta = review.get("changes")
    if not isinstance(delta, dict):
        raise ValueError("Review changes are required")
    return delta


def _resolve_source_hash(change, source_root: Path | None):
    digest = change.get("source_sha256")
    source_file = change.get("source_file")
    if source_file is not None:
        if source_root is None:
            raise ValueError("source_root is required for source_file")
        path = (source_root / source_file).resolve()
        root = source_root.resolve()
        if root not in path.parents or path.is_symlink() or not path.is_file():
            raise ValueError("Invalid source_file")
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
    if "E07" not in candidate.get("approved_legacy_publication_ids", []):
        raise PermissionError("E07 requires explicit legacy approval")
    item = catalog.get("evidence", {}).get("E07")
    if not isinstance(item, dict) or item.get("origin") != "case001_v7_1":
        raise ValueError("E07 catalog origin mismatch")
    rule = item.get("legacy_rule")
    if rule != {
        "holder": "C08",
        "prerequisites": ["E03", "E04"],
        "presentation": ["C08:E04"],
    }:
        raise PermissionError("E07 legacy rule mismatch")
    policy = candidate.get("approved_acquisition_routes", {}).get("E07")
    if not isinstance(policy, dict):
        raise ValueError("E07 acquisition route is required")
    built = build_legacy_acquisition_candidate(
        "E07", item, publication_ids={*LEGACY_PUBLICATION_IDS, "E07"}
    )
    if policy != built:
        raise PermissionError("E07 acquisition route mismatch")


def build_candidate(
    *,
    base_manifest,
    catalog,
    review,
    catalog_bytes,
    source_root=None,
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

    catalog_digest = sha256_bytes(catalog_bytes)
    expected_catalog = delta.get("catalog_sha256", catalog_digest)
    _require_sha(expected_catalog, "catalog_sha256")
    if expected_catalog != catalog_digest:
        raise ValueError("Catalog checksum mismatch")
    candidate["catalog_sha256"] = catalog_digest

    if "approved_legacy_publication_ids" in delta:
        candidate["approved_legacy_publication_ids"] = sorted(set(
            candidate.get("approved_legacy_publication_ids", [])
        ).union(delta["approved_legacy_publication_ids"]))

    for key in (
        "approved_evidence",
        "approved_acquisition_routes",
        "approved_investigation_actions",
        "approved_npc_fixed_responses",
        "approved_presentation_stage_rules",
        "approved_response_intent_bindings",
    ):
        if key in delta:
            if not isinstance(delta[key], dict):
                raise ValueError(f"Invalid {key}")
            current = copy.deepcopy(candidate.get(key, {}))
            current.update(copy.deepcopy(delta[key]))
            candidate[key] = current

    if "approved_e26_sections" in delta:
        if delta["approved_e26_sections"] != ["A"]:
            raise PermissionError("Only Section A can be reviewed")
        candidate["approved_e26_sections"] = ["A"]

    for key in ("approved_npc_cards",):
        if key in delta:
            if not isinstance(delta[key], dict):
                raise ValueError(f"Invalid {key}")
            current = copy.deepcopy(candidate.get(key, {}))
            current.update(copy.deepcopy(delta[key]))
            candidate[key] = current

    if "approved_npc_responses" in delta:
        if not isinstance(delta["approved_npc_responses"], list):
            raise ValueError("Invalid approved_npc_responses")
        current = list(candidate.get("approved_npc_responses", []))
        current.extend(copy.deepcopy(delta["approved_npc_responses"]))
        candidate["approved_npc_responses"] = current

    candidate["approved_npc_responses"] = _prepare_npc_response_changes(
        candidate.get("approved_npc_responses", []), source_root
    )
    if isinstance(candidate.get("approved_npc_cards"), list):
        cards = candidate["approved_npc_cards"]
        candidate["approved_npc_cards"] = {
            item["card_id"]: item
            for item in _prepare_card_changes(cards, source_root)
        }
    elif candidate.get("approved_npc_cards"):
        candidate["approved_npc_cards"] = _prepare_card_mapping(
            candidate["approved_npc_cards"], source_root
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
    parser.add_argument("--review", type=Path, required=True)
    parser.add_argument("--source-root", type=Path)
    parser.add_argument("--release-version", default="v0.24.0")
    parser.add_argument(
        "--service-token-env",
        default="DJANGO_CONTENT_SERVICE_TOKEN",
    )
    parser.add_argument("--output", type=Path)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)

    if args.write and args.output is None:
        parser.error("--output is required with --write")
    if args.output and args.output.exists() and args.output.is_symlink():
        raise SystemExit("Refusing symlink output")

    if args.base_manifest is not None:
        base = _load_json(args.base_manifest)
    else:
        base = _load_base_manifest_from_django(
            args.base_release_version,
            args.service_token_env,
        )
    catalog_bytes = args.catalog.read_bytes()
    catalog = json.loads(catalog_bytes.decode("utf-8-sig"))
    review = _load_json(args.review)
    candidate = build_candidate(
        base_manifest=base,
        catalog=catalog,
        review=review,
        catalog_bytes=catalog_bytes,
        source_root=args.source_root,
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
