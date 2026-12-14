import pytest

from crimescene.scenario.game_progress import create_initial_state
from crimescene.scenario.investigation_progress import (
    is_sc0203_completed,
)
from crimescene.scenario.schemas.game_state import (
    GamePhase,
    GameState,
)


@pytest.fixture
def interview_state():
    initial = create_initial_state(
        "blind-qa-test",
        content_version="case001_1120",
    )

    return GameState.model_validate({
        **initial.model_dump(),
        "phase": GamePhase.INVESTIGATION,
        "current_chapter": "CH02",
        "unlocked_chapters": ["CH00", "CH01", "CH02"],
        "unlocked_characters": ["C01", "C08"],
        "evidence": {
            "E13": {"stage": "found"},
            "E14": {"stage": "found"},
        },
        "flags": ["ACT_SC0203_COMPLETED"],
        "presented": {"C08": ["E14"]},
        "npc_stages": {"C08": 2},
    })


def test_verified_interview_completed(interview_state):
    assert is_sc0203_completed(interview_state)


@pytest.mark.parametrize("patch", [
    {"flags": []},
    {"presented": {}},
    {"npc_stages": {"C08": 1}},
    {"evidence": {"E13": {"stage": "found"}}},
])
def test_incomplete_interview(interview_state, patch):
    state = GameState.model_validate({
        **interview_state.model_dump(),
        **patch,
    })

    assert not is_sc0203_completed(state)


def test_completion_survives_serialization(interview_state):
    restored = GameState.model_validate_json(
        interview_state.model_dump_json()
    )

    assert is_sc0203_completed(restored)


def test_projection_is_read_only(interview_state):
    before = interview_state.model_dump()

    for _ in range(5):
        assert is_sc0203_completed(interview_state)

    assert interview_state.model_dump() == before


from fastapi import FastAPI
from fastapi.testclient import TestClient

from crimescene.api.inference_http import (
    create_inference_router,
    seomiran_objective_guidance,
)
from crimescene.scenario.investigation_progress import (
    ObjectiveRule,
    objective_status,
)


SEOMIRAN_RULE = ObjectiveRule(
    objective_id="OBJ_TALK_SEOMIRAN",
    chapter="CH02",
    required_evidence=frozenset({"E14"}),
    target_evidence=frozenset({"E18"}),
)


def with_evidence(state, *evidence_ids):
    data = state.model_dump()

    for evidence_id in evidence_ids:
        data["evidence"][evidence_id] = {
            "stage": "found",
        }

    return GameState.model_validate(data)


def test_seomiran_official_interview_is_not_objective_completion(
    interview_state,
):
    assert is_sc0203_completed(interview_state)
    assert objective_status(
        interview_state,
        SEOMIRAN_RULE,
    ) == "ACTIVE"


def test_seomiran_requires_e18(interview_state):
    state = with_evidence(
        interview_state,
        "E11", "E15", "E16",
    )

    assert objective_status(
        state,
        SEOMIRAN_RULE,
    ) == "ACTIVE"

    assert "영상 원본" in seomiran_objective_guidance(state)
    assert "먼저 제시" in seomiran_objective_guidance(state)

    completed = with_evidence(state, "E18")

    assert objective_status(
        completed,
        SEOMIRAN_RULE,
    ) == "COMPLETED"


@pytest.mark.parametrize(
    ("evidence_ids", "expected"),
    [
        ((), "상담실"),
        (("E15",), "앨범 원본"),
        (("E11", "E15"), "영상 원본"),
        (("E11", "E15", "E16"), "영상 원본"),
    ],
)
def test_seomiran_guidance_by_progress(
    interview_state,
    evidence_ids,
    expected,
):
    state = with_evidence(interview_state, *evidence_ids)
    before = state.model_dump()

    guidance = seomiran_objective_guidance(state)

    assert expected in guidance
    assert "E15" not in guidance
    assert "E16" not in guidance
    assert "E18" not in guidance
    assert state.model_dump() == before


def test_seomiran_objective_http_contract(interview_state):
    state = interview_state

    app = FastAPI()
    app.state.approved_objective_rules = (SEOMIRAN_RULE,)

    app.include_router(
        create_inference_router(
            repository=None,
            load_owned_request=lambda *args: state,
            stage_events=lambda value: value,
        )
    )

    with TestClient(app) as client:
        url = f"/api/games/{state.session_id}/objectives"
        before = state.model_dump()

        response = client.get(url)

        assert response.status_code == 200
        assert response.headers["cache-control"] == "private, no-store"

        item = next(
            item for item in response.json()["items"]
            if item["objectiveId"] == SEOMIRAN_RULE.objective_id
        )

        assert item["status"] == "ACTIVE"
        assert "공식 면담 완료" in item["description"]
        assert state.model_dump() == before

        state = with_evidence(state, "E11", "E15", "E16")

        item = next(
            item for item in client.get(url).json()["items"]
            if item["objectiveId"] == SEOMIRAN_RULE.objective_id
        )

        assert item["status"] == "ACTIVE"
        assert "영상 원본" in item["description"]
        assert "먼저 제시" in item["description"]

        state = with_evidence(state, "E18")

        item = next(
            item for item in client.get(url).json()["items"]
            if item["objectiveId"] == SEOMIRAN_RULE.objective_id
        )

        assert item["status"] == "COMPLETED"
