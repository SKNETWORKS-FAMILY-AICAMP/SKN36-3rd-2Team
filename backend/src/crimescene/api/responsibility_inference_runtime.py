"""Explicit, release-bound canon approval for the responsibility inference."""
import csv
import hashlib
import json
import logging
import stat
from pathlib import Path

from crimescene.api.staging_release_approval import manifest_checksum
from crimescene.scenario.investigation_progress import InferenceRule

APPROVAL_PATH = Path("/var/lib/case001/private/responsibility-inference-approval.json")
INFERENCE_ID = "INF_RESPONSIBILITY_2016"
CHAPTER = "CH04"
EVIDENCE_IDS = frozenset({"E14", "E17"})
LOGGER = logging.getLogger(__name__)


def digest(row):
    return hashlib.sha256(json.dumps(row, sort_keys=True, ensure_ascii=False,
        separators=(",", ":")).encode("utf-8")).hexdigest()


def responsibility_contract(manifest, source_dir, release_version):
    if (manifest.get("case_id") != "CASE-001" or
        manifest.get("content_version") != "case001_1120" or
        manifest.get("scope") != "LOCAL_INTEGRATION_TEST"):
        raise PermissionError("Invalid responsibility base release")
    if not EVIDENCE_IDS.issubset(manifest["approved_evidence"]):
        raise PermissionError("Responsibility evidence not published")
    path = Path(source_dir) / "07_EVIDENCE_LINKS.csv"
    raw = path.read_bytes()
    expected = manifest["approved_progression"]["source_hashes"][path.name]
    if hashlib.sha256(raw).hexdigest() != expected:
        raise PermissionError("Responsibility source hash mismatch")
    import io
    rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline="")))
    matches = [(i, row) for i, row in enumerate(rows, 1)
               if row.get("resulting_inference") == INFERENCE_ID]
    if len(matches) != 1:
        raise PermissionError("Responsibility source row mismatch")
    index, row = matches[0]
    fields = {"from_evidence": "E14", "to_evidence": "E17",
              "relationship": "responsibility_2016", "unlock_event": "STORY_030",
              "needs_canon_approval": "YES", "presentation_mode": "복수(2개)"}
    if any(row.get(key) != value for key, value in fields.items()):
        raise PermissionError("Responsibility source contract mismatch")
    expected_approval = {
        "status": "APPROVED", "scope": "RESPONSIBILITY_INFERENCE_ONLY",
        "case_id": "CASE-001", "content_version": "case001_1120",
        "release_version": release_version,
        "release_checksum": manifest_checksum(manifest),
        "source_row_sha256": digest(row), "inference_id": INFERENCE_ID,
        "chapter": CHAPTER, "evidence_ids": sorted(EVIDENCE_IDS),
    }
    rule = InferenceRule(rule_id=f"LINK-{index:03d}", inference_id=INFERENCE_ID,
                         chapter=CHAPTER, evidence_ids=EVIDENCE_IDS)
    return expected_approval, rule


def validate_responsibility_approval(approval, expected):
    if not isinstance(approval, dict) or set(approval) != set(expected) | {"approved_by", "approval_ref"}:
        raise PermissionError("Invalid responsibility approval fields")
    if any(approval[key] != value for key, value in expected.items()):
        raise PermissionError("Responsibility approval mismatch")
    for key in ("approved_by", "approval_ref"):
        value = approval[key]
        if not isinstance(value, str) or not value.strip() or len(value) > 256:
            raise PermissionError("Responsibility approval provenance missing")


def _unique(pairs):
    data = {}
    for key, value in pairs:
        if key in data:
            raise ValueError("Duplicate approval field")
        data[key] = value
    return data


def _read_approval(path):
    try:
        meta = path.lstat()
    except FileNotFoundError:
        return None
    parent = path.parent.lstat()
    if (not stat.S_ISDIR(parent.st_mode) or parent.st_uid != 0 or
        stat.S_IMODE(parent.st_mode) != 0o750 or
        not stat.S_ISREG(meta.st_mode) or meta.st_uid != 0 or
        stat.S_IMODE(meta.st_mode) != 0o640):
        raise PermissionError("Unsafe responsibility approval permissions")
    with path.open("rb") as stream:
        raw = stream.read(4097)
    if len(raw) > 4096:
        raise PermissionError("Responsibility approval too large")
    return json.loads(raw, object_pairs_hook=_unique)


def configure_responsibility_inference(*, app, manifest, source_dir, release_version,
                                       approval_path=APPROVAL_PATH):
    # Base approved progression remains byte-for-byte unchanged. Missing review
    # must not disable the rest of the approved game.
    try:
        approval = _read_approval(Path(approval_path))
        if approval is None:
            LOGGER.warning("RESPONSIBILITY_INFERENCE: NOT_APPROVED")
            return False
        expected, rule = responsibility_contract(manifest, source_dir, release_version)
        validate_responsibility_approval(approval, expected)
        rules = app.state.approved_inference_rules
        if not isinstance(rules, tuple) or any(
            not isinstance(r, InferenceRule) or r.rule_id == rule.rule_id
            or r.inference_id == rule.inference_id for r in rules
        ):
            raise PermissionError("Duplicate or invalid responsibility inference")
    except (OSError, ValueError, TypeError, KeyError, PermissionError) as exc:
        # Fail closed on the optional route, not on unrelated game content.
        LOGGER.error("RESPONSIBILITY_INFERENCE: APPROVAL_REJECTED type=%s", type(exc).__name__)
        return False
    app.state.approved_inference_rules = (*rules, rule)
    LOGGER.warning("RESPONSIBILITY_INFERENCE: APPROVED chapter=%s", CHAPTER)
    return True
