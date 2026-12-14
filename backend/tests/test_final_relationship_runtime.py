import hashlib
import json
from pathlib import Path

import pytest
from types import SimpleNamespace

from crimescene.api.final_relationship_runtime import (
    configure_final_relationships,
    project_final_relationships,
    validate_relationship_rows,
)
from crimescene.api.chapter_interlude_runtime import canonical_sha
from crimescene.scenario.schemas.game_state import GamePhase, GameState

from test_graph_search import make_state
from test_final_graph_publication import configure
from test_expanded_ending_http import runtime


EDGE_ID = "REL-1120-001"
SOURCE_HASH = "a" * 64

SNAPSHOT = {
    EDGE_ID: {
        "kind": "npc_relationship",
        "source_sha256": SOURCE_HASH,
        "source_id": "C01",
        "target_id": "C02",
        "incident_year": 2026,
    }
}

ROWS = [{
    "source_edge_id": EDGE_ID,
    "source_sha256": SOURCE_HASH,
    "label": "Test relationship",
    "confirmation_status": "VERIFIED_FACT",
}]


def ending_state(code):
    outcomes = {
        "NO_EVIDENCE": "FAILURE",
        "UNSOLVED": "FAILURE",
        "ESTIMATED": "ESTIMATED",
        "FULL": "SUCCESS",
        "DEEP": "SUCCESS",
    }

    return GameState.model_validate({
        **make_state().model_dump(),
        "content_version": "case001_1120",
        "phase": GamePhase.FINISHED,
        "ending_code": code,
        "outcome": outcomes[code],
        "deep_eligible": code == "DEEP",
    })


def test_valid_relationship_contract():
    edges = validate_relationship_rows(ROWS, SNAPSHOT)

    assert len(edges) == 1
    assert edges[0]["sourceId"] == "C01"
    assert edges[0]["targetId"] == "C02"
    assert edges[0]["evidenceIds"] == []


@pytest.mark.parametrize("change", [
    {"source_sha256": "b" * 64},
    {"source_edge_id": "REL-1120-999"},
    {"confirmation_status": "INVALID"},
    {"label": ""},
    {"label": "INTERNAL_DRAFT_NOT_PUBLISHED"},
    {"label": "E30"},
])
def test_invalid_contract_rejected(change):
    with pytest.raises(PermissionError):
        validate_relationship_rows(
            [{**ROWS[0], **change}],
            SNAPSHOT,
        )


def test_duplicate_pair_rejected():
    with pytest.raises(PermissionError):
        validate_relationship_rows(
            ROWS + ROWS,
            SNAPSHOT,
        )


@pytest.mark.parametrize("code", [
    "NO_EVIDENCE",
    "UNSOLVED",
    "ESTIMATED",
    "FULL",
    "DEEP",
])
def test_ending_access_gate(code):
    edges = validate_relationship_rows(ROWS, SNAPSHOT)

    result = project_final_relationships(
        ending_state(code),
        edges,
        {"C01", "C02"},
    )

    assert len(result) == (1 if code == "DEEP" else 0)


def test_investigation_never_exposes_final_edges():
    state = make_state().model_copy(update={
        "content_version": "case001_1120",
        "phase": GamePhase.INVESTIGATION,
    })

    assert project_final_relationships(
        state,
        validate_relationship_rows(ROWS, SNAPSHOT),
        {"C01", "C02"},
    ) == ()


def test_locked_endpoint_is_excluded():
    assert project_final_relationships(
        ending_state("DEEP"),
        validate_relationship_rows(ROWS, SNAPSHOT),
        {"C01"},
    ) == ()


def test_disabled_without_explicit_approval(monkeypatch, tmp_path):
    monkeypatch.delenv(
        "CRIMESCENE_FINAL_RELATIONSHIP_APPROVAL_SHA256",
        raising=False,
    )

    app = SimpleNamespace(state=SimpleNamespace())

    assert configure_final_relationships(
        app=app,
        manifest={},
        release_version="v0.24.0",
        release_root=tmp_path,
        catalog_path=tmp_path / "catalog.json",
    ) == 0

    assert app.state.final_relationship_edges == ()


@pytest.mark.parametrize("tamper", [
    None,
    "checksum",
    "release",
    "manifest",
])
def test_release_bound_approval(monkeypatch, tmp_path, tamper):
    manifest = {
        "case_id": "CASE-001",
        "content_version": "case001_1120",
    }

    approval = {
        "case_id": "CASE-001",
        "content_version": "case001_1120",
        "base_release_version": "v0.24.0",
        "base_manifest_sha256": canonical_sha(manifest),
        "approval_ref": "TEST-APPROVAL",
        "relationships": ROWS,
    }

    if tamper == "release":
        approval["base_release_version"] = "v0.23.0"

    if tamper == "manifest":
        approval["base_manifest_sha256"] = "f" * 64

    raw = json.dumps(approval).encode("utf-8")

    path = tmp_path / "final_relationship_approval.json"
    path.write_bytes(raw)

    catalog = tmp_path / "catalog.json"
    catalog.write_text("{}", encoding="utf-8")

    digest = hashlib.sha256(raw).hexdigest()

    if tamper == "checksum":
        digest = "0" * 64

    monkeypatch.setenv(
        "CRIMESCENE_FINAL_RELATIONSHIP_APPROVAL_SHA256",
        digest,
    )

    monkeypatch.setattr(
        "crimescene.api.final_relationship_runtime.build_snapshot",
        lambda _: ({}, SNAPSHOT),
    )

    app = SimpleNamespace(state=SimpleNamespace())

    kwargs = {
        "app": app,
        "manifest": manifest,
        "release_version": "v0.24.0",
        "release_root": tmp_path,
        "catalog_path": catalog,
    }

    if tamper:
        with pytest.raises(PermissionError):
            configure_final_relationships(**kwargs)

        assert app.state.final_relationship_edges == ()
    else:
        assert configure_final_relationships(**kwargs) == 1


@pytest.mark.parametrize("code", [
    "NO_EVIDENCE",
    "UNSOLVED",
    "ESTIMATED",
    "FULL",
    "DEEP",
])
def test_final_relationship_api(runtime, code):
    app, client, repo, sid = configure(runtime)

    app.state.final_relationship_edges = (
        validate_relationship_rows(ROWS, SNAPSHOT)
    )

    before = repo.load_state(sid)
    ending = ending_state(code)

    updated = GameState.model_validate({
        **before.model_dump(),
        "phase": ending.phase,
        "ending_code": ending.ending_code,
        "outcome": ending.outcome,
        "deep_eligible": ending.deep_eligible,
        "revision": before.revision + 1,
    })

    repo.commit_state(
        expected_state=before,
        updated_state=updated,
    )

    response = client.get(
        f"/api/games/{sid}/relationships"
    )

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "private, no-store"

    edges = response.json()["edges"]

    final_edges = [
        edge for edge in edges
        if edge["id"].startswith("final_")
    ]

    assert len(final_edges) == (1 if code == "DEEP" else 0)

    # Existing public relationships remain available.
    assert any(edge["id"] == "REL-001" for edge in edges)

    # Read-only archive request must never mutate state.
    assert repo.load_state(sid) == updated
