"""Version-bound chapter policy for CASE-001."""

import hashlib
import json
import os
import re
from types import MappingProxyType

from crimescene.scenario.chapter_progress import ChapterUnlockRule

VERSION = "case001_1120"
RELEASE = "v0.15.0"
CANDIDATE_MANIFEST_SHA256 = (
    "5af78b00e658beadb4721b168c53d5d7c85bdb312f3da2017f4395ae031f7845"
)
V024_FINAL_MANIFEST_ENV = "CRIMESCENE_V024_FINAL_MANIFEST_SHA256"

# Bind the local policy to the verified immutable release.
MANIFEST_SHA256 = (
    "dfc2e83129875cf643d89b67d0f99398b"
    "5846324bf875f992f4663155d69f65b"
)

# Keep each release bound to its exact manifest checksum.
RELEASE_MANIFEST_CHECKSUMS = MappingProxyType({
    RELEASE: MANIFEST_SHA256,
    "v0.20.0": "000557b8afaf1e2bc77d1713a444d00beb1faa773d198383aa4b0f2848e64ff1",
    "v0.21.0": "f93e2da4518cfc428a1ca89ab135dcec9c2f4fea0553684eb83ca8dc40df8573",
    "v0.22.0": "9a78e6720b754c673e70d147362c079b644c4d2053a6a498b6aa62b3a80c66b2",
    "v0.23.0": "bd551c61d3b9f6099d31d26f65567b840d26e9c5ffc71089bca6485136545c27",
    "v0.19.0": (
        "d21ce2b47e98d4fcaeff5579ca8461f"
        "ccec5500b427e667cff5c83533fbed94e"
    ),
    "v0.17.0": "0cfca7b257f5ce433a08bcaf36760338d281361ca6aec84e7ba2f1d5a02896ed",
    "v0.16.0": (
        "8a57521bad6b4f5c941cc0d3de156810"
        "f8f6a20d1b1a80baa94164a5d9d8e969"
    ),
})

BRANCH_REQUIREMENTS = frozenset({"E11", "E19", "E20"})

FINAL_REQUIREMENTS = frozenset({
    "E17", "E20", "E26", "E27", "E28",
})

FINAL_FLAGS = frozenset({
    "ACT_AUDIT_LOG_ACCESS_VERIFIED",
    "INF_POST_EVENT_DELETE",
    "ACT_ACCOUNTING_VERSIONS_COMPARED",
})


def configured_release_manifest_checksum(release_version):
    """Return only a separately configured published checksum.

    The v0.24 candidate digest is deliberately not accepted as a runtime
    release binding.  Until AWS provides the final published manifest digest,
    v0.24 remains unavailable to the chapter/component loaders.
    """
    if release_version != "v0.24.0":
        return RELEASE_MANIFEST_CHECKSUMS.get(release_version)
    value = os.getenv(V024_FINAL_MANIFEST_ENV, "").strip()
    if (
        not re.fullmatch(r"[0-9a-f]{64}", value)
        or value == CANDIDATE_MANIFEST_SHA256
    ):
        return None
    return value


def _validate_v024_e07_contract(manifest):
    contract = manifest.get("approved_evidence", {}).get("E07")
    route = manifest.get("approved_acquisition_routes", {}).get("E07")
    routes = route.get("routes") if isinstance(route, dict) else None
    policy = routes[0].get("policy") if isinstance(routes, list) and routes else None
    if (
        not isinstance(contract, dict)
        or contract.get("score") != 2
        or contract.get("required_evidence") != ["E03", "E04"]
        or not isinstance(contract.get("legacy_document_id"), str)
        or not isinstance(contract.get("legacy_content_hash"), str)
        or "E07" not in manifest.get("approved_legacy_publication_ids", [])
        or not isinstance(route, dict)
        or route.get("evidence_id") != "E07"
        or not isinstance(policy, dict)
        or policy.get("required_character") != "C08"
        or policy.get("required_evidence") != ["E03", "E04"]
        or policy.get("required_presentations") != ["C08:E04"]
    ):
        raise PermissionError("Invalid v0.24 E07 publication contract")


def build_expanded_chapter_rules():
    """Construct immutable server-side chapter rules."""

    return MappingProxyType({
        "CH01": ChapterUnlockRule(
            target_chapter="CH01",
            requires_completed_prologue=True,
        ),
        "CH02": ChapterUnlockRule(
            target_chapter="CH02",
            required_evidence=BRANCH_REQUIREMENTS,
        ),
        "CH03": ChapterUnlockRule(
            target_chapter="CH03",
            required_evidence=BRANCH_REQUIREMENTS,
        ),
        "CH04": ChapterUnlockRule(
            target_chapter="CH04",
            required_evidence=FINAL_REQUIREMENTS,
            required_flags=FINAL_FLAGS,
        ),
    })


def configure_expanded_chapters(
    *,
    app,
    manifest,
    release_version,
):
    """Reject unverified release/chapter policy combinations."""

    if not isinstance(manifest, dict) or {"candidate_only", "candidate_release_version", "candidate_manifest_sha256"}.intersection(manifest):
        raise PermissionError("Candidate or invalid manifest cannot be loaded")

    expected_checksum = configured_release_manifest_checksum(release_version)

    if release_version == "v0.24.0" and expected_checksum is None:
        raise PermissionError("Final v0.24 manifest checksum unavailable")

    if expected_checksum is None:
        if manifest.get("approved_e26_inference") is True:
            raise PermissionError(
                "Chapter policy unavailable for release"
            )

        # Preserve previous releases without enabling new rules.
        return

    if (
        manifest.get("case_id") != "CASE-001"
        or manifest.get("content_version") != VERSION
        or manifest.get("scope") != "LOCAL_INTEGRATION_TEST"
        or manifest.get("approved_e26_sections") != ["A"]
        or manifest.get("approved_e26_inference") is not True
    ):
        raise PermissionError("Invalid chapter release contract")

    checksum = hashlib.sha256(
        json.dumps(
            manifest,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()

    if checksum != expected_checksum:
        raise PermissionError("Chapter release checksum mismatch")

    approved = manifest.get("approved_evidence")

    if not isinstance(approved, dict):
        raise TypeError("Approved evidence unavailable")

    if not (
        BRANCH_REQUIREMENTS | FINAL_REQUIREMENTS
    ).issubset(approved):
        raise PermissionError("Chapter evidence not published")

    if "E30" in approved:
        raise PermissionError("Protected evidence published")
    if "E07" in approved:
        if release_version != "v0.24.0":
            raise PermissionError("E07 is unavailable before v0.24.0")
        _validate_v024_e07_contract(manifest)

    if app.state.e26_section_a_approved is not True:
        raise PermissionError("E26 section A not approved")

    app.state.chapter_unlock_rules = build_expanded_chapter_rules()

    print(
        "APPROVED CHAPTER RULES:",
        sorted(app.state.chapter_unlock_rules),
    )
    print("INVESTIGATION BRANCH REVISITS: ENABLED")


def resolve_component_release_version(manifest, release_version):
    """Inherit unchanged components only for verified releases."""
    if not isinstance(manifest, dict) or {"candidate_only", "candidate_release_version", "candidate_manifest_sha256"}.intersection(manifest):
        raise PermissionError("Candidate or invalid manifest cannot be loaded")

    if release_version not in {
        "v0.21.0", "v0.22.0", "v0.23.0", "v0.24.0"
    }:
        return release_version

    digest = hashlib.sha256(
        json.dumps(
            manifest,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()

    expected_checksum = configured_release_manifest_checksum(release_version)
    if expected_checksum is None or digest != expected_checksum:
        raise PermissionError("Unapproved inherited component manifest")

    if release_version == "v0.22.0":
        # Only the optional story contract may differ from v0.21.0.
        parent = dict(manifest)
        stories = parent.pop("approved_story_events", None)

        if not isinstance(stories, dict) or not stories:
            raise PermissionError("Story event contract unavailable")

        parent_digest = hashlib.sha256(
            json.dumps(
                parent,
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest()

        if parent_digest != RELEASE_MANIFEST_CHECKSUMS["v0.21.0"]:
            raise PermissionError("Inherited release contract changed")

    for key in ("approved_fund_gap_puzzle", "approved_truth"):
        approval = manifest.get(key)

        if (
            not isinstance(approval, dict)
            or approval.get("release_version") != "v0.20.0"
        ):
            raise PermissionError("Invalid inherited component approval")

    return "v0.20.0"
