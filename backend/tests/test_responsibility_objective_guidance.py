"""Display-only responsibility guidance: no progression or approval bypass."""
from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from crimescene.api.inference_http import create_inference_router
from crimescene.api.responsibility_inference_runtime import (
    CHAPTER, EVIDENCE_IDS, INFERENCE_ID,
)
from crimescene.scenario.investigation_progress import InferenceRule
from test_responsibility_inference_hotfix import make_state

RULE = InferenceRule("LINK-099", INFERENCE_ID, CHAPTER, EVIDENCE_IDS)
GUIDANCE = "GUIDANCE_CH04_RESPONSIBILITY_COMPARE"


@pytest.mark.parametrize("chapter,ids,approved,completed,expected", [
    ("CH04", ("E14", "E17"), True, False, True),
    ("CH04", ("E14", "E17"), False, False, False),
    ("CH04", ("E14",), True, False, False),
    ("CH04", ("E17",), True, False, False),
    ("CH03", ("E14", "E17"), True, False, False),
    ("CH04", ("E14", "E17"), True, True, False),
])
def test_responsibility_guidance(chapter, ids, approved, completed, expected):
    state = make_state(chapter, ids)
    if completed:
        state = state.model_copy(update={"flags": [INFERENCE_ID]})
    snapshot = state.model_dump_json()
    app = FastAPI()
    app.state.approved_objective_rules = ()
    app.state.approved_inference_rules = (RULE,) if approved else ()
    app.include_router(create_inference_router(
        repository=None,
        load_owned_request=lambda *args: state,
        stage_events=lambda value: value,
    ))
    with TestClient(app) as client:
        response = client.get(f"/api/games/{state.session_id}/objectives")
        assert response.status_code == 200
        assert response.headers["cache-control"] == "private, no-store"
        items = response.json()["items"]
        found = [i for i in items if i["objectiveId"] == GUIDANCE]
        assert bool(found) is expected
        if expected:
            assert items[0] == found[0]
            assert "학적 변경 승인서" in found[0]["description"]
            assert "장학금 수령 명단" in found[0]["description"]
        else:
            assert not found
        assert state.model_dump_json() == snapshot
