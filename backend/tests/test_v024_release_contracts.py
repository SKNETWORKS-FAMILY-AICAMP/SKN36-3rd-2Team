"""Synthetic v0.24 release-contract checks (no private source data)."""

import hashlib
import json
from copy import deepcopy

import pytest

from crimescene.api.expanded_acquisition_runtime import (
    LEGACY_PUBLICATION_IDS,
    build_legacy_acquisition_candidate,
    load_published_acquisition_policies,
    resolve_legacy_publication_ids,
)


RULES = {
    "E01": ("C01", (), ()),
    "E02": ("C05", ("E10",), ()),
    "E03": ("C06", ("E02",), ("C06:E02",)),
    "E04": ("C04", ("E01",), ("C04:E01",)),
    "E05": ("C03", ("E04",), ()),
    "E06": ("C04", ("E03", "E04", "E05"), ("C04:E04", "C04:E05")),
    "E07": ("C08", ("E03", "E04"), ("C08:E04",)),
    "E10": ("C05", ("E01",), ()),
}


def item(evidence_id):
    holder, prerequisites, presentation = RULES[evidence_id]
    return {
        "origin": "case001_v7_1",
        "legacy_rule": {
            "holder": holder,
            "prerequisites": list(prerequisites),
            "presentation": list(presentation),
        },
    }


def release(tmp_path, *, approve_e07):
    catalog = {"evidence": {eid: item(eid) for eid in RULES}}
    catalog_path = tmp_path / "catalog.json"
    raw = json.dumps(
        catalog,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    catalog_path.write_bytes(raw)

    # The synthetic catalog contains the candidate route in both cases; the
    # manifest opt-in, not the test fixture construction, controls publication.
    publication_ids = set(LEGACY_PUBLICATION_IDS)
    publication_ids.add("E07")

    approved_ids = list(RULES)
    manifest = {
        "case_id": "CASE-001",
        "content_version": "case001_1120",
        "scope": "LOCAL_INTEGRATION_TEST",
        "approved_evidence": {eid: {} for eid in approved_ids},
        "approved_acquisition_routes": {},
        "approved_investigation_actions": {},
        "approved_e26_sections": [],
        "catalog_sha256": hashlib.sha256(raw).hexdigest(),
    }
    if approve_e07:
        manifest["approved_legacy_publication_ids"] = ["E07"]

    for eid in approved_ids:
        manifest["approved_acquisition_routes"][eid] = (
            build_legacy_acquisition_candidate(
                eid,
                catalog["evidence"][eid],
                publication_ids=publication_ids,
            )
        )
    return manifest, catalog_path


def test_e07_is_not_part_of_base_legacy_contract():
    assert "E07" not in LEGACY_PUBLICATION_IDS
    assert "E07" not in resolve_legacy_publication_ids()
    with pytest.raises(PermissionError):
        build_legacy_acquisition_candidate("E07", item("E07"))


def test_e07_requires_explicit_manifest_opt_in(tmp_path):
    blocked, catalog_path = release(tmp_path, approve_e07=False)
    with pytest.raises(PermissionError, match="explicit release approval"):
        load_published_acquisition_policies(
            manifest=blocked,
            catalog_path=catalog_path,
        )

    approved, catalog_path = release(tmp_path, approve_e07=True)
    policies = load_published_acquisition_policies(
        manifest=approved,
        catalog_path=catalog_path,
    )

    assert "E07" in resolve_legacy_publication_ids(approved)
    assert policies["E07"].routes[0].policy.required_character == "C08"
    assert policies["E07"].routes[0].policy.required_evidence == ["E03", "E04"]
    assert policies["E07"].routes[0].policy.required_presentations == ["C08:E04"]


def test_legacy_candidate_rejects_cross_npc_presentation():
    malformed = deepcopy(item("E07"))
    malformed["legacy_rule"]["presentation"] = ["C04:E04"]
    with pytest.raises(ValueError, match="presentation owner"):
        build_legacy_acquisition_candidate(
            "E07",
            malformed,
            publication_ids={*LEGACY_PUBLICATION_IDS, "E07"},
        )
