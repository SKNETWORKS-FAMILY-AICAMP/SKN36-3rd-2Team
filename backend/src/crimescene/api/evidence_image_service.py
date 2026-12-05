"""Shared private evidence image resolver."""

import os
import re
from pathlib import Path

BLOCKED_EVIDENCE_IMAGES = frozenset({"E07", "E26", "E30"})

IMAGE_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}


def resolve_evidence_image(
    evidence_id: str,
    *,
    thumbnail: bool = False,
) -> tuple[Path, str] | None:
    if not re.fullmatch(r"E(?:0[1-9]|[12][0-9]|30)", evidence_id):
        return None

    if evidence_id in BLOCKED_EVIDENCE_IMAGES:
        return None

    directory = Path(
        os.getenv(
            "CRIMESCENE_EVIDENCE_IMAGE_DIR",
            ".local/case001_photos",
        )
    ).expanduser()

    if not directory.is_absolute():
        directory = Path(__file__).resolve().parents[3] / directory

    try:
        directory = directory.resolve()
    except (OSError, RuntimeError):
        return None

    stems = (
        (f"{evidence_id}_thumb", evidence_id)
        if thumbnail
        else (evidence_id,)
    )

    for stem in stems:
        for extension, media_type in IMAGE_TYPES.items():
            try:
                path = (directory / f"{stem}{extension}").resolve()

                if not path.is_relative_to(directory):
                    continue

                if path.is_file():
                    return path, media_type
            except (OSError, RuntimeError):
                continue

    return None


def has_private_evidence_image(evidence_id: str) -> bool:
    return resolve_evidence_image(evidence_id) is not None
