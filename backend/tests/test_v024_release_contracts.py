"""Synthetic v0.24 release-contract checks (no private source data)."""

import hashlib
import json
from copy import deepcopy
from types import SimpleNamespace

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
    _policy_is_at_least_as_restrictive,
    _preflight_dataset,
    _resolve_source_hash,
    _validate_excluded_npc_cards,
    build_candidate,
    build_review_template,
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
            "name": f"Synthetic {evidence_id}",
            "score": 2,
            "holder": holder,
            "prerequisites": list(prerequisites),
            "presentation": list(presentation),
            "q": f"Synthetic question for {evidence_id}",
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


def test_e07_rejects_wrong_score_but_preserves_catalog_metadata():
    from crimescene.api.v024_release_candidate import _validate_e07

    # Keep the fixture local and avoid reading any private source.
    catalog = {"evidence": {"E07": item("E07")}}
    candidate = {
        "approved_evidence": {
            "E07": {
                "score": 2,
                "required_evidence": ["E03", "E04"],
                "legacy_document_id": "CASE001-DOC-E07-SEALED",
                "legacy_content_hash": "0" * 64,
            }
        },
        "approved_legacy_publication_ids": ["E07"],
        "approved_acquisition_routes": {
            "E07": build_legacy_acquisition_candidate(
                "E07", catalog["evidence"]["E07"],
                publication_ids={*LEGACY_PUBLICATION_IDS, "E07"},
            )
        },
    }
    _validate_e07(candidate, catalog)
    catalog["evidence"]["E07"]["legacy_rule"]["score"] = 3
    with pytest.raises(PermissionError):
        _validate_e07(candidate, catalog)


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


def test_existing_npc_contracts_are_copied_without_normalization():
    existing_card = {
        "card_id": "K-C10-02",
        "character_id": "C10",
        "source_sha256": "1" * 64,
        "body_sha256": "2" * 64,
        "policy_sha256": "3" * 64,
        "legacy_extra": "preserve-me",
    }
    existing_response = {
        "card_id": "K-C10-02",
        "character_id": "C10",
        "intent": "RELATIONSHIP",
        "text": "synthetic public response",
        "policy": {
            "required_evidence": [],
            "required_presentations": [],
            "required_flags": [],
            "required_ending": None,
            "required_topics": [],
            "required_disclosed_cards": [],
            "required_character": "C10",
            "required_npc_stage": None,
        },
        "legacy_extra": "preserve-response",
    }
    base = {
        "case_id": "CASE-001",
        "content_version": "case001_1120",
        "scope": "LOCAL_INTEGRATION_TEST",
        "approved_evidence": {},
        "approved_acquisition_routes": {},
        "approved_npc_cards": {"K-C10-02": existing_card},
        "approved_npc_responses": [existing_response],
    }
    catalog_bytes = b'{"evidence":{}}'
    candidate = build_candidate(
        base_manifest=base,
        catalog={"evidence": {}},
        review={
            "reviewed": True,
            "changes": {
                "catalog_sha256": hashlib.sha256(catalog_bytes).hexdigest()
            },
        },
        catalog_bytes=catalog_bytes,
    )
    assert candidate["approved_npc_cards"] == base["approved_npc_cards"]
    assert candidate["approved_npc_responses"] == base["approved_npc_responses"]


def test_new_npc_card_delta_is_normalized_once(monkeypatch, tmp_path):
    import crimescene.api.v024_release_candidate as candidate_module

    monkeypatch.setattr(candidate_module, "_preflight_dataset", lambda *args: None)
    catalog_bytes = b'{"evidence":{}}'
    card = {
        "card_id": "K-C10-02",
        "character_id": "C10",
        "source_sha256": "1" * 64,
        "body_sha256": "2" * 64,
        "policy_sha256": "3" * 64,
        "content_version": "case001_1120",
        "scope": "LOCAL_INTEGRATION_TEST",
        "policy_id": "P02",
        "release_mode": "AFTER_PRESENTATION",
        "source_condition": "P:E20",
        "presentation_evidence_id": "E20",
    }
    candidate = build_candidate(
        base_manifest={
            "case_id": "CASE-001",
            "content_version": "case001_1120",
            "scope": "LOCAL_INTEGRATION_TEST",
            "approved_evidence": {},
            "approved_acquisition_routes": {},
            "approved_npc_cards": {},
        },
        catalog={"evidence": {}},
        review={
            "reviewed": True,
            "changes": {
                "catalog_sha256": hashlib.sha256(catalog_bytes).hexdigest(),
                "approved_npc_cards": {"K-C10-02": card},
            },
        },
        catalog_bytes=catalog_bytes,
        dataset_root=tmp_path,
    )
    assert candidate["approved_npc_cards"]["K-C10-02"] == card


def test_response_policy_cannot_weaken_card_policy():
    card_policy = AccessPolicy(
        required_evidence=["E20"],
        required_presentations=["C10:E20"],
        required_flags=[],
        required_ending=None,
        required_topics=[],
        required_disclosed_cards=[],
        required_character="C10",
        required_npc_stage=1,
    )
    weaker = card_policy.model_copy(update={"required_evidence": []})
    stricter = card_policy.model_copy(update={"required_npc_stage": 2})
    assert not _policy_is_at_least_as_restrictive(weaker, card_policy)
    assert _policy_is_at_least_as_restrictive(stricter, card_policy)


def test_review_template_reads_e07_and_c10_contracts_without_approval(
    tmp_path, monkeypatch
):
    source_root = tmp_path / "source"
    source_root.mkdir()
    source_file = source_root / "08_NPC_KNOWLEDGE_CARDS.csv"
    source_file.write_text(
        "card_id,npc_id,내용,공개조건\n"
        "K-C10-02,C10,synthetic E20 card,P:E20\n"
        "K-C10-08,C10,synthetic multi card,P:E17+E27 (3단계)\n",
        encoding="utf-8",
    )
    dataset_root = tmp_path / "case001_1120_rag"
    revision3 = tmp_path / "case001_1120_rag_revision3"
    revision2 = tmp_path / "case001_1120_rag_revision2"
    revision3.mkdir()
    revision2.mkdir()
    manifest_bytes = json.dumps({
        "collection": "case001_rag_1120_revision3",
        "status": "STAGING_ONLY",
        "runtime_enabled": False,
    }).encode()
    (revision3 / "manifest.json").write_bytes(manifest_bytes)

    def policy(evidence, presentations, stage):
        return AccessPolicy(
            required_evidence=evidence,
            required_presentations=presentations,
            required_flags=["INTERNAL_DRAFT_NOT_PUBLISHED"],
            required_ending=None,
            required_topics=[],
            required_disclosed_cards=[],
            required_character="C10",
            required_npc_stage=stage,
        )

    e07 = SimpleNamespace(
        source_evidence_ids=["E07"],
        doc_id="CASE001-DOC-E07-SEALED",
        policy_id="POL-1120-LEGACY-CASE001-DOC-E07-SEALED",
        access_scope="collected_evidence",
        protected_fact_ids=[],
        required_ending=None,
        content_hash="4" * 64,
    )
    cards = [
        {"id": "K-C10-02", "character_id": "C10", "policy_id": "P02", "body": "synthetic E20 card"},
        {"id": "K-C10-08", "character_id": "C10", "policy_id": "P08", "body": "synthetic multi card"},
    ]
    policies = {
        "POL-1120-LEGACY-CASE001-DOC-E07-SEALED": policy([], [], None),
        "P02": policy(["E20"], ["C10:E20"], 1),
        "P08": policy(["E17", "E27"], ["C10:E17", "C10:E27"], 3),
    }
    monkeypatch.setattr(
        "crimescene.ingest.expanded_dataset.load_verified_dataset",
        lambda *args, **kwargs: ([], [e07], cards, policies),
    )
    monkeypatch.setattr(
        "crimescene.ingest.evidence_body_revision.validate_revision3",
        lambda parent, target: {"synthetic": True},
    )
    catalog = {"evidence": {"E07": item("E07")}}
    catalog_bytes = json.dumps(catalog, sort_keys=True).encode()
    draft = build_review_template(
        base_manifest={
            "case_id": "CASE-001",
            "content_version": "case001_1120",
            "scope": "LOCAL_INTEGRATION_TEST",
            "approved_evidence": {},
            "approved_acquisition_routes": {},
            "approved_npc_cards": {},
        },
        catalog=catalog,
        catalog_bytes=catalog_bytes,
        source_root=source_root,
        dataset_root=dataset_root,
    )
    assert draft["reviewed"] is False
    assert set(draft["changes"]["approved_npc_cards"]) == {
        "K-C10-02", "K-C10-08"
    }
    assert "E07" in draft["changes"]["approved_evidence"]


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
