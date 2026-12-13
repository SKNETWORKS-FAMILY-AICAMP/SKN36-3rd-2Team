"""Issue #406: release compatibility without approval bypass."""

import hashlib
import json
from types import SimpleNamespace

import pytest

from crimescene.api.expanded_chapter_runtime import (
    CANDIDATE_MANIFEST_SHA256,
    RELEASE_MANIFEST_CHECKSUMS,
    configured_release_manifest_checksum,
    configure_expanded_chapters,
    resolve_component_release_version,
)
from crimescene.chat.npc_evidence_recovery import (
    supports_schedule_recovery,
)


EXPECTED_CHECKSUMS = {
    "v0.20.0": (
        "000557b8afaf1e2bc77d1713a444d00be"
        "b1faa773d198383aa4b0f2848e64ff1"
    ),
    "v0.21.0": (
        "f93e2da4518cfc428a1ca89ab135dcec9"
        "c2f4fea0553684eb83ca8dc40df8573"
    ),
}


@pytest.mark.parametrize(
    "version,checksum",
    EXPECTED_CHECKSUMS.items(),
)
def test_exact_release_checksum(version, checksum):
    assert len(checksum) == 64
    assert RELEASE_MANIFEST_CHECKSUMS[version] == checksum


@pytest.mark.parametrize(
    "version,expected",
    [
        ("v0.20.0", True),
        ("v0.21.0", True),
        ("v0.19.0", False),
        ("v0.22.0", False),
        ("v0.21.1", False),
        ("latest", False),
        ("", False),
        (None, False),
        ([], False),
    ],
)
def test_recovery_release_allowlist(version, expected):
    resources = SimpleNamespace(
        release_version=version
    )

    assert supports_schedule_recovery(
        resources
    ) is expected


@pytest.mark.parametrize(
    "version",
    ["v0.20.0", "v0.21.0"],
)
def test_version_name_cannot_bypass_checksum(version):
    app = SimpleNamespace(
        state=SimpleNamespace(
            e26_section_a_approved=True
        )
    )

    manifest = {
        "case_id": "CASE-001",
        "content_version": "case001_1120",
        "scope": "LOCAL_INTEGRATION_TEST",
        "approved_e26_sections": ["A"],
        "approved_e26_inference": True,
        "approved_evidence": {},
    }

    with pytest.raises(
        PermissionError,
        match="checksum mismatch",
    ):
        configure_expanded_chapters(
            app=app,
            manifest=manifest,
            release_version=version,
        )

    assert not hasattr(
        app.state, "chapter_unlock_rules"
    )


def test_unknown_release_cannot_enable_chapter_rules():
    app = SimpleNamespace(
        state=SimpleNamespace(
            e26_section_a_approved=True
        )
    )

    with pytest.raises(PermissionError):
        configure_expanded_chapters(
            app=app,
            manifest={
                "approved_e26_inference": True,
            },
            release_version="v0.99.0",
        )

    assert not hasattr(
        app.state, "chapter_unlock_rules"
    )


def test_release_checksum_mapping_is_immutable():
    with pytest.raises(TypeError):
        RELEASE_MANIFEST_CHECKSUMS["v0.99.0"] = "0" * 64


def test_v024_candidate_checksum_is_not_a_runtime_release(monkeypatch):
    monkeypatch.setenv(
        "CRIMESCENE_V024_FINAL_MANIFEST_SHA256",
        CANDIDATE_MANIFEST_SHA256,
    )
    assert configured_release_manifest_checksum("v0.24.0") is None


def test_v024_requires_separate_final_checksum(monkeypatch):
    monkeypatch.delenv("CRIMESCENE_V024_FINAL_MANIFEST_SHA256", raising=False)
    with pytest.raises(PermissionError, match="Final v0.24 manifest"):
        configure_expanded_chapters(
            app=SimpleNamespace(
                state=SimpleNamespace(e26_section_a_approved=True)
            ),
            manifest={"approved_e26_inference": True},
            release_version="v0.24.0",
        )


def test_v024_component_inheritance_requires_final_checksum(monkeypatch):
    manifest = {
        "case_id": "CASE-001",
        "content_version": "case001_1120",
        "scope": "LOCAL_INTEGRATION_TEST",
        "approved_fund_gap_puzzle": {"release_version": "v0.20.0"},
        "approved_truth": {"release_version": "v0.20.0"},
    }
    checksum = hashlib.sha256(
        json.dumps(
            manifest, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode()
    ).hexdigest()
    monkeypatch.setenv("CRIMESCENE_V024_FINAL_MANIFEST_SHA256", checksum)
    assert resolve_component_release_version(manifest, "v0.24.0") == "v0.20.0"


@pytest.mark.parametrize("field,value", [
    ("candidate_only", False),
    ("candidate_release_version", "v0.24.0"),
    ("candidate_manifest_sha256", "f" * 64),
])
def test_v024_candidate_fields_cannot_bypass_release_binding(monkeypatch, field, value):
    manifest = {field: value}
    digest = hashlib.sha256(json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    monkeypatch.setenv("CRIMESCENE_V024_FINAL_MANIFEST_SHA256", digest)
    with pytest.raises(PermissionError, match="Candidate"):
        configure_expanded_chapters(app=SimpleNamespace(), manifest=manifest, release_version="v0.24.0")
    with pytest.raises(PermissionError, match="Candidate"):
        resolve_component_release_version(manifest, "v0.24.0")
