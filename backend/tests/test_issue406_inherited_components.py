import copy
import json
from pathlib import Path

import pytest

from crimescene.api.expanded_chapter_runtime import (
    resolve_component_release_version,
)


@pytest.mark.parametrize(
    "version",
    ["v0.15.0", "v0.16.0", "v0.17.0", "v0.19.0", "v0.20.0"],
)
def test_existing_versions_unchanged(version):
    assert resolve_component_release_version({}, version) == version


def test_unapproved_v021_manifest_rejected():
    with pytest.raises(PermissionError):
        resolve_component_release_version({}, "v0.21.0")


@pytest.fixture
def actual_manifest():
    path = (
        Path(__file__).resolve().parents[2]
        / ".local/issue406-v0.21.0-candidate/manifest.json"
    )

    if not path.is_file():
        pytest.skip("Private manifest unavailable")

    return json.loads(path.read_text(encoding="utf-8-sig"))


def test_actual_component_inheritance(actual_manifest):
    assert resolve_component_release_version(
        actual_manifest, "v0.21.0"
    ) == "v0.20.0"


@pytest.mark.parametrize(
    "key",
    ["approved_fund_gap_puzzle", "approved_truth"],
)
def test_modified_component_rejected(actual_manifest, key):
    modified = copy.deepcopy(actual_manifest)
    modified[key]["release_version"] = "v0.21.0"

    with pytest.raises(PermissionError):
        resolve_component_release_version(modified, "v0.21.0")
