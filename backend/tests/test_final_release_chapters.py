import hashlib
import json
from types import SimpleNamespace

import pytest

from crimescene.api import expanded_chapter_runtime as runtime


@pytest.fixture
def manifest():
    return {
        "case_id": "CASE-001",
        "content_version": "case001_1120",
        "scope": "LOCAL_INTEGRATION_TEST",
        "approved_e26_sections": ["A"],
        "approved_e26_inference": True,
        "approved_evidence": {
            eid: {}
            for eid in (
                runtime.BRANCH_REQUIREMENTS
                | runtime.FINAL_REQUIREMENTS
            )
        },
    }


def checksum(manifest):
    return hashlib.sha256(
        json.dumps(
            manifest,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()


def app():
    return SimpleNamespace(
        state=SimpleNamespace(
            e26_section_a_approved=True
        )
    )


@pytest.mark.parametrize(
    "version",
    [
        "v0.15.0",
        "v0.16.0",
        "v0.17.0",
        "v0.19.0",
        "v0.20.0",
    ]
)
def test_version_bound_chapter_policy(
    monkeypatch, manifest, version
):
    monkeypatch.setattr(
        runtime,
        "RELEASE_MANIFEST_CHECKSUMS",
        {version: checksum(manifest)},
    )

    application = app()

    runtime.configure_expanded_chapters(
        app=application,
        manifest=manifest,
        release_version=version,
    )

    assert application.state.chapter_unlock_rules == (
        runtime.build_expanded_chapter_rules()
    )


def test_modified_manifest_denied(monkeypatch, manifest):
    monkeypatch.setattr(
        runtime,
        "RELEASE_MANIFEST_CHECKSUMS",
        {"v0.16.0": checksum(manifest)},
    )

    manifest["unreviewed_change"] = True

    application = app()

    with pytest.raises(PermissionError):
        runtime.configure_expanded_chapters(
            app=application,
            manifest=manifest,
            release_version="v0.16.0",
        )

    assert not hasattr(
        application.state,
        "chapter_unlock_rules",
    )


def test_unknown_release_denied(manifest):
    with pytest.raises(PermissionError):
        runtime.configure_expanded_chapters(
            app=app(),
            manifest=manifest,
            release_version="v0.18.0",
        )


@pytest.mark.parametrize("version", ["v0.17.0", "v0.19.0", "v0.20.0"])
def test_registered_release_rejects_unbound_manifest(manifest, version):
    application = app()

    with pytest.raises(PermissionError):
        runtime.configure_expanded_chapters(
            app=application,
            manifest=manifest,
            release_version=version,
        )

    assert not hasattr(
        application.state,
        "chapter_unlock_rules",
    )


def test_exact_release_checksums():
    assert runtime.RELEASE_MANIFEST_CHECKSUMS == {
        "v0.23.0": "bd551c61d3b9f6099d31d26f65567b840d26e9c5ffc71089bca6485136545c27",
        "v0.22.0": "9a78e6720b754c673e70d147362c079b644c4d2053a6a498b6aa62b3a80c66b2",
        "v0.21.0": "f93e2da4518cfc428a1ca89ab135dcec9c2f4fea0553684eb83ca8dc40df8573",
        "v0.20.0": "000557b8afaf1e2bc77d1713a444d00beb1faa773d198383aa4b0f2848e64ff1",
        "v0.15.0": (
            "dfc2e83129875cf643d89b67d0f99398b"
            "5846324bf875f992f4663155d69f65b"
        ),
        "v0.16.0": (
            "8a57521bad6b4f5c941cc0d3de156810"
            "f8f6a20d1b1a80baa94164a5d9d8e969"
        ),
        "v0.17.0": (
            "0cfca7b257f5ce433a08bcaf36760338d"
            "281361ca6aec84e7ba2f1d5a02896ed"
        ),
        "v0.19.0": (
            "d21ce2b47e98d4fcaeff5579ca8461f"
            "ccec5500b427e667cff5c83533fbed94e"
        ),
    }
