import json

import httpx
import pytest

from crimescene.chat import detective_ollama as service


@pytest.fixture(autouse=True)
def enable_ollama(monkeypatch):
    monkeypatch.setenv(
        "CRIMESCENE_DETECTIVE_OLLAMA_ENABLED", "1"
    )


@pytest.fixture
def context():
    return {
        "chapter": "CH01",
        "evidence": [{
            "id": "E01",
            "title": "신기범 일정표",
            "body": "20:10 윤태식과 신고 전 상의 예정",
        }],
        "testimonies": [],
    }


def mock_provider(monkeypatch, handler):
    real_client = httpx.Client

    def factory(**kwargs):
        return real_client(
            transport=httpx.MockTransport(handler),
            **kwargs,
        )

    monkeypatch.setattr(
        service.httpx, "Client", factory
    )


def test_valid_provider_response(monkeypatch, context):
    def handler(request):
        assert str(request.url) == service.URL

        payload = json.loads(request.content)

        assert payload["model"] == "qwen3:1.7b"
        assert payload["think"] is False
        assert payload["options"]["num_thread"] == 1
        assert payload["options"]["num_predict"] == 192
        assert payload["stream"] is False
        assert payload["format"]["type"] == "object"
        assert payload["options"]["temperature"] == 0.0

        messages = payload["messages"]
        data = json.loads(messages[-1]["content"])

        assert data["question"] == "E01을 분석해 주세요"
        assert data["investigation"]["records"][0]["id"] == "E01"

        return httpx.Response(200, json={
            "done": True,
            "done_reason": "stop",
            "message": {
                "content": json.dumps({
                    "mode": "review",
                    "refs": ["R1"],
                })
            },
        })

    mock_provider(monkeypatch, handler)

    result = service.generate_reply(
        context, "E01을 분석해 주세요"
    )

    assert result["evidenceIds"] == ["E01"]
    assert result["model"] == "qwen3:1.7b"
    assert "예정" in result["answer"]


@pytest.mark.parametrize("answer,reason", [
    ("", "stop"),
    ("Okay, let's analyze 윤태식.", "stop"),
    ("<think>내부 추론</think> 답변입니다.", "stop"),
    ("E99를 확인해 주세요.", "stop"),
    ("조사가 필요합니다.", "length"),
    ("This is an English answer.", "stop"),
])
def test_invalid_provider_response(
    monkeypatch, context, answer, reason
):
    def handler(request):
        return httpx.Response(200, json={
            "done": True,
            "done_reason": reason,
            "message": {"content": answer},
        })

    mock_provider(monkeypatch, handler)

    with pytest.raises(service.DetectiveChatError) as error:
        service.generate_reply(context, "일정표 분석")

    assert error.value.status_code == 502


def test_provider_timeout(monkeypatch, context):
    def handler(request):
        raise httpx.ReadTimeout(
            "timeout", request=request
        )

    mock_provider(monkeypatch, handler)

    with pytest.raises(service.DetectiveChatError) as error:
        service.generate_reply(context, "일정표 분석")

    assert error.value.status_code == 504


def test_provider_unavailable(monkeypatch, context):
    def handler(request):
        return httpx.Response(503)

    mock_provider(monkeypatch, handler)

    with pytest.raises(service.DetectiveChatError) as error:
        service.generate_reply(context, "일정표 분석")

    assert error.value.status_code == 503


@pytest.mark.parametrize("question", [
    "E30을 알려줘",
    "E99는 어떤 증거야?",
    "E01과 E26을 비교해 줘",
])
def test_unavailable_evidence_no_inference(
    monkeypatch, context, question
):
    def forbidden(request):
        pytest.fail("Unavailable evidence triggered inference")

    mock_provider(monkeypatch, forbidden)

    result = service.generate_reply(context, question)

    assert result["evidenceIds"] == []
    assert "분석할 수 없는 증거" in result["answer"]


def test_current_question_priority(context):
    context["evidence"].append({
        "id": "E02",
        "title": "다른 증거",
        "body": "다른 조사 내용",
    })

    selected = service.select_context(
        context,
        "E02를 분석해 주세요",
        previous_questions="E01 일정표",
    )

    assert selected["records"][0]["id"] == "E02"


def test_korean_evidence_id_extraction():
    assert service.extract_ids(
        "E01을 C01에게 제시하고 E02와 비교"
    ) == {"E01", "C01", "E02"}
