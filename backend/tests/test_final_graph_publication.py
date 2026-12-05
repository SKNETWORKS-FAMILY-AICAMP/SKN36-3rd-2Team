import pytest

from crimescene.retriever.graph_search import (
    is_relation_visible,
    search_character_relations,
)
from crimescene.scenario.schemas.game_state import (
    EvidenceState,
    GameState,
)

from test_graph_search import (
    make_state,
    make_edge,
    make_driver,
)
from test_expanded_ending_http import runtime


@pytest.mark.parametrize("eid", ["E26", "E30"])
@pytest.mark.parametrize(
    "reference",
    ["endpoint", "prerequisite", "presentation"],
)
def test_protected_relation_is_never_generically_visible(
    eid, reference
):
    state = make_state(
        evidence={eid: EvidenceState(stage="found")}
    ).model_copy(update={
        "content_version": "case001_1120",
        "presented": {"C01": [eid]},
    })

    edge = make_edge()

    if reference == "endpoint":
        edge = edge.model_copy(
            update={"target_id": eid}
        )

    elif reference == "prerequisite":
        edge = edge.model_copy(update={
            "access_scope": "conditional",
            "required_evidence": [eid],
        })

    else:
        edge = edge.model_copy(update={
            "access_scope": "conditional",
            "required_presentations": [f"C01:{eid}"],
        })

    assert not is_relation_visible(edge, state)

    assert search_character_relations(
        make_driver(),
        "C01",
        state,
        [edge],
    ) == []


def test_normal_relation_remains_visible():
    state = make_state(
        evidence={"E12": EvidenceState(stage="found")}
    ).model_copy(update={
        "content_version": "case001_1120",
    })

    edge = make_edge(
        scope="conditional",
        required_evidence=["E12"],
    )

    assert is_relation_visible(edge, state)


def test_unvalidated_edge_rejected():
    assert not is_relation_visible({}, make_state())


def configure(runtime, *, edge_id="REL-001"):
    app, client, repo, sid, _ = runtime

    resources = app.state.dialogue_resources

    resources.registry = []
    resources.trusted_edges = (make_edge(),)
    resources.neo4j_driver = make_driver(edge_id)

    before = repo.load_state(sid)

    updated = GameState.model_validate({
        **before.model_dump(),
        "unlocked_characters": ["C01", "C02"],
        "revision": before.revision + 1,
    })

    repo.commit_state(
        expected_state=before,
        updated_state=updated,
    )

    return app, client, repo, sid


def test_relationship_api_is_read_only_and_private(runtime):
    _, client, repo, sid = configure(runtime)

    before = repo.load_state(sid)

    response = client.get(
        f"/api/games/{sid}/relationships"
    )

    assert response.status_code == 200, response.text
    assert response.headers["Cache-Control"] == (
        "private, no-store"
    )

    assert len(response.json()["edges"]) == 1
    assert repo.load_state(sid) == before


def test_unknown_graph_edge_returns_safe_503(runtime):
    _, client, repo, sid = configure(
        runtime,
        edge_id="REL-999",
    )

    before = repo.load_state(sid)

    response = client.get(
        f"/api/games/{sid}/relationships"
    )

    assert response.status_code == 503
    assert "REL-999" not in response.text
    assert repo.load_state(sid) == before
