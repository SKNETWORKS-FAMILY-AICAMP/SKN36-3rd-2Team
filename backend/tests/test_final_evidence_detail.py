from fastapi.testclient import TestClient

from test_final_timeline_http import timeline_runtime, acquire
from test_expanded_ending_http import runtime
from test_deduction_documents import (
    make_document,
    make_evaluator,
)


def detail(client, sid, eid="E12"):
    return client.get(
        f"/api/games/{sid}/evidence/{eid}"
    )


def configure(runtime, documents, approved=True):
    app, _, _, _, _ = runtime

    resources = app.state.dialogue_resources
    resources.documents = tuple(documents)
    resources.evaluator = make_evaluator(
        approved=approved
    )


def test_approved_original_document(timeline_runtime):
    _, client, repo, sid, _ = timeline_runtime

    document = make_document(source_ids=("E12",))

    configure(timeline_runtime, [document])

    before = acquire(timeline_runtime, "E12")

    response = detail(client, sid)

    assert response.status_code == 200, response.text
    assert response.headers["Cache-Control"] == "private, no-store"

    result = response.json()

    assert result["body"] == document.body
    assert result["documents"][0]["body"] == document.body
    assert result["documents"][0]["title"] == document.title
    assert repo.load_state(sid) == before


def test_uncollected_evidence_hidden(timeline_runtime):
    _, client, _, sid, _ = timeline_runtime

    document = make_document(source_ids=("E12",))

    configure(timeline_runtime, [document])

    response = detail(client, sid)

    assert response.status_code == 404
    assert document.body not in response.text


def test_revoked_document_policy(timeline_runtime):
    _, client, _, sid, _ = timeline_runtime

    document = make_document(source_ids=("E12",))

    configure(
        timeline_runtime, [document], approved=False
    )

    acquire(timeline_runtime, "E12")

    response = detail(client, sid)

    assert response.status_code == 200
    assert response.json()["documents"] == []
    assert response.json()["body"] is None
    assert document.body not in response.text


def test_linked_evidence_required(timeline_runtime):
    _, client, _, sid, _ = timeline_runtime

    document = make_document(
        source_ids=("E11", "E12")
    )

    configure(timeline_runtime, [document])

    acquire(timeline_runtime, "E12")

    response = detail(client, sid)

    assert response.status_code == 200
    assert response.json()["documents"] == []

    acquire(timeline_runtime, "E11")

    response = detail(client, sid)

    assert response.status_code == 200
    assert response.json()["body"] == document.body


def test_protected_document_hidden(timeline_runtime):
    _, client, _, sid, _ = timeline_runtime

    document = make_document(
        source_ids=("E12",),
        protected=("PRIVATE-FACT",),
    )

    configure(timeline_runtime, [document])

    acquire(timeline_runtime, "E12")

    response = detail(client, sid)

    assert response.status_code == 200
    assert response.json()["body"] is None
    assert response.json()["documents"] == []


def test_other_case_document_hidden(timeline_runtime):
    _, client, _, sid, _ = timeline_runtime

    document = make_document(
        source_ids=("E12",),
        case_id="CASE-999",
    )

    configure(timeline_runtime, [document])

    acquire(timeline_runtime, "E12")

    response = detail(client, sid)

    assert response.status_code == 200
    assert response.json()["documents"] == []


def test_evidence_detail_session_isolation(timeline_runtime):
    app, _, _, sid, _ = timeline_runtime

    acquire(timeline_runtime, "E12")

    with TestClient(app) as stranger:
        assert detail(stranger, sid).status_code == 404


def test_e26_without_required_flags_denied(timeline_runtime):
    app, client, _, sid, _ = timeline_runtime

    app.state.e26_section_a_approved = True

    acquire(timeline_runtime, "E20", "E26")

    assert detail(client, sid, "E26").status_code == 404


def test_e30_without_approval_denied(timeline_runtime):
    _, client, _, sid, _ = timeline_runtime

    acquire(timeline_runtime, "E30")

    assert detail(client, sid, "E30").status_code == 404
