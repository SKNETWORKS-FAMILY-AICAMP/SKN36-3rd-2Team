"""Regression tests for Django and FastAPI staging approval."""

import importlib.util
from pathlib import Path
from unittest.mock import Mock

import pytest

from crimescene.api import staging_release_approval


BACKEND = Path(__file__).resolve().parents[1]

DJANGO_GATE = (
    BACKEND
    / "django_service/apps/content/staging_release_approval.py"
)


@pytest.fixture(params=["fastapi", "django"])
def gate(request):
    if request.param == "fastapi":
        return staging_release_approval

    spec = importlib.util.spec_from_file_location(
        "django_staging_approval",
        DJANGO_GATE,
    )

    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    return module


@pytest.fixture
def manifest():
    return {
        "case_id": "CASE-001",
        "content_version": "case001_1120",
        "scope": "LOCAL_INTEGRATION_TEST",
        "approved_evidence": {"TEST": {}},
    }


@pytest.fixture
def approval(gate, manifest):
    return {
        "status": "APPROVED",
        "scope": "STAGING_INTEGRATION_TEST",
        "case_id": "CASE-001",
        "content_version": "case001_1120",
        "release_version": "v0.15.0",
        "release_checksum": gate.manifest_checksum(manifest),
        "approved_by": "TEST_ONLY",
        "approval_ref": "UNIT_TEST_ONLY",
    }


def test_development_unchanged(gate, manifest, monkeypatch):
    reader = Mock()

    monkeypatch.setattr(gate, "_read_approval", reader)

    gate.require_release_authorization(
        "development", manifest, "v0.15.0"
    )

    reader.assert_not_called()


def test_valid_staging_approval(
    gate, approval, manifest, monkeypatch
):
    monkeypatch.setattr(
        gate, "_read_approval",
        Mock(return_value=approval),
    )

    gate.require_release_authorization(
        "staging", manifest, "v0.15.0"
    )


def test_missing_approval(gate, manifest, monkeypatch):
    monkeypatch.setattr(
        gate, "_read_approval",
        Mock(side_effect=PermissionError("Missing approval")),
    )

    with pytest.raises(PermissionError):
        gate.require_release_authorization(
            "staging", manifest, "v0.15.0"
        )


@pytest.mark.parametrize(
    "environment",
    ["production", "test", ""],
)
def test_unsupported_environment(
    gate, manifest, environment
):
    with pytest.raises(PermissionError):
        gate.require_release_authorization(
            environment, manifest, "v0.15.0"
        )


@pytest.mark.parametrize(
    "field,value",
    [
        ("status", "PENDING"),
        ("scope", "LOCAL_INTEGRATION_TEST"),
        ("case_id", "CASE-999"),
        ("content_version", "invalid"),
        ("release_version", "v0.14.0"),
        ("release_checksum", "sha256:invalid"),
        ("approved_by", ""),
        ("approval_ref", ""),
    ],
)
def test_invalid_approval(
    gate, approval, manifest, field, value
):
    approval[field] = value

    with pytest.raises(PermissionError):
        gate.validate_approval(
            approval, manifest, "v0.15.0"
        )


def test_modified_manifest(gate, approval, manifest):
    manifest["approved_evidence"]["OTHER"] = {}

    with pytest.raises(PermissionError):
        gate.validate_approval(
            approval, manifest, "v0.15.0"
        )


def test_missing_field(gate, approval, manifest):
    del approval["approval_ref"]

    with pytest.raises(PermissionError):
        gate.validate_approval(
            approval, manifest, "v0.15.0"
        )


def test_unexpected_field(gate, approval, manifest):
    approval["bypass"] = True

    with pytest.raises(PermissionError):
        gate.validate_approval(
            approval, manifest, "v0.15.0"
        )


def test_gate_implementations_identical():
    fastapi_gate = Path(
        staging_release_approval.__file__
    )

    assert (
        fastapi_gate.read_text(encoding="utf-8")
        == DJANGO_GATE.read_text(encoding="utf-8")
    )


@pytest.mark.parametrize("approved", [False, True])
def test_release_loader_enforces_staging_approval(
    monkeypatch, manifest, approved
):
    from unittest.mock import MagicMock
    from crimescene.api import expanded_release_runtime as runtime

    monkeypatch.setattr(
        runtime.settings, "app_env", "staging"
    )

    response = Mock()
    response.content = b"{}"

    response.json.return_value = {
        "version": "v0.15.0",
        "checksum": staging_release_approval.manifest_checksum(
            manifest
        ),
        "manifest": manifest,
    }

    client = MagicMock()
    client.__enter__.return_value.get.return_value = response

    monkeypatch.setattr(
        runtime.httpx, "Client", Mock(return_value=client)
    )

    if approved:
        approval = {
            "status": "APPROVED",
            "scope": "STAGING_INTEGRATION_TEST",
            "case_id": "CASE-001",
            "content_version": "case001_1120",
            "release_version": "v0.15.0",
            "release_checksum": (
                staging_release_approval.manifest_checksum(manifest)
            ),
            "approved_by": "TEST_ONLY",
            "approval_ref": "UNIT_TEST_ONLY",
        }

        monkeypatch.setattr(
            staging_release_approval,
            "_read_approval",
            Mock(return_value=approval),
        )

        assert runtime.load_release_manifest(
            "test-token", "v0.15.0"
        ) == manifest

    else:
        monkeypatch.setattr(
            staging_release_approval,
            "_read_approval",
            Mock(side_effect=PermissionError("Missing approval")),
        )

        with pytest.raises(PermissionError):
            runtime.load_release_manifest(
                "test-token", "v0.15.0"
            )


@pytest.mark.parametrize("has_manifest", [False, True])
def test_chat_bootstrap_blocks_unapproved_staging(
    monkeypatch, manifest, tmp_path, has_manifest
):
    from crimescene.api import expanded_chat_bootstrap as runtime

    monkeypatch.setattr(
        runtime.settings, "app_env", "staging"
    )

    monkeypatch.setattr(
        staging_release_approval,
        "_read_approval",
        Mock(side_effect=PermissionError("Missing approval")),
    )

    qdrant = Mock()
    monkeypatch.setattr(runtime, "QdrantClient", qdrant)

    kwargs = {}

    if has_manifest:
        kwargs = {
            "release_manifest": manifest,
            "release_version": "v0.15.0",
        }

    with pytest.raises(PermissionError):
        with runtime.load_expanded_staging_resources(
            catalog_path=tmp_path / "catalog.json",
            dataset_root=tmp_path,
            **kwargs,
        ):
            pytest.fail("Unauthorized runtime activated")

    qdrant.assert_not_called()

@pytest.mark.parametrize(
    "size,allowed",
    [
        (65536, True),
        (69776, True),
        (131072, True),
        (131073, False),
    ],
)
def test_release_response_size_limit(monkeypatch, manifest, size, allowed):
    from unittest.mock import MagicMock

    from crimescene.api import expanded_release_runtime as runtime

    monkeypatch.setattr(runtime.settings, "app_env", "development")

    response = Mock()
    response.content = b" " * size
    response.json.return_value = {
        "version": "v0.18.0",
        "checksum": staging_release_approval.manifest_checksum(manifest),
        "manifest": manifest,
    }

    client = MagicMock()
    client.__enter__.return_value.get.return_value = response

    monkeypatch.setattr(
        runtime.httpx, "Client", Mock(return_value=client)
    )

    if allowed:
        assert runtime.load_release_manifest(
            "test-token", "v0.18.0"
        ) == manifest
    else:
        with pytest.raises(ValueError, match="Release response too large"):
            runtime.load_release_manifest("test-token", "v0.18.0")

        response.json.assert_not_called()
