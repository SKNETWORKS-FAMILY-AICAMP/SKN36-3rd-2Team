"""Environment-bound authorization for staging content."""

import hashlib
import json
import stat
from pathlib import Path


APPROVAL_PATH = Path(
    "/var/lib/case001/private/staging-approval.json"
)

REQUIRED_FIELDS = {
    "status",
    "scope",
    "case_id",
    "content_version",
    "release_version",
    "release_checksum",
    "approved_by",
    "approval_ref",
}


def manifest_checksum(manifest):
    raw = json.dumps(
        manifest,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")

    return "sha256:" + hashlib.sha256(raw).hexdigest()


def _unique_object(pairs):
    result = {}

    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate approval field")

        result[key] = value

    return result


def _read_approval():
    try:
        parent = APPROVAL_PATH.parent.lstat()
        metadata = APPROVAL_PATH.lstat()

        if (
            not stat.S_ISDIR(parent.st_mode)
            or parent.st_uid != 0
            or stat.S_IMODE(parent.st_mode) != 0o750
            or not stat.S_ISREG(metadata.st_mode)
            or metadata.st_uid != 0
            or stat.S_IMODE(metadata.st_mode) != 0o640
        ):
            raise PermissionError("Unsafe approval permissions")

        with APPROVAL_PATH.open("rb") as file:
            raw = file.read(4097)

        if len(raw) > 4096:
            raise PermissionError("Approval document too large")

        return json.loads(
            raw,
            object_pairs_hook=_unique_object,
        )

    except (OSError, ValueError) as exc:
        raise PermissionError(
            "Staging approval unavailable"
        ) from exc


def validate_approval(approval, manifest, release_version):
    if not isinstance(manifest, dict):
        raise PermissionError("Release manifest required")

    if (
        manifest.get("case_id") != "CASE-001"
        or manifest.get("content_version") != "case001_1120"
        or manifest.get("scope") != "LOCAL_INTEGRATION_TEST"
    ):
        raise PermissionError("Invalid source release")

    if (
        not isinstance(approval, dict)
        or set(approval) != REQUIRED_FIELDS
    ):
        raise PermissionError("Invalid approval contract")

    expected = {
        "status": "APPROVED",
        "scope": "STAGING_INTEGRATION_TEST",
        "case_id": "CASE-001",
        "content_version": "case001_1120",
        "release_version": release_version,
        "release_checksum": manifest_checksum(manifest),
    }

    if not isinstance(release_version, str) or not release_version:
        raise PermissionError("Release version required")

    for key, value in expected.items():
        if approval[key] != value:
            raise PermissionError("Staging approval mismatch")

    for key in ("approved_by", "approval_ref"):
        value = approval[key]

        if (
            not isinstance(value, str)
            or not value.strip()
            or len(value) > 256
        ):
            raise PermissionError("Approval provenance required")


def require_release_authorization(
    environment,
    manifest,
    release_version,
):
    environment = environment.strip().lower()

    if environment == "development":
        return

    if environment != "staging":
        raise PermissionError("Unsupported release environment")

    approval = _read_approval()

    validate_approval(
        approval,
        manifest,
        release_version,
    )
