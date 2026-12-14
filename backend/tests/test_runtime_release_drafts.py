import csv
import hashlib
import json

import pytest

from crimescene.api.runtime_release_drafts import prepare_runtime_drafts


def test_runtime_drafts_are_pending_and_do_not_overwrite_inputs(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    links = source / "07_EVIDENCE_LINKS.csv"
    fields = {
        "from_evidence": "E14",
        "to_evidence": "E17",
        "relationship": "responsibility_2016",
        "unlock_event": "STORY_030",
        "needs_canon_approval": "YES",
        "presentation_mode": "복수(2개)",
        "resulting_inference": "INF_RESPONSIBILITY_2016",
    }
    with links.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(fields))
        writer.writeheader()
        writer.writerow(fields)

    manifest = {
        "case_id": "CASE-001",
        "content_version": "case001_1120",
        "scope": "LOCAL_INTEGRATION_TEST",
        "approved_evidence": {"E14": {}, "E17": {}},
        "approved_progression": {
            "source_hashes": {
                links.name: hashlib.sha256(links.read_bytes()).hexdigest()
            }
        },
    }
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    staging = tmp_path / "staging-approval.json"
    staging_data = {
        "status": "APPROVED",
        "scope": "STAGING_INTEGRATION_TEST",
        "case_id": "CASE-001",
        "content_version": "case001_1120",
        "release_version": "v0.23.0",
        "release_checksum": "sha256:" + "1" * 64,
        "approved_by": "old-reviewer",
        "approval_ref": "old-ref",
    }
    staging.write_text(json.dumps(staging_data), encoding="utf-8")

    responsibility = tmp_path / "responsibility.json"
    responsibility.write_text("{}", encoding="utf-8")

    release_root = tmp_path / "release"
    release_root.mkdir()
    interlude = release_root / "chapter_interlude_approval.json"
    interlude_data = {
        "case_id": "CASE-001",
        "content_version": "case001_1120",
        "base_release_version": "v0.23.0",
        "base_manifest_sha256": "2" * 64,
        "approval_ref": "old-interlude",
        "scenes": {"INTERLUDE_01": {"payload_sha256": "3" * 64}},
    }
    interlude.write_text(json.dumps(interlude_data), encoding="utf-8")

    output = tmp_path / "drafts"
    paths = prepare_runtime_drafts(
        manifest=manifest,
        release_version="v0.24.0",
        source_dir=source,
        release_root=release_root,
        staging_approval=staging,
        responsibility_approval=responsibility,
        interlude_approval=interlude,
        output_dir=output,
    )

    assert set(paths) == {"staging", "responsibility", "interlude"}
    assert json.loads(staging.read_text()) == staging_data
    assert json.loads(interlude.read_text()) == interlude_data
    assert json.loads(paths["staging"].read_text())["status"] == "PENDING_REVIEW"
    assert json.loads(paths["responsibility"].read_text())["status"] == "PENDING_REVIEW"
    assert json.loads(paths["interlude"].read_text())["approval_ref"] == ""
    assert json.loads(paths["interlude"].read_text())["status"] == "PENDING_REVIEW"


@pytest.mark.parametrize("field,value", [
    ("candidate_only", False),
    ("candidate_release_version", "v0.24.0"),
    ("candidate_manifest_sha256", "f" * 64),
])
def test_drafts_reject_candidate_fields(tmp_path, field, value):
    with pytest.raises(PermissionError, match="Candidate"):
        prepare_runtime_drafts(manifest={field: value}, release_version="v0.24.0",
            source_dir=tmp_path, release_root=tmp_path, staging_approval=tmp_path,
            responsibility_approval=tmp_path, interlude_approval=tmp_path,
            output_dir=tmp_path / "drafts")
    assert not (tmp_path / "drafts").exists()
