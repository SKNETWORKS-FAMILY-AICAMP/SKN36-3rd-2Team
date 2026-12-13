"""Prepare unapproved v0.24 runtime approval drafts.

The command reads existing approval files and verified source contracts, then
writes separate ``PENDING_REVIEW`` files.  It never edits an existing approval
or changes a Django/AWS approval record.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import shutil
from pathlib import Path

from crimescene.api.responsibility_inference_runtime import (
    responsibility_contract,
)
from crimescene.api.staging_release_approval import manifest_checksum
from crimescene.api.staging_release_approval import REQUIRED_FIELDS


CANDIDATE_MANIFEST_SHA256 = (
    "sha256:5af78b00e658beadb4721b168c53d5d7c85bdb312f3da2017f4395ae031f7845"
)


def _read_json(path: Path, *, max_bytes=128 * 1024):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Invalid approval input: {path}")
    raw = path.read_bytes()
    if len(raw) > max_bytes:
        raise ValueError("Approval input too large")
    return json.loads(raw.decode("utf-8-sig"))


def _write_new(path: Path, value):
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    flags |= getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(path, flags, 0o600)
    with os.fdopen(fd, "wb") as stream:
        if os.name == "posix":
            os.fchmod(stream.fileno(), 0o600)
        stream.write(json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8") + b"\n")
        stream.flush()
        os.fsync(stream.fileno())


def prepare_runtime_drafts(
    *,
    manifest,
    release_version,
    source_dir,
    release_root,
    staging_approval,
    responsibility_approval,
    interlude_approval,
    output_dir,
):
    if not isinstance(manifest, dict) or {"candidate_only", "candidate_release_version", "candidate_manifest_sha256"}.intersection(manifest):
        raise PermissionError("Candidate or invalid manifest cannot be loaded")

    if release_version != "v0.24.0":
        raise ValueError("Only v0.24.0 drafts are supported")
    checksum = manifest_checksum(manifest)
    if checksum == CANDIDATE_MANIFEST_SHA256:
        raise PermissionError("Candidate checksum cannot bind runtime drafts")

    if not Path(release_root).is_dir():
        raise ValueError("Invalid release root")
    existing_staging = _read_json(Path(staging_approval))
    if (
        not isinstance(existing_staging, dict)
        or set(existing_staging) != REQUIRED_FIELDS
    ):
        raise ValueError("Invalid staging approval")
    staging = {
        "status": "PENDING_REVIEW",
        "scope": "STAGING_INTEGRATION_TEST",
        "case_id": "CASE-001",
        "content_version": "case001_1120",
        "release_version": release_version,
        "release_checksum": checksum,
        "approved_by": "",
        "approval_ref": "",
    }

    expected, _ = responsibility_contract(
        manifest,
        source_dir,
        release_version,
    )
    existing_responsibility = _read_json(Path(responsibility_approval))
    if not isinstance(existing_responsibility, dict):
        raise ValueError("Invalid responsibility approval")
    responsibility = copy.deepcopy(expected)
    responsibility.update({
        "status": "PENDING_REVIEW",
        "approved_by": "",
        "approval_ref": "",
    })

    existing_interlude = _read_json(Path(interlude_approval))
    if (
        not isinstance(existing_interlude, dict)
        or not isinstance(existing_interlude.get("scenes"), dict)
    ):
        raise ValueError("Invalid chapter interlude approval")
    interlude = copy.deepcopy(existing_interlude)
    interlude.update({
        "status": "PENDING_REVIEW",
        "base_release_version": release_version,
        "base_manifest_sha256": hashlib.sha256(
            json.dumps(
                manifest,
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest(),
        "approval_ref": "",
    })

    output = Path(output_dir)
    paths = {
        "staging": output / "staging-approval.v0.24.0.draft.json",
        "responsibility": output / (
            "responsibility-inference-approval.v0.24.0.draft.json"
        ),
        "interlude": output / "chapter_interlude_approval.v0.24.0.draft.json",
    }
    if output.parent.resolve(strict=True) != output.parent.absolute():
        raise PermissionError("Unsafe draft output parent")
    output.mkdir(mode=0o700, exist_ok=False)
    try:
        if os.name == "posix":
            output.chmod(0o700)
        _write_new(paths["staging"], staging)
        _write_new(paths["responsibility"], responsibility)
        _write_new(paths["interlude"], interlude)
    except Exception:
        shutil.rmtree(output)
        raise
    return paths


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--release-version", default="v0.24.0")
    parser.add_argument("--source-dir", type=Path, required=True)
    parser.add_argument("--release-root", type=Path, required=True)
    parser.add_argument("--staging-approval", type=Path, required=True)
    parser.add_argument("--responsibility-approval", type=Path, required=True)
    parser.add_argument("--interlude-approval", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args(argv)

    manifest = _read_json(args.manifest)
    paths = prepare_runtime_drafts(
        manifest=manifest,
        release_version=args.release_version,
        source_dir=args.source_dir,
        release_root=args.release_root,
        staging_approval=args.staging_approval,
        responsibility_approval=args.responsibility_approval,
        interlude_approval=args.interlude_approval,
        output_dir=args.output_dir,
    )
    print(json.dumps({key: str(value) for key, value in paths.items()}, indent=2))


if __name__ == "__main__":
    main()
