"""Private image resolver for approved CASE-001 story events."""

import hashlib
import os
import re
from pathlib import Path

from crimescene.api.story_event_delivery_gate import StoryEventBinding

IMAGE_HEADERS = {
    "Cache-Control": "private, no-store",
    "X-Content-Type-Options": "nosniff",
}

MAX_IMAGE_BYTES = 10 * 1024**2

SUPPORTED_STORIES = frozenset({
    *(f"STORY_{number:03d}" for number in range(201, 226)),
    *(
        f"STORY_{100 + number:03d}"
        for number in range(1, 31)
        if number not in {7, 26, 30}
    ),
    "STORY_014",
    "STORY_016",
    "STORY_017",
    "STORY_018",
    "STORY_023",
    "STORY_024",
    "STORY_025",
    "STORY_028",
})


def read_verified_story_image(
    path: Path,
    binding: StoryEventBinding,
) -> bytes | None:
    try:
        with path.open("rb") as stream:
            data = stream.read(MAX_IMAGE_BYTES + 1)

        if not 0 < len(data) <= MAX_IMAGE_BYTES:
            return None

        expected = binding.image_sha256

        if expected is not None:
            if (
                not isinstance(expected, str)
                or not re.fullmatch(r"[a-f0-9]{64}", expected)
                or len(data) <= 12
                or data[:4] != b"RIFF"
                or data[8:12] != b"WEBP"
                or hashlib.sha256(data).hexdigest() != expected
            ):
                return None

        return data

    except (OSError, ValueError):
        return None


def resolve_story_event_image(
    binding: StoryEventBinding,
) -> Path | None:
    """Resolve files exclusively from trusted event bindings."""

    if not isinstance(binding, StoryEventBinding):
        return None

    if binding.source_story_id not in SUPPORTED_STORIES:
        return None

    if not re.fullmatch(
        r"EVT-CH0[0-4]-[0-9]{3}",
        binding.event_key,
    ):
        return None

    if binding.event_key[-3:] != binding.source_story_id[-3:]:
        return None

    from crimescene.scenario.chapter_interlude import interlude_scene_contract
    interlude = interlude_scene_contract(binding.source_story_id)
    if interlude is not None and (
        binding.event_key != interlude[1] or binding.chapter != interlude[2]
        or not isinstance(binding.image_sha256, str)
        or not re.fullmatch(r"[0-9a-f]{64}", binding.image_sha256)
    ):
        return None

    directory = Path(
        os.getenv(
            "CRIMESCENE_STORY_IMAGE_DIR",
            ".local/case001_story_images",
        )
    ).expanduser()

    if not directory.is_absolute():
        directory = Path(__file__).resolve().parents[3] / directory

    try:
        directory = directory.resolve()

        candidate = directory / f"{binding.event_key}.webp"
        resolved = candidate.resolve(strict=True)

        if (
            resolved != candidate
            or not resolved.is_relative_to(directory)
            or not resolved.is_file()
            or not 0 < resolved.stat().st_size <= MAX_IMAGE_BYTES
        ):
            return None

        if (
            binding.image_sha256 is not None
            and read_verified_story_image(resolved, binding) is None
        ):
            return None

        return resolved

    except (OSError, RuntimeError, ValueError):
        return None
