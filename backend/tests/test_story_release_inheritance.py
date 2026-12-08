import copy
import hashlib
import json

from types import SimpleNamespace

import pytest

from crimescene.api import expanded_chapter_runtime as runtime


def digest(manifest):
    return hashlib.sha256(
        json.dumps(
            manifest,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()


@pytest.fixture
def releases(monkeypatch):
    base = {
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
        "approved_fund_gap_puzzle": {
            "release_version": "v0.20.0",
        },
        "approved_truth": {
            "release_version": "v0.20.0",
        },
        "approved_e26_story_event": {
            "story_id": "STORY_026",
        },
    }

    candidate = copy.deepcopy(base)
    candidate["approved_story_events"] = {
        "bindings_sha256": "a" * 64,
        "conditions_sha256": "b" * 64,
        "payload_sha256": {
            "EVT-CH01-101": "c" * 64,
        },
        "image_sha256": {
            "EVT-CH01-101": "d" * 64,
        },
    }

    checksums = {
        **runtime.RELEASE_MANIFEST_CHECKSUMS,
        "v0.21.0": digest(base),
        "v0.22.0": digest(candidate),
    }

    monkeypatch.setattr(
        runtime,
        "RELEASE_MANIFEST_CHECKSUMS",
        checksums,
    )

    return base, candidate, checksums


def test_registered_production_checksum():
    assert runtime.RELEASE_MANIFEST_CHECKSUMS["v0.22.0"] == (
        "9a78e6720b754c673e70d147362c079b6"
        "44c4d2053a6a498b6aa62b3a80c66b2"
    )


def test_previous_release_preserved(releases):
    base, _, _ = releases

    assert runtime.resolve_component_release_version(
        base, "v0.21.0",
    ) == "v0.20.0"


def test_new_release_inherits_components(releases):
    _, candidate, _ = releases

    assert runtime.resolve_component_release_version(
        candidate, "v0.22.0",
    ) == "v0.20.0"


def test_original_component_release_unchanged(releases):
    base, _, _ = releases

    assert runtime.resolve_component_release_version(
        base, "v0.20.0",
    ) == "v0.20.0"


def test_new_release_chapter_rules(releases):
    _, candidate, _ = releases

    app = SimpleNamespace(
        state=SimpleNamespace(
            e26_section_a_approved=True,
        ),
    )

    runtime.configure_expanded_chapters(
        app=app,
        manifest=candidate,
        release_version="v0.22.0",
    )

    assert set(app.state.chapter_unlock_rules) == {
        "CH01", "CH02", "CH03", "CH04",
    }


def test_story_hash_tampering_rejected(releases):
    _, candidate, _ = releases

    candidate["approved_story_events"]["image_sha256"][
        "EVT-CH01-101"
    ] = "e" * 64

    with pytest.raises(PermissionError):
        runtime.resolve_component_release_version(
            candidate, "v0.22.0",
        )


@pytest.mark.parametrize(
    "key",
    [
        "approved_evidence",
        "approved_truth",
        "approved_fund_gap_puzzle",
        "approved_e26_story_event",
        "approved_e26_inference",
    ],
)
def test_parent_contract_changes_rejected(releases, key):
    _, candidate, checksums = releases

    candidate[key] = {}

    # Even a registered child hash cannot override the parent.
    checksums["v0.22.0"] = digest(candidate)

    with pytest.raises(
        PermissionError,
        match="Inherited release contract changed",
    ):
        runtime.resolve_component_release_version(
            candidate, "v0.22.0",
        )


def test_missing_story_contract_rejected(releases):
    _, candidate, checksums = releases

    candidate.pop("approved_story_events")
    checksums["v0.22.0"] = digest(candidate)

    with pytest.raises(
        PermissionError,
        match="Story event contract unavailable",
    ):
        runtime.resolve_component_release_version(
            candidate, "v0.22.0",
        )


def test_unknown_release_chapter_policy_rejected(releases):
    _, candidate, _ = releases

    app = SimpleNamespace(
        state=SimpleNamespace(
            e26_section_a_approved=True,
        ),
    )

    with pytest.raises(PermissionError):
        runtime.configure_expanded_chapters(
            app=app,
            manifest=candidate,
            release_version="v0.99.0",
        )


def test_e26_protection_preserved(releases):
    _, candidate, _ = releases

    app = SimpleNamespace(
        state=SimpleNamespace(
            e26_section_a_approved=False,
        ),
    )

    with pytest.raises(PermissionError):
        runtime.configure_expanded_chapters(
            app=app,
            manifest=candidate,
            release_version="v0.22.0",
        )
