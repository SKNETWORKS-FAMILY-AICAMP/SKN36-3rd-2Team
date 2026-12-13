"""Read-only protected ending media audit for Session Manager.

The command reports aggregate deployment facts and checksums, never image
bytes, scene text, tokens, or player sessions.  It can be run with:

    python -m crimescene.api.ending_media_audit

It does not open a database connection and does not mutate any service.
HTTP/CloudFront verification intentionally remains a separate check because
this process cannot prove an external cache response without a finished
session and an operator-supplied URL.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any

from .ending_image_service import (
    ENDING_IMAGES,
    ENDING_WEBP_CARDS,
    ENDING_WEBP_SCENES,
    MAX_ENDING_IMAGE_BYTES,
    get_image_directory,
    get_packaged_ending_directory,
)


_SHA256 = re.compile(r"^[0-9a-f]{64}$")


def _checksum(path: Path) -> str | None:
    digest = hashlib.sha256()
    try:
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
    except OSError:
        return None
    value = digest.hexdigest()
    return value if _SHA256.fullmatch(value) else None


def _file_record(
    path: Path,
    root: Path,
    *,
    expected_suffix: str,
) -> dict[str, Any]:
    """Return metadata without returning the absolute path or file content."""

    record: dict[str, Any] = {
        "present": False,
        "symlink": path.is_symlink(),
        "readable": False,
        "size": 0,
        "checksum": None,
        "safePath": False,
    }
    try:
        resolved = path.resolve(strict=True)
        record["present"] = resolved.is_file()
        record["readable"] = os.access(resolved, os.R_OK)
        size = resolved.stat().st_size
        safe_path = (
            record["present"]
            and resolved.is_relative_to(root)
            and resolved == path
            and not record["symlink"]
            and resolved.suffix.casefold() == expected_suffix
            and 0 < size <= MAX_ENDING_IMAGE_BYTES
        )
        record["size"] = size
        record["safePath"] = safe_path
        # Never hash a path that failed containment, symlink, type or size
        # validation. This keeps the audit from reading an unsafe file merely
        # to report its checksum.
        if safe_path:
            record["checksum"] = _checksum(resolved)
    except (OSError, RuntimeError, ValueError):
        pass
    return record


def _scan_directory(directory: Path) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for code, names in ENDING_IMAGES.items():
        result[code] = {
            "requiredCount": len(names),
            "files": {
                name: _file_record(
                    directory / name,
                    directory,
                    expected_suffix=".png",
                )
                for name in names
            },
        }
    return result


def audit_ending_media() -> dict[str, Any]:
    """Build a safe, read-only deployment summary."""

    private_directory = get_image_directory()
    packaged_directory = get_packaged_ending_directory()
    private = _scan_directory(private_directory)

    packaged_cards = {
        code: _file_record(
            packaged_directory / name,
            packaged_directory,
            expected_suffix=".webp",
        )
        for code, name in ENDING_WEBP_CARDS.items()
    }
    packaged_scenes = {
        code: _file_record(
            packaged_directory / name,
            packaged_directory,
            expected_suffix=".webp",
        )
        for code, name in ENDING_WEBP_SCENES.items()
    }

    processes = []
    proc = Path("/proc")
    if proc.is_dir():
        for candidate in proc.iterdir():
            if not candidate.name.isdigit():
                continue
            try:
                command = (candidate / "cmdline").read_bytes().replace(b"\0", b" ").decode("utf-8", "ignore")
            except OSError:
                continue
            if any(token in command.casefold() for token in ("uvicorn", "gunicorn", "expanded_main")):
                processes.append(candidate.name)

    nginx_paths = [
        Path("/etc/nginx/nginx.conf"),
        Path("/etc/nginx/conf.d"),
        Path("/etc/nginx/sites-enabled"),
    ]

    return {
        "applicationShaConfigured": any(
            bool(os.getenv(key)) for key in ("APP_SHA", "DEPLOY_SHA", "GIT_COMMIT")
        ),
        "mainProcessDetected": bool(processes),
        "configuredDirectory": bool(os.getenv("CRIMESCENE_ENDING_IMAGE_DIR")),
        "privateDirectoryPresent": private_directory.is_dir(),
        "packagedDirectoryPresent": packaged_directory.is_dir(),
        "privateImages": private,
        "packagedCards": packaged_cards,
        "packagedScenes": packaged_scenes,
        "nginxConfigDetected": any(path.exists() for path in nginx_paths),
        "cloudfrontCheck": "NOT_RUN_LOCAL_READ_ONLY",
        "httpSessionCheck": "SEPARATE_FINISHED_SESSION_CHECK_REQUIRED",
    }


def main() -> None:
    print(json.dumps(audit_ending_media(), ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
