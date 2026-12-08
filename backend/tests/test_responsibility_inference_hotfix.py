import csv
import hashlib
from types import SimpleNamespace

import pytest

from crimescene.api import responsibility_inference_runtime as runtime
from crimescene.scenario.investigation_progress import submit_inference
from crimescene.scenario.schemas.game_state import GameState, GamePhase, EvidenceState


@pytest.fixture
def contract(tmp_path):
    row = {"from_evidence": "E14", "to_evidence": "E17",
           "relationship": "responsibility_2016", "resulting_inference": runtime.INFERENCE_ID,
           "unlock_event": "STORY_030", "needs_canon_approval": "YES",
           "presentation_mode": "복수(2개)", "note": "test"}
    path = tmp_path / "07_EVIDENCE_LINKS.csv"
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(row))
        writer.writeheader()
        writer.writerow(row)
    manifest = {"case_id": "CASE-001", "content_version": "case001_1120",
                "scope": "LOCAL_INTEGRATION_TEST", "approved_evidence": {"E14": {}, "E17": {}},
                "approved_progression": {"source_hashes": {path.name: hashlib.sha256(path.read_bytes()).hexdigest()}}}
    expected, rule = runtime.responsibility_contract(manifest, tmp_path, "v0.22.0")
    approval = {**expected, "approved_by": "test reviewer", "approval_ref": "test approval"}
    return manifest, tmp_path, expected, rule, approval


def make_state(chapter="CH04", ids=("E14", "E17")):
    return GameState(case_id="CASE-001", session_id="responsibility-test",
        content_version="case001_1120", phase=GamePhase.INVESTIGATION,
        current_chapter=chapter, unlocked_chapters=["CH00", "CH01", "CH02", "CH03", "CH04"],
        unlocked_characters=["C08"], evidence={eid: EvidenceState(stage="found") for eid in ids},
        flags=[], presented={}, attempts_left=3, score=0, outcome=None,
        deep_eligible=False, revision=10, disclosed_cards=[], document_grants=[])


def test_missing_approval_keeps_existing_progression(contract, monkeypatch):
    manifest, source, _, _, _ = contract
    app = SimpleNamespace(state=SimpleNamespace(approved_inference_rules=()))
    monkeypatch.setattr(runtime, "_read_approval", lambda _: None)
    assert not runtime.configure_responsibility_inference(app=app, manifest=manifest,
        source_dir=source, release_version="v0.22.0")
    assert app.state.approved_inference_rules == ()


def test_approved_rule_requires_actual_submission_and_is_idempotent(contract, monkeypatch):
    manifest, source, _, rule, approval = contract
    app = SimpleNamespace(state=SimpleNamespace(approved_inference_rules=()))
    monkeypatch.setattr(runtime, "_read_approval", lambda _: approval)
    assert runtime.configure_responsibility_inference(app=app, manifest=manifest,
        source_dir=source, release_version="v0.22.0")
    assert app.state.approved_inference_rules == (rule,)
    before = make_state()
    assert runtime.INFERENCE_ID not in before.flags
    first = submit_inference(before, evidence_ids=runtime.EVIDENCE_IDS, rules=(rule,))
    assert first.created and first.accepted
    assert first.state.revision == before.revision + 1
    assert runtime.INFERENCE_ID in first.state.flags
    assert "consent_and_safety_verified" not in first.state.flags
    assert "E30" not in first.state.evidence
    again = submit_inference(first.state, evidence_ids=runtime.EVIDENCE_IDS, rules=(rule,))
    assert again.accepted and not again.created and again.state == first.state


@pytest.mark.parametrize("field,value", [("release_version", "v0.0.0"), ("release_checksum", "bad"),
    ("source_row_sha256", "bad"), ("chapter", "CH02"), ("approved_by", ""),
    ("evidence_ids", ["E14", "E18"])])
def test_approval_mismatch_denied(contract, field, value):
    _, _, expected, _, approval = contract
    with pytest.raises(PermissionError):
        runtime.validate_responsibility_approval({**approval, field: value}, expected)


def test_wrong_chapter_and_wrong_pair_do_not_grant(contract):
    _, _, _, rule, _ = contract
    state = make_state("CH02")
    assert not submit_inference(state, evidence_ids=runtime.EVIDENCE_IDS, rules=(rule,)).accepted
    state = make_state(ids=("E14", "E17", "E18"))
    assert not submit_inference(state, evidence_ids=frozenset({"E14", "E18"}), rules=(rule,)).accepted
    with pytest.raises(PermissionError):
        submit_inference(make_state(ids=("E14",)), evidence_ids=runtime.EVIDENCE_IDS, rules=(rule,))


def test_tampered_source_rejected(contract):
    manifest, source, _, _, _ = contract
    with (source / "07_EVIDENCE_LINKS.csv").open("a", encoding="utf-8") as f:
        f.write("tampered")
    with pytest.raises(PermissionError):
        runtime.responsibility_contract(manifest, source, "v0.22.0")


def test_deep_classification_still_requires_other_gates(contract):
    from crimescene.scenario.expanded_ending import resolve_correct_ending, FINAL_FLAG
    _, _, _, rule, _ = contract
    base = make_state(ids=("E14", "E16", "E17", "E18", "E30"))
    state = GameState.model_validate({**base.model_dump(), "flags": [FINAL_FLAG,
        "consent_and_safety_verified", "INF_2016_FORCED_DEPARTURE"]})
    assert resolve_correct_ending(state) == "FULL"
    result = submit_inference(state, evidence_ids=runtime.EVIDENCE_IDS, rules=(rule,))
    assert resolve_correct_ending(result.state) == "DEEP"
