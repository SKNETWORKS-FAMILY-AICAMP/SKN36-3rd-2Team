"""Issue #406: release compatibility without approval bypass."""

from types import SimpleNamespace

import pytest

from crimescene.api.expanded_chapter_runtime import (
    RELEASE_MANIFEST_CHECKSUMS,
    configure_expanded_chapters,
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
