"""Offline provider-failure propagation and quota observability contracts."""

import json
import logging
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import test_issue305_llm_quota as quota_fixtures
import test_issue368_relationship_retry as relationship_fixtures
import test_npc_chat_runtime as runtime_fixtures
import test_npc_generative_synthesis as synthesis_fixtures
from crimescene.chat import npc_chat_runtime as runtime
from crimescene.chat import npc_generative_validator as validator
from crimescene.chat import npc_relevance_guard as relevance
from crimescene.chat.llm_client import LLMProviderError
from crimescene.chat.llm_quota import QuotaError, reserve_openai_call
from crimescene.chat.npc_generative_synthesis import parse_synthesis_candidate
from crimescene.chat.npc_rag_service import NPCChatRAGResult, NPCRAGResources
from fastapi.testclient import TestClient
from test_day8_relevance_guard import make_context, make_reply

SECRET = "PRIVATE_PROVIDER_BODY_API_KEY_PROMPT_123"
plan = synthesis_fixtures.plan
environment = runtime_fixtures.environment
generative_environment = runtime_fixtures.generative_environment
relation_plan = relationship_fixtures.relation_plan
release = relationship_fixtures.release
proposal = relationship_fixtures.proposal
quota_db = quota_fixtures.quota_db
count = quota_fixtures.count


def failure(code="PROVIDER_TIMEOUT"):
    return LLMProviderError(SECRET, status_code=504, code=code)


def segments(kind):
    entries = [
        {"text": "저녁 8시 이후 행사장에 있었습니다.", "quotes": [
            {"source_id": "K-C01-01", "quote": "저녁 8시 이후 행사장에 있었다."}]},
        {"text": "로비에서 소리를 듣고 계단으로 갔습니다.", "quotes": [
            {"source_id": "K-C01-02", "quote": "로비에서 소리를 듣고 계단으로 갔다."}]},
    ]
    if kind == "local_recursive":
        entries[1]["text"] = "21시 04분 로비에서 소리를 들었습니다."
    return json.dumps({"segments": entries}, ensure_ascii=False)


@pytest.mark.parametrize("kind", ["direct", "local_recursive", "semantic_recursive"])
@pytest.mark.parametrize("code", ["PROVIDER_TIMEOUT", "LOCAL_DAILY_QUOTA_EXCEEDED"])
def test_validator_failure_callback(plan, kind, code, caplog):
    candidate = parse_synthesis_candidate(segments(kind), plan)
    assert candidate is not None
    error = failure(code)
    effects = [error]
    if kind == "semantic_recursive":
        effects.insert(0, '{"segments":["SUPPORTED","REJECTED"],"overall":"REJECT"}')
    provider, callback = Mock(side_effect=effects), Mock()
    assert validator.verify_synthesis(
        plan, candidate, generate=provider, allow_partial=True,
        on_provider_error=callback,
    ) is None
    callback.assert_called_once_with(error)
    assert provider.call_count == len(effects)
    assert f"code={code}" in caplog.text
    assert SECRET not in caplog.text
    assert "저녁 8시" not in caplog.text


@pytest.mark.parametrize("kind", ["generation", "direct", "local_recursive", "semantic_recursive"])
def test_runtime_failure_without_fallback_blocks_retry(
    plan, generative_environment, kind, caplog,
):
    state, store, prepare, generator, verifier, _ = generative_environment
    prepare.return_value = NPCChatRAGResult("C01", (), plan)
    generator.return_value = segments(kind)
    error = failure()
    verifier.side_effect = [error]
    if kind == "semantic_recursive":
        verifier.side_effect = [
            '{"segments":["SUPPORTED","REJECTED"],"overall":"REJECT"}', error,
        ]
    before = state.model_dump()
    if kind == "generation":
        generator.side_effect = error
        with pytest.raises(LLMProviderError) as caught:
            runtime.run_npc_chat(
                "신기범과 무슨 사이인가요?", state=state,
                session_store=store, resources=None,
            )
        assert caught.value is error
        assert store.get_history(state, "C01") == ()
        verifier.assert_not_called()
    else:
        turn = runtime.run_npc_chat(
            "신기범과 무슨 사이인가요?", state=state,
            session_store=store, resources=None,
        )
        assert not turn.reply.grounded
        assert turn.reply.source_ids == ()
        assert "저녁 8시" not in turn.display_text
        assert len(store.get_history(state, "C01")) == 1
        assert "retry_attempted=False provider_failed=True" in caplog.text
        assert verifier.call_count == (2 if kind == "semantic_recursive" else 1)
    generator.assert_called_once()
    assert state.model_dump() == before
    assert SECRET not in caplog.text


@pytest.mark.parametrize("stage", ["generation", "validation", "normal_rejection"])
def test_approved_fallback_and_normal_rejection_retry(
    relation_plan, generative_environment, stage, caplog,
):
    state, plan, responses, response, _ = relation_plan
    _, store, prepare, generator, verifier, _ = generative_environment
    store.select_npc(state, "C08")
    prepare.return_value = NPCChatRAGResult("C08", (), plan)
    generator.return_value = proposal(response, response.text)
    if stage == "generation":
        generator.side_effect = failure()
    elif stage == "validation":
        verifier.side_effect = failure()
    else:
        verifier.return_value = '{"segments":["REJECTED"],"overall":"REJECT"}'
    turn = runtime.run_npc_chat(
        "신기범과 무슨 사이인가요?", state=state, session_store=store,
        resources=SimpleNamespace(approved_responses=responses),
    )
    assert turn.reply.grounded
    assert turn.display_text == response.text
    assert generator.call_count == (2 if stage == "normal_rejection" else 1)
    assert verifier.call_count == {"generation": 0, "validation": 1, "normal_rejection": 2}[stage]
    assert "NPC_APPROVED_CLAIM_FALLBACK" in caplog.text
    assert SECRET not in caplog.text


@pytest.mark.parametrize("error,code", [
    (failure(), "PROVIDER_TIMEOUT"),
    (ValueError(SECRET), "INVALID_RELEVANCE_RESPONSE"),
])
def test_relevance_failure_is_closed_and_safe(monkeypatch, caplog, error, code):
    provider = Mock(side_effect=error)
    monkeypatch.setattr(relevance, "generate_response", provider)
    result = relevance.judge_reply_relevance(
        "피해자와 어떤 관계였나요?", make_reply(), [],
        context=make_context(), current_revision=2,
    )
    assert result is relevance.RelevanceDecision.REJECT
    provider.assert_called_once()
    assert f"code={code}" in caplog.text
    assert SECRET not in caplog.text


def test_quota_atomic_structured_snapshots(quota_db, caplog):
    caplog.set_level(logging.INFO, logger="crimescene.chat.llm_quota")
    def reserve(_):
        try:
            reserve_openai_call([{"role": "user", "content": SECRET}])
            return True
        except QuotaError:
            return False
    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(reserve, range(20)))
    assert sum(results) == count(quota_db) == 3
    records = [r for r in caplog.records if hasattr(r, "quota_outcome")]
    accepted = [r for r in records if r.quota_outcome == "RESERVED"]
    rejected = [r for r in records if r.quota_outcome == "REJECTED"]
    assert sorted(r.daily_used for r in accepted) == [1, 2, 3]
    assert len(rejected) == 17
    assert all(r.daily_used == 3 and r.daily_remaining == 0 for r in rejected)
    assert all(r.total_remaining == 5 - r.total_used for r in records)
    assert all(r.daily_limit == 3 and r.total_limit == 5 for r in records)
    assert SECRET not in caplog.text
    assert str(quota_db) not in caplog.text


def test_quota_total_rejection_reports_persisted_usage(quota_db, caplog):
    reserve_openai_call([{"role": "user", "content": SECRET}])
    with sqlite3.connect(quota_db) as conn:
        conn.execute("INSERT INTO daily_usage VALUES (?, ?)", ("2000-01-01", 4))
    with pytest.raises(QuotaError) as caught:
        reserve_openai_call([{"role": "user", "content": SECRET}])
    assert caught.value.code == "LOCAL_TOTAL_QUOTA_EXCEEDED"
    record = next(r for r in caplog.records if hasattr(r, "quota_outcome"))
    assert record.quota_outcome == "REJECTED"
    assert (record.daily_used, record.daily_remaining) == (1, 2)
    assert (record.total_used, record.total_remaining) == (5, 0)
    assert count(quota_db) == 5


def test_failed_quota_write_never_logs_reservation(quota_db, caplog):
    caplog.set_level(logging.INFO, logger="crimescene.chat.llm_quota")
    with sqlite3.connect(quota_db) as conn:
        conn.execute("CREATE TABLE daily_usage(day TEXT PRIMARY KEY, calls INTEGER NOT NULL)")
        conn.execute("CREATE TRIGGER reject_reservation BEFORE INSERT ON daily_usage "
                     "BEGIN SELECT RAISE(ABORT, 'PRIVATE_DATABASE_DETAIL'); END")
    with pytest.raises(QuotaError) as caught:
        reserve_openai_call([{"role": "user", "content": SECRET}])
    assert caught.value.code == "LOCAL_QUOTA_UNAVAILABLE"
    assert count(quota_db) == 0
    assert "outcome=RESERVED" not in caplog.text
    assert "PRIVATE_DATABASE_DETAIL" not in caplog.text


def test_relevance_runtime_provider_failure_no_retry(environment, monkeypatch, caplog):
    from crimescene.chat import npc_semantic_router as router
    from crimescene.chat.npc_session import NPCSessionStore
    from crimescene.scenario.schemas.game_state import GamePhase
    from test_npc_chat_runtime import valid_llm_output
    monkeypatch.setenv("CRIMESCENE_ENABLE_SEMANTIC_DIALOGUE", "true")
    monkeypatch.setattr(router, "generate_response", Mock(return_value="RELATIONSHIP"))
    judge = Mock(side_effect=failure())
    monkeypatch.setattr(relevance, "generate_response", judge)
    state, _, _ = environment
    state = state.model_copy(update={
        "content_version": "case001_1120", "phase": GamePhase.INVESTIGATION,
    })
    store = NPCSessionStore()
    store.select_npc(state, "C01")
    generator = Mock(return_value=valid_llm_output())
    turn = runtime.run_npc_chat(
        "피해자와 무슨 관계인가요?", state=state, session_store=store,
        resources=None, generate=generator,
    )
    assert not turn.reply.grounded
    assert turn.reply.source_ids == ()
    generator.assert_called_once()
    judge.assert_called_once()
    assert "NPC_RELEVANCE_FAILURE kind=LLMProviderError code=PROVIDER_TIMEOUT" in caplog.text
    assert SECRET not in caplog.text


@pytest.mark.parametrize("status,code", [
    (503, "LOCAL_DAILY_QUOTA_EXCEEDED"),
    (503, "PROVIDER_INSUFFICIENT_QUOTA"),
    (504, "PROVIDER_TIMEOUT"),
    (502, "PROVIDER_SERVER_ERROR"),
])
def test_http_error_contract(tmp_path, monkeypatch, caplog, status, code):
    import crimescene.api.app as api
    from test_issue63_chat_api import make_app, start_game
    app, repository = make_app(tmp_path)
    app.state.dialogue_resources = NPCRAGResources(
        personas={}, qdrant_client=Mock(), neo4j_driver=Mock(),
        embedder=Mock(), encoder=Mock(), trusted_records=(), documents=(),
        npc_cards=(), registry=(), trusted_edges=(), evidence_rules={},
        evaluator=Mock(),
    )
    app.state.dialogue_policies = {}
    safe_message = "AI 서비스에 연결할 수 없습니다."
    execute = Mock(side_effect=LLMProviderError(safe_message, status_code=status, code=code))
    monkeypatch.setattr(api.AgentOrchestrator, "execute", execute)
    with TestClient(app) as client:
        session = start_game(client)
        response = client.post(f"/api/games/{session}/characters/C01/select")
        assert response.status_code == 200
        before = repository.load_state(session).model_dump()
        response = client.post(f"/api/games/{session}/chat", json={"question": SECRET})
        assert response.status_code == status
        assert response.json() == {"detail": safe_message}
        assert repository.load_state(session).model_dump() == before
        assert client.get(f"/api/games/{session}/chats/C01").json()["messages"] == []
    execute.assert_called_once()
    assert f"NPC_HTTP_PROVIDER_FAILURE code={code} status_code={status}" in caplog.text
    assert SECRET not in caplog.text
