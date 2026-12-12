import pytest

from fastapi.testclient import TestClient

from crimescene.chat import detective_ollama
from test_expanded_ending_http import runtime, prepare


def endpoint(sid):
    return f"/api/games/{sid}/detective/chat"


def guidance_endpoint(sid):
    return f"/api/games/{sid}/detective/guidance"


@pytest.fixture
def prepared(runtime, monkeypatch):
    prepare(runtime, full=False)

    monkeypatch.setenv(
        "CRIMESCENE_DETECTIVE_OLLAMA_ENABLED", "1"
    )

    return runtime


def test_owned_chat_is_read_only(prepared, monkeypatch):
    _, client, repository, sid, _ = prepared
    before = repository.load_state(sid)

    def fake(context, question):
        assert question == "E01 분석해 주세요"
        assert "E01" in {
            item["id"] for item in context["evidence"]
        }
        assert "E17" not in {
            item["id"] for item in context["evidence"]
        }

        return {
            "answer": "일정표를 먼저 확인해 주세요.",
            "evidenceIds": ["E01"],
            "model": "qwen3:1.7b",
        }

    monkeypatch.setattr(
        detective_ollama, "generate_reply", fake
    )

    result = client.post(
        endpoint(sid),
        json={"question": "E01 분석해 주세요"},
    )

    assert result.status_code == 200
    assert result.json()["evidenceIds"] == ["E01"]
    assert repository.load_state(sid) == before


def test_unauthorized_session(prepared, monkeypatch):
    app, _, _, sid, _ = prepared

    def forbidden(*args):
        pytest.fail("Unauthorized inference")

    monkeypatch.setattr(
        detective_ollama, "generate_reply", forbidden
    )

    with TestClient(app) as outsider:
        result = outsider.post(
            endpoint(sid), json={"question": "증거 분석"}
        )

    assert result.status_code in (403, 404)


@pytest.mark.parametrize(
    "payload",
    [
        {"question": ""},
        {"question": "   "},
        {"question": "x" * 301},
        {"question": "질문", "model": "openai"},
        {"question": "질문", "context": {"secret": True}},
    ],
)
def test_invalid_payload(prepared, payload):
    _, client, _, sid, _ = prepared

    result = client.post(endpoint(sid), json=payload)

    assert result.status_code == 422


def test_disabled(prepared, monkeypatch):
    _, client, _, sid, _ = prepared

    monkeypatch.setenv(
        "CRIMESCENE_DETECTIVE_OLLAMA_ENABLED", "0"
    )

    result = client.post(
        endpoint(sid), json={"question": "증거 분석"}
    )

    assert result.status_code == 503


def test_rule_guidance_survives_ollama_disabled(prepared, monkeypatch):
    _, client, repository, sid, _ = prepared

    monkeypatch.setenv(
        "CRIMESCENE_DETECTIVE_OLLAMA_ENABLED", "0"
    )

    before = repository.load_state(sid)
    result = client.post(
        guidance_endpoint(sid),
        json={"question": "이제 뭐 해야 해?"},
    )

    assert result.status_code == 200
    assert result.json()["model"] == "rules"
    assert result.json()["answer"]
    assert repository.load_state(sid) == before


def test_rule_guidance_rejects_extra_fields(prepared):
    _, client, _, sid, _ = prepared

    result = client.post(
        guidance_endpoint(sid),
        json={"question": "힌트 줘", "model": "openai"},
    )

    assert result.status_code == 422


def test_rule_guidance_rejects_blank_question(prepared):
    _, client, _, sid, _ = prepared

    result = client.post(
        guidance_endpoint(sid),
        json={"question": "   "},
    )

    assert result.status_code == 422


def test_context_limit():
    context = {
        "chapter": "CH01",
        "evidence": [
            {
                "id": f"E{i:02}",
                "title": "증거",
                "body": "가" * 6000,
            }
            for i in range(1, 31)
        ],
        "testimonies": [],
    }

    selected = detective_ollama.select_context(
        context, "E05 분석"
    )

    assert len(
        detective_ollama.encode(selected).encode()
    ) <= detective_ollama.MAX_CONTEXT_BYTES

    ids = {item["id"] for item in selected["records"]}

    assert "E05" in ids
    assert not ids.intersection({"E26", "E30"})


def test_protected_transcript_exclusion():
    context = {
        "chapter": "CH04",
        "evidence": [],
        "testimonies": [{
            "characterId": "C08",
            "messages": [{
                "question": "보호 질문",
                "answer": "보호 답변",
            }],
        }],
        "transcriptsExcluded": True,
    }

    selected = detective_ollama.select_context(
        context, "보호 답변"
    )

    assert selected["records"] == []


def test_busy_model(monkeypatch):
    monkeypatch.setenv(
        "CRIMESCENE_DETECTIVE_OLLAMA_ENABLED", "1"
    )

    context = {
        "chapter": "CH01",
        "evidence": [{
            "id": "E01",
            "title": "일정표",
            "body": "일정 기록",
        }],
        "testimonies": [],
    }

    assert detective_ollama._slot.acquire(False)

    try:
        with pytest.raises(
            detective_ollama.DetectiveChatError
        ) as error:
            detective_ollama.generate_reply(
                context, "일정 분석"
            )

        assert error.value.status_code == 429

    finally:
        detective_ollama._slot.release()
