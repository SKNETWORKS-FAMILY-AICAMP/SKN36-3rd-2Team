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
from crimescene.api.expanded_npc_release import (
    _validate_explicit_npc_contract,
)
from crimescene.api.expanded_release_runtime import LEGACY_DOCUMENT_IDS
from crimescene.api.v024_release_candidate import (
    _merge_existing_safe,
    _merge_response_safe,
    _preflight_dataset,
    _resolve_source_hash,
    _validate_excluded_npc_cards,
)
from crimescene.scenario.schemas.access_policy import AccessPolicy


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


def test_e07_uses_legacy_document_integrity_contract():
    assert "E07" in LEGACY_DOCUMENT_IDS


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


def test_multi_stage_contract_matches_reviewed_source_condition():
    policy = AccessPolicy(
        required_evidence=["E17", "E27"],
        required_presentations=["C10:E17", "C10:E27"],
        required_flags=[],
        required_ending=None,
        required_topics=[],
        required_disclosed_cards=[],
        required_character="C10",
        required_npc_stage=3,
    )
    contract = {
        "presentation_evidence_ids": ["E17", "E27"],
        "required_npc_stage": 3,
        "requires_multiple_presentation": True,
    }
    manifest = {"approved_evidence": {"E17": {}, "E27": {}}}

    _validate_explicit_npc_contract(
        mode="AFTER_PRESENTATION_MULTI_STAGE",
        contract=contract,
        manifest=manifest,
        row={"공개조건": "P:E17+E27 (3단계)"},
        policy=policy,
        npc_id="C10",
    )

    with pytest.raises(PermissionError):
        _validate_explicit_npc_contract(
            mode="AFTER_PRESENTATION_MULTI_STAGE",
            contract=contract,
            manifest=manifest,
            row={"공개조건": "P:E17+E27"},
            policy=policy,
            npc_id="C10",
        )


def test_candidate_merges_reject_existing_contract_overwrite_and_duplicate():
    with pytest.raises(PermissionError):
        _merge_existing_safe({"E01": {"score": 2}}, {"E01": {"score": 3}}, "approved_evidence")
    with pytest.raises(ValueError):
        _merge_existing_safe({"E01": {"score": 2}}, {"E01": {"score": 2}}, "approved_evidence")
    with pytest.raises(ValueError):
        _merge_response_safe(
            [{"card_id": "C10", "intent": "RELATIONSHIP"}],
            [{"card_id": "C10", "intent": "RELATIONSHIP"}],
        )


def test_k_c10_10_is_excluded_from_actual_release_candidates():
    with pytest.raises(PermissionError):
        _validate_excluded_npc_cards(
            {"approved_npc_cards": {"K-C10-10": {}}, "approved_npc_responses": []},
            {"approved_npc_cards": {}, "approved_npc_responses": []},
        )


def test_source_hash_rejects_parent_symlink(tmp_path):
    root = tmp_path / "source"
    root.mkdir()
    target = tmp_path / "outside"
    target.mkdir()
    (target / "card.txt").write_text("private", encoding="utf-8")
    try:
        (root / "linked").symlink_to(target, target_is_directory=True)
    except OSError:
        pytest.skip("symlink creation is unavailable on this Windows runner")
    with pytest.raises(ValueError, match="Symlink source parent"):
        _resolve_source_hash(
            {"source_file": "linked/card.txt"},
            root,
        )


def test_preflight_uses_revision_sibling_when_default_root_is_absent(
    tmp_path, monkeypatch
):
    revision = tmp_path / "case001_1120_rag_revision3"
    revision.mkdir()
    manifest_bytes = json.dumps(
        {
            "collection": "case001_rag_1120_revision3",
            "status": "STAGING_ONLY",
            "runtime_enabled": False,
            "file_hashes": {},
        },
        sort_keys=True,
    ).encode("utf-8")
    (revision / "manifest.json").write_bytes(manifest_bytes)
    monkeypatch.setattr(
        "crimescene.ingest.expanded_dataset.load_verified_dataset",
        lambda *args, **kwargs: ([], [], [], {}),
    )
    target, *_ = _preflight_dataset(
        tmp_path / "case001_1120_rag",
        {
            "rag_binding": {
                "dataset_revision": "revision3",
                "collection": "case001_rag_1120_revision3",
                "manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
            }
        },
        {"approved_evidence": {}, "approved_npc_cards": {}},
    )
    assert target == revision
