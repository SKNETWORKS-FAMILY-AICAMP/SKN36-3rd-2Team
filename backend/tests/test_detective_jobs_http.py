import time
from threading import Event

import pytest

from fastapi.testclient import TestClient

from crimescene.chat import detective_ollama
from crimescene.chat.detective_jobs import DetectiveJobStore
from test_expanded_ending_http import runtime, prepare


@pytest.fixture
def game(runtime, monkeypatch):
    prepare(runtime, full=False)
    monkeypatch.setenv(
        "CRIMESCENE_DETECTIVE_OLLAMA_ENABLED", "1"
    )
    return runtime


def base(sid):
    return f"/api/games/{sid}/detective"


def fake_reply(context, question, *, history=None):
    return {
        "answer": "일정표를 확인해 주세요.",
        "evidenceIds": ["E01"],
        "model": "qwen3:1.7b",
    }


def wait_job(client, sid):
    deadline = time.monotonic() + 5

    while time.monotonic() < deadline:
        response = client.get(
            base(sid) + "/conversation"
        )

        assert response.status_code == 200

        data = response.json()

        if (
            data["job"]
            and data["job"]["status"] != "running"
        ):
            return data

        time.sleep(0.02)

    pytest.fail("Detective job timeout")


def test_job_success(game, monkeypatch):
    _, client, repository, sid, _ = game

    monkeypatch.setattr(
        detective_ollama, "generate_reply", fake_reply
    )

    before = repository.load_state(sid)

    response = client.post(
        base(sid) + "/jobs",
        json={"question": "E01 분석"},
    )

    assert response.status_code == 202

    result = wait_job(client, sid)

    assert result["job"]["status"] == "succeeded"
    assert len(result["turns"]) == 1
    assert result["turns"][0]["question"] == "E01 분석"
    assert result["turns"][0]["evidenceIds"] == ["E01"]
    assert repository.load_state(sid) == before


def test_conversation_context(game, monkeypatch):
    _, client, _, sid, _ = game
    received = []

    def generate(context, question, *, history=None):
        received.append(history)
        return fake_reply(context, question)

    monkeypatch.setattr(
        detective_ollama, "generate_reply", generate
    )

    for question in ["E01 분석", "그럼 다음에는요?"]:
        response = client.post(
            base(sid) + "/jobs",
            json={"question": question},
        )

        assert response.status_code == 202
        assert wait_job(
            client, sid
        )["job"]["status"] == "succeeded"

    assert received[0] == []
    assert received[1][0]["question"] == "E01 분석"


def test_unauthorized_access(game):
    app, _, _, sid, _ = game

    with TestClient(app) as outsider:
        result = outsider.get(
            base(sid) + "/conversation"
        )

        assert result.status_code in (403, 404)

        result = outsider.post(
            base(sid) + "/jobs",
            json={"question": "증거 분석"},
        )

        assert result.status_code in (403, 404)


def test_concurrent_limit(game, monkeypatch):
    _, client, _, sid, _ = game
    gate = Event()

    def slow(context, question, *, history=None):
        assert gate.wait(5)
        return fake_reply(context, question)

    monkeypatch.setattr(
        detective_ollama, "generate_reply", slow
    )

    try:
        response = client.post(
            base(sid) + "/jobs",
            json={"question": "첫 질문"},
        )

        assert response.status_code == 202

        second = client.post(
            base(sid) + "/jobs",
            json={"question": "두 번째 질문"},
        )

        assert second.status_code == 429

    finally:
        gate.set()

    assert wait_job(
        client, sid
    )["job"]["status"] == "succeeded"


def test_provider_error(game, monkeypatch):
    _, client, _, sid, _ = game

    def failed(*args, **kwargs):
        raise detective_ollama.DetectiveChatError(
            "응답 시간 초과", 504
        )

    monkeypatch.setattr(
        detective_ollama, "generate_reply", failed
    )

    response = client.post(
        base(sid) + "/jobs",
        json={"question": "증거 분석"},
    )

    assert response.status_code == 202

    result = wait_job(client, sid)

    assert result["job"]["status"] == "failed"
    assert result["job"]["error"] == "응답 시간 초과"
    assert result["turns"] == []


def test_disabled_jobs(game, monkeypatch):
    _, client, _, sid, _ = game

    monkeypatch.setenv(
        "CRIMESCENE_DETECTIVE_OLLAMA_ENABLED", "0"
    )

    status = client.get(base(sid) + "/conversation")
    assert status.json()["enabled"] is False

    response = client.post(
        base(sid) + "/jobs",
        json={"question": "증거 분석"},
    )

    assert response.status_code == 503


def test_store_scope_isolation(monkeypatch):
    store = DetectiveJobStore()

    monkeypatch.setattr(
        detective_ollama, "generate_reply", fake_reply
    )

    store.start(
        session_id="session-a",
        scope=("CH01", False),
        question="E01 분석",
        context={},
        validate=lambda: None,
    )

    deadline = time.monotonic() + 5

    while time.monotonic() < deadline:
        data = store.read("session-a", ("CH01", False))

        if data["job"]["status"] == "succeeded":
            break

        time.sleep(0.02)
    else:
        pytest.fail("Job timeout")

    assert len(data["turns"]) == 1

    assert store.read(
        "session-b", ("CH01", False)
    )["turns"] == []

    assert store.read(
        "session-a", ("CH02", False)
    )["turns"] == []

    assert store.read(
        "session-a", ("CH01", True)
    )["turns"] == []


def test_stale_result_not_saved(monkeypatch):
    store = DetectiveJobStore()
    calls = []

    def validate():
        calls.append(True)
        if len(calls) > 1:
            raise detective_ollama.DetectiveChatError(
                "수사 상태 변경", 409
            )

    monkeypatch.setattr(
        detective_ollama, "generate_reply", fake_reply
    )

    store.start(
        session_id="session-a",
        scope=("CH01", False),
        question="E01 분석",
        context={},
        validate=validate,
    )

    deadline = time.monotonic() + 5

    while time.monotonic() < deadline:
        data = store.read("session-a", ("CH01", False))

        if data["job"]["status"] == "failed":
            break

        time.sleep(0.02)
    else:
        pytest.fail("Job timeout")

    assert data["turns"] == []
    assert data["job"]["error"] == "수사 상태 변경"
