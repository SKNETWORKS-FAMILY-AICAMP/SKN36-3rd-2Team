"""Public projections preserve evidence and uncertainty boundaries."""
import hashlib
from types import SimpleNamespace

import httpx
from unittest.mock import MagicMock
from fastapi.testclient import TestClient

from crimescene.api.public_evidence_projection import (
    PublicRecord, public_evidence_records, public_relationship_candidates,
    public_relationship_edges, public_timeline_points,
)
from crimescene.scenario.schemas.document import PlayerDocument
from crimescene.scenario.schemas.access_policy import AccessPolicy
from crimescene.scenario.policy_evaluator import PolicyEvaluator
from crimescene.scenario.schemas.game_state import GameState
from test_final_expanded_evidence_available import make_policy
from test_expanded_ending_http import runtime
from test_issue120_evidence_gate_api import connect_django


SCHEDULE = "20:10 윤태식 - 신고 전 상의"


def test_public_relationship_exact_schedule_and_comention():
    records = {
        "E01": (PublicRecord("일정표", SCHEDULE),),
        "E12": (PublicRecord("기록", "정유라와 주청이 함께 언급됨"),),
        "E26": (PublicRecord("보호", "정유라와 주청"),),
    }
    edges = public_relationship_edges(public_relationship_candidates(records, {"C01", "V01", "C05", "C06"}))
    assert len(edges) == 2
    assert any(edge["relation"] == "E01 · 신고 전 상의 예정" for edge in edges)
    assert any("E12 · 자료 공동 언급 (관계 미확정)" == edge["relation"] for edge in edges)
    assert all("E26" not in edge["relation"] for edge in edges)


def test_hidden_endpoints_and_title_only_not_projected():
    records = {"E01": (PublicRecord(SCHEDULE, "정유라와 주청 및 서미란"),)}
    assert public_relationship_candidates(records, {"C01", "V01", "C05", "C06"}) == ()
    assert public_relationship_candidates({"E01": (PublicRecord("일정표", SCHEDULE),)}, {"V01"}) == ()


def test_planned_times_never_assert_actual_occurrence():
    points = public_timeline_points("E01", (PublicRecord("2026-10-17 일정표", "14:00 거래처 자료 대조\n" + SCHEDULE),))
    assert len(points) == 2
    assert points[1].recorded_at == "2026-10-17T20:10:00"
    assert points[1].occurred_at is None
    assert points[1].kind == "PLANNED"
    assert "예정" in points[1].label


def test_missing_date_does_not_invent_day():
    point, = public_timeline_points("E01", (PublicRecord("일정표", SCHEDULE),))
    assert point.recorded_at is None and point.occurred_at is None
    assert point.clock_time == "20:10" and "날짜 미상" in point.label


def test_explicit_record_and_event_times_are_distinct():
    points = public_timeline_points("E24", (PublicRecord("기록", "기록 일시: 2026-10-17 19:12\n사건 발생 시각: 2026-10-17 21:30\n2026-10-17 20:00~20:30 추정\n금액: 20"),))
    assert len(points) == 2
    assert points[0].recorded_at == "2026-10-17T19:12:00" and points[0].occurred_at is None
    assert points[1].occurred_at == "2026-10-17T21:30:00" and points[1].kind == "EVENT"
    assert not public_timeline_points("E30", (PublicRecord("보호", "사건 발생 시각: 2026-10-17 21:30"),))


def make_doc(eid, body, **changes):
    data = dict(doc_id=f"DOC-{eid}", case_id="CASE-001", title="일정표", body=body,
                family="evidence", access_scope="collected_evidence", truth_status="documented_in_game",
                source_evidence_ids=[eid], known_by_character_ids=[], source_doc_ids=[],
                required_evidence=[eid], required_presentations=[], required_flags=[], required_ending=None,
                protected_fact_ids=[], incident_year=2026, incident_years=[2026], source_refs=[],
                record_id=f"R-{eid}", point_id=f"P-{eid}", policy_id=f"POL-{eid}",
                state_version="case001_1120", content_version="case001_1120", build_id="test",
                content_hash=hashlib.sha256(body.encode()).hexdigest(), search_text=body)
    data.update(changes)
    return PlayerDocument.model_validate(data)


def test_player_projection_requires_policy_and_collection(runtime):
    _, _, repo, sid, _ = runtime
    before = repo.load_state(sid)
    state = GameState.model_validate({**before.model_dump(),
        "current_chapter": "CH01", "unlocked_chapters": ["CH00", "CH01"],
        "evidence": {"E11": {"stage": "found"}},
    })
    doc = make_doc("E11", "정유라와 주청 E30")
    evaluator = PolicyEvaluator({"POL-E11": AccessPolicy(
        required_evidence=["E11"], required_presentations=[], required_flags=[],
        required_ending=None, required_topics=[], required_disclosed_cards=[], required_character=None,
    )})
    resources = SimpleNamespace(documents=(doc,), evaluator=evaluator)
    routes = {"E11": make_policy("E11")}
    records = public_evidence_records(resources, routes, state)
    assert records["E11"][0].body == "정유라와 주청 [비공개 참조]"
    assert not public_relationship_candidates(records, {"C05", "C06"})
    assert not public_evidence_records(resources, {}, state)
    assert not public_evidence_records(resources, routes, state.model_copy(update={"evidence": {}}))
    resources.documents = (doc.model_copy(update={"protected_fact_ids": ["PRIVATE"]}),)
    assert not public_evidence_records(resources, routes, state)
    resources.documents = (doc.model_copy(update={"content_hash": "0" * 64}),)
    assert not public_evidence_records(resources, routes, state)
    assert repo.load_state(sid) == before


def test_relationship_and_timeline_http_use_only_approved_public_records(runtime):
    app, client, repo, sid, _ = runtime
    before = repo.load_state(sid)
    state = GameState.model_validate({**before.model_dump(),
        "current_chapter": "CH01", "unlocked_chapters": ["CH00", "CH01"],
        "unlocked_characters": ["C01"],
        "evidence": {"E01": {"stage": "found"}},
        "revision": before.revision + 1,
    })
    repo.commit_state(expected_state=before, updated_state=state)
    resources = app.state.dialogue_resources
    resources.documents = (make_doc("E01", SCHEDULE, title="2026-10-17 일정표"),)
    resources.evaluator = PolicyEvaluator({"POL-E01": AccessPolicy(
        required_evidence=["E01"], required_presentations=[], required_flags=[],
        required_ending=None, required_topics=[], required_disclosed_cards=[], required_character=None,
    )})
    resources.registry = []
    resources.trusted_edges = ()
    resources.neo4j_driver = MagicMock()
    resources.neo4j_driver.session.return_value.__enter__.return_value.run.return_value.data.return_value = []
    app.state.approved_acquisition_routes = {"E01": make_policy("E01")}

    def approved(request):
        return httpx.Response(200, json={"evidence_id": "E01", "prerequisites": [],
                                        "player_unlock_verification_required": True})

    with connect_django(app, approved):
        graph = client.get(f"/api/games/{sid}/relationships")
        timeline = client.get(f"/api/games/{sid}/timeline")
        assert graph.status_code == timeline.status_code == 200
        assert graph.headers["Cache-Control"] == "private, no-store"
        assert len(graph.json()["edges"]) == 1
        assert graph.json()["edges"][0]["relation"] == "E01 · 신고 전 상의 예정"
        assert graph.json()["edges"][0]["evidenceIds"] == ["E01"]
        point, = [item for item in timeline.json()["items"] if item["timeKind"] == "PLANNED"]
        assert point["recordedAt"] == "2026-10-17T20:10:00"
        assert point["occurredAt"] is None
        assert point["sourceIds"] == ["E01"]
        with TestClient(app) as stranger:
            assert stranger.get(f"/api/games/{sid}/relationships").status_code == 404
            assert stranger.get(f"/api/games/{sid}/timeline").status_code == 404
    assert repo.load_state(sid) == state
