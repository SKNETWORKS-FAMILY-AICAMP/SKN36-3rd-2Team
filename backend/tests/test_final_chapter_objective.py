import pytest

from crimescene.scenario.investigation_progress import ObjectiveRule

from test_versioned_chapter_api import runtime, advance


def configure_objectives(app):
    app.state.approved_objective_rules = tuple(
        ObjectiveRule(
            objective_id=f"OBJ_TEST_{chapter}",
            chapter=chapter,
            required_evidence=frozenset({"E11"}),
            target_evidence=frozenset({"E12"}),
        )
        for chapter in ("CH01", "CH02", "CH03")
    )


def objectives(client, sid):
    response = client.get(
        f"/api/games/{sid}/objectives"
    )

    assert response.status_code == 200, response.text
    assert response.headers["Cache-Control"] == "private, no-store"

    assert "E11" not in response.text
    assert "E12" not in response.text

    return response.json()["items"]


@pytest.mark.parametrize("branch", ["CH02", "CH03"])
def test_chapter_guidance_and_npc_access(runtime, branch):
    app, client, repo, sid = runtime

    configure_objectives(app)

    initial = repo.load_state(sid)

    assert initial.current_chapter == "CH00"
    assert initial.unlocked_characters == ["C01"]

    items = objectives(client, sid)

    assert items[0]["objectiveId"] == "GUIDANCE_CH00_INITIAL"
    assert repo.load_state(sid) == initial

    response = advance(client, repo, sid, "CH01")
    assert response.status_code == 200, response.text

    after = repo.load_state(sid)

    assert after.unlocked_characters == [
        f"C{i:02d}" for i in range(1, 11)
    ]

    assert after.evidence == initial.evidence
    assert after.disclosed_cards == initial.disclosed_cards
    assert after.document_grants == initial.document_grants
    assert after.score == initial.score

    assert objectives(client, sid)[0]["objectiveId"] == (
        "GUIDANCE_CH01_INITIAL"
    )

    response = advance(client, repo, sid, branch)
    assert response.status_code == 200, response.text

    current = repo.load_state(sid)

    items = objectives(client, sid)

    assert any(
        item["objectiveId"] == f"GUIDANCE_{branch}_INITIAL"
        and item["chapter"] == branch
        and item["status"] == "ACTIVE"
        for item in items
    )

    assert repo.load_state(sid) == current


def test_unconfigured_objectives_remain_hidden(runtime):
    app, client, repo, sid = runtime

    app.state.approved_objective_rules = ()

    before = repo.load_state(sid)

    assert objectives(client, sid) == []
    assert repo.load_state(sid) == before
