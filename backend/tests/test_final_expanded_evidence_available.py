import httpx
import pytest

from crimescene.scenario.acquisition_policy import (
    AcquisitionPolicy,
    AcquisitionRoute,
)
from crimescene.scenario.schemas.access_policy import AccessPolicy
from crimescene.scenario.schemas.game_state import GameState

from test_expanded_ending_http import runtime
from test_issue120_evidence_gate_api import connect_django


ACTION = "ACT_TEST_E12_VERIFIED"


def make_policy(eid="E12"):
    return AcquisitionPolicy(
        evidence_id=eid,
        routes=[
            AcquisitionRoute(
                route_id=f"{eid}-TEST",
                chapter="CH01",
                action_flag=ACTION,
                policy=AccessPolicy(
                    required_character="C01",
                    required_evidence=[],
                    required_presentations=[],
                    required_flags=[],
                    required_ending=None,
                    required_topics=[],
                    required_disclosed_cards=[],
                ),
            ),
        ],
    )


def prepare(runtime, *, flags=(), evidence=()):
    app, client, repo, sid, rules = runtime

    app.state.approved_acquisition_routes = {
        "E12": make_policy(),
    }

    before = repo.load_state(sid)

    updated = GameState.model_validate({
        **before.model_dump(),
        "current_chapter": "CH01",
        "unlocked_chapters": ["CH00", "CH01"],
        "flags": list(flags),
        "evidence": {
            eid: {"stage": "found"}
            for eid in evidence
        },
        "score": sum(rules[eid].score for eid in evidence),
        "revision": before.revision + 1,
    })

    repo.commit_state(
        expected_state=before,
        updated_state=updated,
    )

    return app, client, repo, sid, rules


def django_response(request):
    return httpx.Response(
        200,
        json={
            "evidence_id": "E12",
            "prerequisites": [],
            "player_unlock_verification_required": True,
        },
    )


def available(client, sid):
    return client.get(
        f"/api/games/{sid}/evidence/available"
    )


def test_expanded_routes_without_legacy_engine(runtime):
    app, client, repo, sid, rules = prepare(
        runtime,
        flags=[ACTION],
    )

    before = repo.load_state(sid)

    with connect_django(app, django_response):
        response = available(client, sid)

    assert response.status_code == 200
    assert response.json()["items"] == [{
        "evidenceId": "E12",
        "name": rules["E12"].name,
        "score": rules["E12"].score,
    }]

    assert "no-store" in response.headers["Cache-Control"]
    assert repo.load_state(sid) == before


def test_missing_action_returns_empty_list(runtime):
    _, client, _, sid, _ = prepare(runtime)

    response = available(client, sid)

    assert response.status_code == 200
    assert response.json() == {"items": []}


def test_collected_evidence_not_advertised(runtime):
    _, client, _, sid, _ = prepare(
        runtime,
        flags=[ACTION],
        evidence=["E12"],
    )

    response = available(client, sid)

    assert response.status_code == 200
    assert response.json() == {"items": []}


def test_missing_release_routes_returns_503(runtime):
    app, client, _, sid, _ = prepare(runtime)

    app.state.approved_acquisition_routes = {}

    response = available(client, sid)

    assert response.status_code == 503


def test_missing_django_client_returns_503(runtime):
    _, client, _, sid, _ = prepare(
        runtime,
        flags=[ACTION],
    )

    assert available(client, sid).status_code == 503


def test_django_prerequisite_not_met(runtime):
    app, client, _, sid, _ = prepare(
        runtime,
        flags=[ACTION],
    )

    def handler(request):
        return httpx.Response(
            200,
            json={
                "evidence_id": "E12",
                "prerequisites": ["E11"],
                "player_unlock_verification_required": True,
            },
        )

    with connect_django(app, handler):
        response = available(client, sid)

    assert response.status_code == 200
    assert response.json() == {"items": []}


@pytest.mark.parametrize("status", [404, 500])
def test_django_failure_does_not_expose_metadata(
    runtime, status
):
    app, client, repo, sid, rules = prepare(
        runtime,
        flags=[ACTION],
    )

    before = repo.load_state(sid)

    def handler(request):
        return httpx.Response(
            status,
            json={"detail": "PRIVATE_SENTINEL"},
        )

    with connect_django(app, handler):
        response = available(client, sid)

    assert response.status_code == 503
    assert rules["E12"].name not in response.text
    assert "PRIVATE_SENTINEL" not in response.text
    assert repo.load_state(sid) == before


@pytest.mark.parametrize(
    "eid", ["E26", "E27", "E29", "E30"]
)
def test_protected_routes_remain_separate(runtime, eid):
    app, client, _, sid, _ = prepare(
        runtime,
        flags=[ACTION],
    )

    app.state.approved_acquisition_routes = {
        eid: make_policy(eid),
    }

    response = available(client, sid)

    assert response.status_code == 200
    assert response.json() == {"items": []}
