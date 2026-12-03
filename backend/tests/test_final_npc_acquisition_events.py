from unittest.mock import Mock

import pytest

from crimescene.chat.npc_chat_runtime import NPCChatTurn
from crimescene.chat.npc_rag_service import NPCRAGResources
from crimescene.retriever.npc_output_guard import NPCGroundedReply
from crimescene.retriever.npc_response_gate import FALLBACK_REPLY
from crimescene.scenario.policy_evaluator import PolicyEvaluator
from crimescene.scenario.schemas.game_state import EvidenceState
from crimescene.trigger.case001_dialogue import Case001DialogueResult

import crimescene.trigger.atomic_dialogue as atomic

from test_expanded_ending_http import runtime


@pytest.fixture
def acquisition_runtime(runtime, monkeypatch):
    app, client, repo, sid, rules = runtime

    resources = Mock(spec=NPCRAGResources)
    resources.npc_cards = []
    resources.evidence_rules = rules
    resources.evaluator = PolicyEvaluator({})
    resources.documents = ()
    resources.trusted_edges = ()

    app.state.dialogue_resources = resources
    app.state.dialogue_policies = {}
    app.state.dialogue_triggers = ()
    app.state.dialogue_flag_config = None

    def fake_dialogue(
        question, *, state, session_store, **kwargs
    ):
        reply = NPCGroundedReply(
            text=FALLBACK_REPLY,
            source_ids=(),
            grounded=False,
        )

        exchange = session_store.append_verified_exchange(
            state,
            "C01",
            user_message=question,
            reply=reply,
        )

        return Case001DialogueResult(
            turn=NPCChatTurn(
                character_id="C01",
                reply=reply,
                exchange=exchange,
                display_text=FALLBACK_REPLY,
            ),
            state=state,
            presentation_created=False,
            trigger_ids=(),
            disclosed_card_ids=(),
        )

    monkeypatch.setattr(
        atomic,
        "run_case001_npc_dialogue",
        fake_dialogue,
    )

    # Synthetic acquisition callback isolates event plumbing.
    # This is not a real publication or acquisition approval.
    def acquisition(state, turn):
        if "E12" in state.evidence:
            return state

        return state.model_copy(update={
            "evidence": {
                **state.evidence,
                "E12": EvidenceState(stage="found"),
            },
            "score": state.score + rules["E12"].score,
            "unlocked_characters": [
                *state.unlocked_characters,
                "C02",
            ],
            "revision": state.revision + 1,
        })

    app.state.published_npc_acquisition = acquisition

    return app, client, repo, sid, rules


def submit(client, sid):
    return client.post(
        f"/api/games/{sid}/chat",
        json={"question": "Test dialogue acquisition"},
    )


def test_acquisition_events_match_committed_state(
    acquisition_runtime,
):
    _, client, repo, sid, rules = acquisition_runtime

    before = repo.load_state(sid)

    response = submit(client, sid)

    assert response.status_code == 200, response.text

    events = response.json()["game"]["events"]

    assert {
        "type": "EVIDENCE_COLLECTED",
        "evidenceId": "E12",
    } in events

    assert {
        "type": "NPC_UNLOCKED",
        "characterId": "C02",
    } in events

    saved = repo.load_state(sid)

    assert saved.evidence["E12"].stage == "found"
    assert saved.evidence["E12"].acquired_by == "question"
    detail = client.get(f"/api/games/{sid}/evidence/E12")
    assert detail.status_code == 200
    assert detail.json()["acquiredBy"] == "question"
    assert saved.score == before.score + rules["E12"].score
    assert "C02" in saved.unlocked_characters
    assert len(repo.load_history(sid, "C01")) == 1


def test_duplicate_acquisition_does_not_repeat_events(
    acquisition_runtime,
):
    _, client, repo, sid, _ = acquisition_runtime

    first = submit(client, sid)
    assert first.status_code == 200

    score = repo.load_state(sid).score

    second = submit(client, sid)
    assert second.status_code == 200

    events = second.json()["game"]["events"]

    assert not any(
        item["type"] in {
            "EVIDENCE_COLLECTED",
            "NPC_UNLOCKED",
        }
        for item in events
    )

    assert repo.load_state(sid).score == score


def test_acquisition_failure_rolls_back_dialogue(
    acquisition_runtime,
):
    app, client, repo, sid, _ = acquisition_runtime

    before = repo.load_state(sid)

    def denied(state, turn):
        raise PermissionError("Synthetic rejection")

    app.state.published_npc_acquisition = denied

    response = submit(client, sid)

    assert response.status_code == 403
    assert repo.load_state(sid) == before
    assert repo.load_history(sid, "C01") == ()


def test_single_presentation_records_present_provenance(acquisition_runtime, monkeypatch):
    """단일 제시의 별도 인자도 원자적 획득 메타데이터로 전달되어야 한다."""
    from dataclasses import replace
    import crimescene.agents.npc_agent as agent

    # 합성 승인 어댑터: 권한 검증은 기존 어댑터 보안 테스트에서 별도 검증한다.
    monkeypatch.setattr(agent, "resolve_evidence_reaction", lambda question, eid, **kw: (question, eid))

    _, client, repo, sid, rules = acquisition_runtime
    before = repo.load_state(sid)
    prepared = before.model_copy(update={
        "evidence": {"E01": EvidenceState(stage="found", acquired_by="initial")},
        "score": rules["E01"].score, "revision": before.revision + 1,
    })
    repo.commit_state(expected_state=before, updated_state=prepared)
    assert client.post(f"/api/games/{sid}/characters/C01/select").status_code == 200
    original = atomic.run_case001_npc_dialogue

    def dialogue(*args, **kwargs):
        result = original(*args, **kwargs)
        assert kwargs["presented_evidence_id"] == "E01"
        return replace(result, state=result.state.model_copy(update={
            "presented": {"C01": ["E01"]}, "revision": result.state.revision + 1,
        }))

    monkeypatch.setattr(atomic, "run_case001_npc_dialogue", dialogue)
    response = client.post(f"/api/games/{sid}/chat", json={
        "question": "이 자료를 설명해 주세요.", "presentedEvidenceId": "E01",
    })
    assert response.status_code == 200, response.text
    saved = repo.load_state(sid)
    assert saved.evidence["E12"].acquired_by == "present"
    assert saved.evidence["E01"].acquired_by == "initial"
    detail = client.get(f"/api/games/{sid}/evidence/E12")
    assert detail.status_code == 200
    assert detail.json()["acquiredBy"] == "present"
