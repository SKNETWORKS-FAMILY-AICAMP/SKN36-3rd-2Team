import sqlite3

import httpx
import pytest
from fastapi.testclient import TestClient

from crimescene.scenario.schemas.game_state import GameState
from crimescene.trigger.atomic_dialogue import SQLiteCase001Repository

from test_expanded_ending_http import runtime
from test_final_expanded_evidence_available import make_policy
from test_final_npc_acquisition_events import acquisition_runtime
from test_issue120_evidence_gate_api import connect_django


@pytest.fixture
def timeline_runtime(runtime):
    app, client, repo, sid, rules = runtime

    app.state.approved_acquisition_routes = {
        eid: make_policy(eid)
        for eid in ("E11", "E12", "E13")
    }

    before = repo.load_state(sid)

    updated = GameState.model_validate({
        **before.model_dump(),
        "current_chapter": "CH01",
        "unlocked_chapters": ["CH00", "CH01"],
        "revision": before.revision + 1,
    })

    repo.commit_state(
        expected_state=before,
        updated_state=updated,
    )

    return runtime


def acquire(runtime, *ids):
    _, _, repo, sid, rules = runtime

    before = repo.load_state(sid)

    evidence = {
        eid: item.model_dump()
        for eid, item in before.evidence.items()
    }

    for eid in ids:
        evidence[eid] = {"stage": "found"}

    updated = GameState.model_validate({
        **before.model_dump(),
        "evidence": evidence,
        "score": sum(rules[eid].score for eid in evidence),
        "revision": before.revision + 1,
    })

    return repo.commit_state(
        expected_state=before,
        updated_state=updated,
    )


def approved(request):
    eid = request.url.path.rstrip("/").split("/")[-2]

    return httpx.Response(
        200,
        json={
            "evidence_id": eid,
            "prerequisites": [],
            "player_unlock_verification_required": True,
        },
    )


def timeline(client, sid):
    return client.get(f"/api/games/{sid}/timeline")


def test_empty_timeline(timeline_runtime):
    _, client, repo, sid, _ = timeline_runtime

    before = repo.load_state(sid)
    response = timeline(client, sid)

    assert response.status_code == 200
    assert response.json()["items"] == []
    assert repo.load_state(sid) == before


def test_discovery_order_and_revision(timeline_runtime):
    app, client, repo, sid, _ = timeline_runtime

    first = acquire(timeline_runtime, "E12")
    second = acquire(timeline_runtime, "E11")

    with connect_django(app, approved):
        response = timeline(client, sid)

    assert response.status_code == 200, response.text

    items = response.json()["items"]

    assert [item["sourceIds"] for item in items] == [
        ["E12"], ["E11"]
    ]

    assert [item["discoveryOrder"] for item in items] == [
        1, 2
    ]

    assert [item["discoveredRevision"] for item in items] == [
        first.revision, second.revision
    ]

    assert all(item["occurredAt"] is None for item in items)
    assert response.json()["contradictionMarkingAvailable"] is False
    assert "no-store" in response.headers["Cache-Control"]
    assert repo.load_state(sid) == second


def test_duplicate_discovery(timeline_runtime):
    app, client, repo, sid, _ = timeline_runtime

    acquire(timeline_runtime, "E12")

    with connect_django(app, approved):
        first = timeline(client, sid).json()["items"]

        acquire(timeline_runtime, "E12")

        second = timeline(client, sid).json()["items"]

    assert first == second
    assert len(repo.load_timeline_discoveries(sid)) == 1


def test_same_revision_order(timeline_runtime):
    _, _, repo, sid, _ = timeline_runtime

    saved = acquire(
        timeline_runtime, "E13", "E11", "E12"
    )

    records = repo.load_timeline_discoveries(sid)

    assert [r["evidence_id"] for r in records] == [
        "E11", "E12", "E13"
    ]

    assert [r["discovery_order"] for r in records] == [
        1, 2, 3
    ]

    assert all(
        r["discovered_revision"] == saved.revision
        for r in records
    )


def test_reopen_preserves_discovery(timeline_runtime, tmp_path):
    _, _, repo, sid, _ = timeline_runtime

    acquire(timeline_runtime, "E12")

    reopened = SQLiteCase001Repository(
        tmp_path / "ending.sqlite3"
    )

    assert reopened.load_timeline_discoveries(sid) == (
        repo.load_timeline_discoveries(sid)
    )


@pytest.mark.parametrize(
    "eid", ["E07", "E26", "E27", "E29", "E30"]
)
def test_protected_evidence_hidden(timeline_runtime, eid):
    _, client, repo, sid, _ = timeline_runtime

    acquire(timeline_runtime, eid)

    response = timeline(client, sid)

    assert response.status_code == 200
    assert response.json()["items"] == []
    assert repo.load_timeline_discoveries(sid) == ()


def test_unapproved_evidence_hidden(timeline_runtime):
    app, client, _, sid, _ = timeline_runtime

    acquire(timeline_runtime, "E12")

    app.state.approved_acquisition_routes = {}

    with connect_django(app, approved):
        response = timeline(client, sid)

    assert response.status_code == 200
    assert response.json()["items"] == []


def test_other_session_denied(timeline_runtime):
    app, _, _, sid, _ = timeline_runtime

    acquire(timeline_runtime, "E12")

    with TestClient(app) as stranger:
        assert timeline(stranger, sid).status_code == 404


@pytest.mark.parametrize("status", [404, 500])
def test_django_failure_closed(timeline_runtime, status):
    app, client, repo, sid, _ = timeline_runtime

    before = acquire(timeline_runtime, "E12")

    def failure(request):
        return httpx.Response(
            status,
            json={"detail": "PRIVATE_SENTINEL"},
        )

    with connect_django(app, failure):
        response = timeline(client, sid)

    assert response.status_code == 503
    assert "PRIVATE_SENTINEL" not in response.text
    assert repo.load_state(sid) == before


def test_discovery_failure_rolls_back(
    timeline_runtime, tmp_path
):
    _, _, repo, sid, _ = timeline_runtime

    before = repo.load_state(sid)

    with sqlite3.connect(tmp_path / "ending.sqlite3") as db:
        db.execute("""
            CREATE TRIGGER fail_timeline_discovery
            BEFORE INSERT ON timeline_discoveries
            BEGIN
                SELECT RAISE(ABORT, 'Injected failure');
            END
        """)

    with pytest.raises(sqlite3.DatabaseError):
        acquire(timeline_runtime, "E12")

    assert repo.load_state(sid) == before
    assert repo.load_timeline_discoveries(sid) == ()


def test_chat_discovery_rolls_back(
    acquisition_runtime, tmp_path
):
    app, client, repo, sid, _ = acquisition_runtime

    before = repo.load_state(sid)

    with sqlite3.connect(tmp_path / "ending.sqlite3") as db:
        db.execute("""
            CREATE TRIGGER fail_timeline_chat
            BEFORE INSERT ON npc_exchanges
            BEGIN
                SELECT RAISE(ABORT, 'Injected chat failure');
            END
        """)

    with TestClient(
        app,
        cookies=client.cookies,
        raise_server_exceptions=False,
    ) as failing:
        response = failing.post(
            f"/api/games/{sid}/chat",
            json={"question": "Test timeline acquisition"},
        )

    assert response.status_code == 500
    assert repo.load_state(sid) == before
    assert repo.load_history(sid, "C01") == ()
    assert repo.load_timeline_discoveries(sid) == ()


def test_reacquisition_preserves_first_discovery(timeline_runtime):
    _, _, repo, sid, _ = timeline_runtime

    first = acquire(timeline_runtime, "E12")
    original = repo.load_timeline_discoveries(sid)

    reset = GameState.model_validate({
        **first.model_dump(),
        "evidence": {},
        "score": 0,
        "revision": first.revision + 1,
    })

    repo.commit_state(
        expected_state=first,
        updated_state=reset,
    )

    latest = acquire(timeline_runtime, "E12", "E13")

    records = repo.load_timeline_discoveries(sid)

    assert len(records) == 2
    assert records[0] == original[0]
    assert records[0]["discovered_revision"] == first.revision
    assert records[1]["evidence_id"] == "E13"
    assert records[1]["discovery_order"] == 2
    assert records[1]["discovered_revision"] == latest.revision
