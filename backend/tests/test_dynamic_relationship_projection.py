"""Dynamic relationship graph projection stays public and state-bound."""

from crimescene.api.public_relationship_projection import (
    public_inference_refs,
    public_relationship_status,
    public_relationship_type,
    public_temporal_context,
)
from crimescene.scenario.schemas.game_state import EvidenceState, GameState, InferenceRecord

from test_expanded_ending_http import runtime
from test_graph_search import make_driver, make_edge


def test_public_status_distinguishes_fact_claim_plan_and_co_mention():
    assert public_relationship_status("documented", "업무 관계") == "VERIFIED_FACT"
    assert public_relationship_status("witness_statement", "동행 주장") == "CHARACTER_CLAIM"
    assert public_relationship_status("documented_in_game", "면담 예정", candidate_kind="PLANNED") == "PLANNED_EVENT"
    assert public_relationship_status("documented_in_game", "자료 공동 언급", candidate_kind="CO_MENTION") == "CO_MENTION"
    assert public_relationship_type("동창 관계", status="VERIFIED_FACT") == "classmate"
    assert public_temporal_context(2016) == "2016"
    assert public_temporal_context(2026) == "2026"
    assert public_temporal_context(2019) == "UNKNOWN"


def test_inference_link_requires_exact_public_record():
    state = GameState(
        case_id="CASE-001",
        session_id="TEST",
        unlocked_characters=["C01"],
        evidence={"E01": EvidenceState(stage="found"), "E02": EvidenceState(stage="found")},
        flags=[],
        presented={},
        attempts_left=3,
        score=0,
        outcome="ONGOING",
        deep_eligible=False,
        revision=2,
        disclosed_cards=[],
        document_grants=[],
        inference_history=[InferenceRecord(inference_id="INF_TEST", evidence_ids=("E01", "E02"), revision=2)],
    )
    assert public_inference_refs(["E01", "E02"], state) == ["수사 기록 v2"]
    assert public_inference_refs(["E01"], state) == []


def test_relationship_api_projects_safe_metadata_without_private_sources(runtime):
    app, client, repository, sid, _ = runtime
    edge = make_edge().model_copy(update={
        "asserted_by": ["C01"],
        "source_doc_ids": ["DOC-PRIVATE-DO-NOT-LEAK"],
        "truth_status": "witness_statement",
    })
    resources = app.state.dialogue_resources
    resources.registry = []
    resources.trusted_edges = (edge,)
    resources.neo4j_driver = make_driver()
    before = repository.load_state(sid)
    updated = GameState.model_validate({
        **before.model_dump(),
        "unlocked_characters": ["C01", "C02"],
        "revision": before.revision + 1,
    })
    repository.commit_state(expected_state=before, updated_state=updated)

    response = client.get(f"/api/games/{sid}/relationships")

    assert response.status_code == 200, response.text
    relation = response.json()["edges"][0]
    assert relation["confirmationStatus"] == "CHARACTER_CLAIM"
    assert relation["temporalContext"] == "2026"
    assert relation["statementCharacterIds"] == ["C01"]
    assert "source_doc_ids" not in response.text
    assert "DOC-PRIVATE-DO-NOT-LEAK" not in response.text
    assert repository.load_state(sid) == updated

