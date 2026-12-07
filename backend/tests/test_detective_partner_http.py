"""Read-only external detective context tests."""

import json

from fastapi.testclient import TestClient
from test_expanded_ending_http import runtime, prepare
from crimescene.scenario.expanded_ending import DEEP_FLAGS


def endpoint(sid):
    return f"/api/games/{sid}/detective/context"


def test_owned_context_is_read_only(runtime):
    prepare(runtime, full=False)
    app, client, repository, sid, rules = runtime

    before = repository.load_state(sid)

    response = client.get(endpoint(sid))

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "private, no-store"
    assert response.json()["evidenceCount"] == 1
    assert "E01" in response.json()["prompt"]
    assert "TEST MOTIVE" not in response.text
    assert "TEST METHOD" not in response.text
    assert sid not in response.text
    assert repository.load_state(sid) == before


def test_other_session_denied(runtime):
    prepare(runtime, full=False)
    app, _, _, sid, _ = runtime

    with TestClient(app) as outsider:
        response = outsider.get(endpoint(sid))
        assert response.status_code in (403, 404)


def test_protected_content_excluded(runtime):
    prepare(runtime, deep=True, flags=DEEP_FLAGS)
    _, client, repository, sid, _ = runtime

    before = repository.load_state(sid)
    response = client.get(endpoint(sid))

    assert response.status_code == 200

    data = response.json()
    context = json.loads(data["prompt"].split("\\n\\n", 1)[1])
    ids = {item["id"] for item in context["evidence"]}

    assert not ids.intersection({"E26", "E30"})
    assert context["testimonies"] == []
    assert data["transcriptsExcluded"] is True
    assert repository.load_state(sid) == before


def test_uncollected_evidence_not_exported(runtime):
    prepare(runtime, full=False)
    _, client, _, sid, _ = runtime

    response = client.get(endpoint(sid))

    assert response.status_code == 200
    assert "Test E17" not in response.json()["prompt"]
    assert "Test E29" not in response.json()["prompt"]
