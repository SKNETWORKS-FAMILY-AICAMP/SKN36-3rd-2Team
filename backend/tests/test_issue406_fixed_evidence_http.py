"""Issue #406: approved fixed speech over real HTTP transactions."""

from unittest.mock import Mock

import pytest

import test_expanded_ending_http as ending
import test_ch01_public_responses_p0 as public
import test_issue406_fixed_evidence_contracts as single
import test_issue406_combined_evidence as combined
import test_issue406_schedule_conditions as schedule

from crimescene.chat import npc_chat_runtime
from crimescene.chat.npc_approved_responses import (
    E01_ACK_FLAG,
    load_approved_responses,
)
from crimescene.chat.npc_rag_service import NPCRAGResources
from crimescene.scenario.policy_evaluator import PolicyEvaluator
from crimescene.scenario.schemas.game_state import GameState
from crimescene.trigger.npc_stage_rules import (
    load_approved_stage_rules,
)


runtime = ending.runtime
release = public.release
issue364_schedule_release = public.issue364_schedule_release
fixed_release = single.fixed_release
combined_release = combined.combined_release
schedule_release = schedule.schedule_release


CASES = [
    (
        "combined_release", "C02",
        [("E28",)], [2],
        ["PUBLIC-TRG-1120-038-E28"], False,
    ),
    (
        "combined_release", "C02",
        [("E29",)], [2],
        ["PUBLIC-TRG-1120-041-E29"], False,
    ),
    (
        "combined_release", "C02",
        [("E28",), ("E29",)], [2, 3],
        [
            "PUBLIC-TRG-1120-038-E28",
            "PUBLIC-TRG-1120-042-E28-E29",
        ], False,
    ),
    (
        "combined_release", "C02",
        [("E29",), ("E28",)], [2, 3],
        [
            "PUBLIC-TRG-1120-041-E29",
            "PUBLIC-TRG-1120-042-E28-E29",
        ], False,
    ),
    (
        "combined_release", "C02",
        [("E28", "E29")], [3],
        ["PUBLIC-TRG-1120-042-E28-E29"], False,
    ),
    (
        "combined_release", "C02",
        [("E29", "E28")], [3],
        ["PUBLIC-TRG-1120-042-E28-E29"], False,
    ),
    (
        "fixed_release", "C04",
        [("E04",)], [2],
        ["PUBLIC-TRG-1120-067-E04"], False,
    ),
    (
        "fixed_release", "C04",
        [("E22",)], [3],
        ["PUBLIC-TRG-1120-069-E22"], False,
    ),
    (
        "schedule_release", "C01",
        [("E20",)], [2],
        ["PUBLIC-TRG-1120-015-E20"], False,
    ),
    (
        "schedule_release", "C01",
        [("E20",)], [2],
        ["PUBLIC-TRG-1120-016-E20"], True,
    ),
]


@pytest.mark.parametrize(
    "fixture_name,npc,turns,stages,source_ids,acknowledged",
    CASES,
)
def test_fixed_speech_http_transaction(
    runtime,
    request,
    monkeypatch,
    fixture_name,
    npc,
    turns,
    stages,
    source_ids,
    acknowledged,
):
    manifest, root, index = request.getfixturevalue(
        fixture_name
    )

    app, client, repository, sid, rules = runtime

    ending.prepare(
        runtime,
        flags=(E01_ACK_FLAG,) if acknowledged else (),
    )

    before = repository.load_state(sid)

    current = GameState.model_validate({
        **before.model_dump(),
        "unlocked_characters": ["C01", "C02", "C04"],
        "npc_stages": {npc: 2 if acknowledged else 1},
        "presented": {"C01": ["E01"]} if acknowledged else {},
        "revision": before.revision + 1,
    })

    repository.commit_state(
        expected_state=before,
        updated_state=current,
    )

    responses = load_approved_responses(manifest, root)

    approved_text = {
        item.source_id: item.text
        for item in responses
    }

    resources = Mock(spec=NPCRAGResources)

    resources.npc_cards = []
    resources.evidence_rules = rules
    resources.evaluator = PolicyEvaluator({})
    resources.approved_responses = responses
    resources.documents = ()
    resources.release_version = "test-issue406"

    app.state.dialogue_resources = resources
    app.state.dialogue_policies = {}
    app.state.dialogue_triggers = ()
    app.state.dialogue_flag_config = None

    app.state.presentation_stage_rules = (
        load_approved_stage_rules(
            index,
            manifest["approved_presentation_stage_rules"],
        )
    )

    monkeypatch.setenv(
        "CRIMESCENE_NPC_DISPLAY_SIGNING_KEY",
        "a" * 64,
    )

    def unexpected_call(*args, **kwargs):
        pytest.fail(
            "Fixed speech must not call RAG or LLM"
        )

    monkeypatch.setattr(
        npc_chat_runtime,
        "prepare_npc_chat_rag",
        unexpected_call,
    )

    monkeypatch.setattr(
        npc_chat_runtime,
        "propose_synthesis",
        unexpected_call,
    )

    monkeypatch.setattr(
        npc_chat_runtime,
        "run_grounded_npc_response",
        unexpected_call,
    )

    url = f"/api/games/{sid}"

    selected = client.post(
        url + f"/characters/{npc}/select"
    )

    assert selected.status_code == 200, selected.text

    presented = set(
        current.presented.get(npc, ())
    )

    for evidence_ids, expected_stage, source_id in zip(
        turns, stages, source_ids, strict=True
    ):
        response = client.post(
            url + "/chat",
            json={
                "question": "이 자료에 대해 설명해 주세요.",
                "evidenceIds": list(evidence_ids),
            },
        )

        assert response.status_code == 200, response.text

        body = response.json()

        display = body.get(
            "display_text",
            body.get("displayText"),
        )

        assert display == approved_text[source_id]

        saved = repository.load_state(sid)

        presented.update(evidence_ids)

        assert set(saved.presented[npc]) == presented
        assert saved.npc_stages[npc] == expected_stage

        # A public speech contract does not disclose
        # the original private card or grant new evidence.
        assert saved.evidence == current.evidence
        assert saved.score == current.score
        assert "K-C02-07" not in saved.disclosed_cards
        assert "K-C01-05" not in saved.disclosed_cards

    history = repository.load_history(sid, npc)

    assert len(history) == len(turns)
