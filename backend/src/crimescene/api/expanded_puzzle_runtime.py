"""Load fund-gap puzzle only from an approved release."""

import hashlib
import hmac
import json
import re
from dataclasses import dataclass

from pathlib import Path

from crimescene.scenario.fund_gap_puzzle import (
    FundGapPuzzle,
)



from crimescene.api.expanded_chapter_runtime import (
    resolve_component_release_version,
)

MAX_PUZZLE_BYTES = 128 * 1024


@dataclass(frozen=True)
class ApprovedPuzzleBinding:
    """Bind the verified immutable puzzle to its approving content release."""

    puzzle: FundGapPuzzle
    component_version: str
    release_version: str


def reject_duplicate_keys(pairs):

    result = {}

    for key, value in pairs:

        if key in result:
            raise ValueError("Duplicate puzzle field")

        result[key] = value

    return result


def configure_expanded_puzzle(
    *,
    app,
    manifest,
    release_version,
    puzzle_path: Path,
) -> bool:

    for name in ("fund_gap_puzzle", "fund_gap_puzzle_binding"):
        if hasattr(app.state, name):
            delattr(app.state, name)

    if (
        manifest.get("case_id") != "CASE-001"
        or manifest.get("content_version") != "case001_1120"
        or manifest.get("scope") != "LOCAL_INTEGRATION_TEST"
    ):
        raise PermissionError("Invalid puzzle release")

    component_version = resolve_component_release_version(manifest, release_version)

    if "approved_fund_gap_puzzle" not in manifest:

        print("FUND GAP PUZZLE: NOT APPROVED")

        return False

    approval = manifest["approved_fund_gap_puzzle"]

    if (
        not isinstance(approval, dict)
        or set(approval) != {
            "status",
            "content_version",
            "release_version",
            "scene_id",
            "sha256",
        }
        or approval["status"] != "APPROVED"
        or approval["content_version"] != "case001_1120"
        or approval["release_version"] != component_version
        or approval["scene_id"] != "SC-0202"
        or not isinstance(approval["sha256"], str)
        or re.fullmatch(
            r"sha256:[0-9a-f]{64}",
            approval["sha256"],
        ) is None
    ):
        raise PermissionError("Invalid puzzle approval")

    approved = manifest.get("approved_evidence")

    if (
        not isinstance(approved, dict)
        or not {"E12", "E13", "E17"}.issubset(approved)
    ):
        raise PermissionError("Puzzle evidence not approved")

    if (
        puzzle_path.is_symlink()
        or not puzzle_path.is_file()
    ):
        raise PermissionError("Puzzle file unavailable")

    with puzzle_path.open("rb") as file:

        raw = file.read(MAX_PUZZLE_BYTES + 1)

    if len(raw) > MAX_PUZZLE_BYTES:
        raise ValueError("Puzzle file too large")

    digest = "sha256:" + hashlib.sha256(raw).hexdigest()

    if not hmac.compare_digest(
        digest,
        approval["sha256"],
    ):
        raise PermissionError("Puzzle checksum mismatch")

    try:

        text = raw.decode("utf-8-sig")

        json.loads(
            text,
            object_pairs_hook=reject_duplicate_keys,
        )

        puzzle = FundGapPuzzle.model_validate_json(text)

    except (ValueError, TypeError, UnicodeError):

        raise ValueError(
            "Invalid private puzzle data"
        ) from None

    if puzzle.release_version != component_version:
        raise PermissionError("Puzzle version mismatch")

    app.state.fund_gap_puzzle = puzzle
    app.state.fund_gap_puzzle_binding = ApprovedPuzzleBinding(
        puzzle=puzzle,
        component_version=component_version,
        release_version=release_version,
    )

    print("FUND GAP PUZZLE: VERIFIED")

    return True
