from fastapi import FastAPI
from fastapi.testclient import TestClient

from crimescene.api.inference_http import create_inference_router
from crimescene.scenario.investigation_progress import ObjectiveRule
from crimescene.scenario.schemas.game_state import (
    EvidenceState,
    GamePhase,
    GameState,
)


def test_ch01_initial_guidance():
    state = GameState(
        case_id="CASE-001",
        session_id="objective-guidance-test",
        content_version="case001_1120",
        phase=GamePhase.INVESTIGATION,
        current_chapter="CH01",
        unlocked_chapters=["CH00", "CH01"],
        unlocked_characters=["C01"],
        evidence={},
        flags=[],
        presented={},
        attempts_left=3,
        score=0,
        outcome=None,
        deep_eligible=False,
        revision=0,
        disclosed_cards=[],
        document_grants=[],
    )

    rule = ObjectiveRule(
        objective_id="OBJ_FIND_STUDENT_RECORD",
        chapter="CH01",
        required_evidence=frozenset({"E11"}),
        target_evidence=frozenset({"E12"}),
    )

    app = FastAPI()
    app.state.approved_objective_rules = (rule,)

    app.include_router(
        create_inference_router(
            repository=None,
            load_owned_request=lambda *args: state,
            stage_events=lambda value: value,
        )
    )

    before = state.model_dump(mode="json")

    with TestClient(app) as client:
        url = f"/api/games/{state.session_id}/objectives"

        response = client.get(url)

        assert response.status_code == 200
        assert response.headers["cache-control"] == "private, no-store"

        items = response.json()["items"]

        assert len(items) == 1
        assert items[0]["objectiveId"] == "GUIDANCE_CH01_INITIAL"
        assert items[0]["chapter"] == "CH01"
        assert items[0]["status"] == "ACTIVE"

        assert "E11" not in response.text
        assert "E12" not in response.text

        assert state.model_dump(mode="json") == before

        state = state.model_copy(update={
            "evidence": {
                "E11": EvidenceState(stage="found"),
            }
        })

        items = client.get(url).json()["items"]

        assert len(items) == 1
        assert items[0]["objectiveId"] == "GUIDANCE_CH01_INITIAL"

        # E11 alone must not expose the CH02 records-room goal in CH01.
        state = state.model_copy(update={
            "current_chapter": "CH02",
            "unlocked_chapters": ["CH00", "CH01", "CH02"],
        })
        items = client.get(url).json()["items"]
        assert len(items) == 1
        assert items[0]["objectiveId"] == rule.objective_id
        assert items[0]["chapter"] == "CH02"
        assert items[0]["status"] == "ACTIVE"

        state = state.model_copy(update={
            "evidence": {
                "E11": EvidenceState(stage="found"),
                "E12": EvidenceState(stage="found"),
            }
        })

        items = client.get(url).json()["items"]

        assert len(items) == 1
        assert items[0]["status"] == "COMPLETED"
        assert items[0]["chapter"] == "CH02"

        state = state.model_copy(update={"evidence": {}})
        app.state.approved_objective_rules = ()

        assert client.get(url).json()["items"] == []
