"""API 네트워크 요청 없이 OpenAI 공급자 분기와 JSON 계약을 검증합니다."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import openai
import pytest
from pydantic import SecretStr

from crimescene.chat import llm_client


@pytest.fixture
def openai_mock(monkeypatch):
    client = MagicMock()
    client.chat.completions.create.return_value = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content='{"quotes":[]}'))],
        usage=SimpleNamespace(prompt_tokens=900, completion_tokens=45),
    )
    cls = MagicMock(return_value=client)
    monkeypatch.setattr(openai, "OpenAI", cls)
    monkeypatch.setattr(llm_client.settings, "llm_provider", "openai")
    monkeypatch.setattr(llm_client.settings, "openai_model", "gpt-5.6-luna")
    monkeypatch.setattr(
        llm_client.settings, "openai_api_key", SecretStr("test-only-key")
    )
    return cls, client


def test_openai_npc_json_preserves_existing_interface(openai_mock):
    cls, client = openai_mock
    raw = llm_client.generate_npc_json(
        [
            {"role": "system", "content": "JSON 인용만 반환하세요."},
            {"role": "user", "content": "자료를 인용하세요."},
        ]
    )
    assert raw == '{"quotes":[]}'
    kwargs = client.chat.completions.create.call_args.kwargs
    assert kwargs["model"] == "gpt-5.6-luna"
    assert kwargs["reasoning_effort"] == "none"
    assert kwargs["store"] is False
    assert kwargs["response_format"]["type"] == "json_schema"
    assert kwargs["response_format"]["json_schema"]["strict"] is True
    assert kwargs["max_completion_tokens"] >= 256
    assert cls.call_args.kwargs["max_retries"] == 0


def test_openai_plain_response(openai_mock):
    _, client = openai_mock
    client.chat.completions.create.return_value.choices[
        0
    ].message.content = "확인되지 않았습니다."
    answer = llm_client.generate_response("사망 시각은?", "확인된 사실만 답하세요.")
    assert answer == "확인되지 않았습니다."
    assert "response_format" not in client.chat.completions.create.call_args.kwargs


def test_missing_api_key_rejected_before_network(monkeypatch, openai_mock):
    _, client = openai_mock
    monkeypatch.setattr(llm_client.settings, "openai_api_key", SecretStr(""))
    with pytest.raises(llm_client.LLMProviderError, match="OPENAI_API_KEY"):
        llm_client.generate_npc_json(
            [
                {"role": "system", "content": "JSON을 반환하세요."},
                {"role": "user", "content": "질문입니다."},
            ]
        )
    client.chat.completions.create.assert_not_called()


def test_openai_timeout_returns_safe_error(monkeypatch, openai_mock):
    _, client = openai_mock
    client.chat.completions.create.side_effect = openai.APITimeoutError(
        request=MagicMock()
    )
    with pytest.raises(llm_client.LLMProviderError) as exc:
        llm_client.generate_response("질문")
    assert exc.value.status_code == 504
    assert "test-only-key" not in str(exc.value)


def test_unknown_provider_rejected(monkeypatch):
    monkeypatch.setattr(llm_client.settings, "llm_provider", "unknown")
    with pytest.raises(llm_client.LLMProviderError, match="LLM_PROVIDER"):
        llm_client.generate_response("질문")


@pytest.mark.parametrize(
    "error_type,upstream_status,provider_code,expected_code,expected_status",
    [
        (
            "RateLimitError", 429, "insufficient_quota",
            "PROVIDER_INSUFFICIENT_QUOTA", 503,
        ),
        (
            "RateLimitError", 429, "rate_limit_exceeded",
            "PROVIDER_RATE_LIMIT", 503,
        ),
        (
            "RateLimitError", 429, None,
            "PROVIDER_RATE_LIMIT_UNKNOWN", 503,
        ),
        (
            "AuthenticationError", 401, None,
            "PROVIDER_AUTH_ERROR", 502,
        ),
        (
            "PermissionDeniedError", 403, None,
            "PROVIDER_PERMISSION_ERROR", 502,
        ),
        (
            "BadRequestError", 400, None,
            "PROVIDER_REQUEST_ERROR", 502,
        ),
        (
            "InternalServerError", 500, None,
            "PROVIDER_SERVER_ERROR", 502,
        ),
        (
            "InternalServerError", 503, None,
            "PROVIDER_SERVER_ERROR", 502,
        ),
        (
            "APITimeoutError", None, None,
            "PROVIDER_TIMEOUT", 504,
        ),
        (
            "APIConnectionError", None, None,
            "PROVIDER_CONNECTION_ERROR", 503,
        ),
    ],
)
def test_provider_error_classification(
    monkeypatch,
    openai_mock,
    caplog,
    error_type,
    upstream_status,
    provider_code,
    expected_code,
    expected_status,
):
    import httpx

    _, client = openai_mock
    reserve = MagicMock()
    monkeypatch.setattr(
        llm_client, "reserve_openai_call", reserve
    )

    request = httpx.Request(
        "POST", "https://api.openai.com/v1/chat/completions"
    )

    sensitive = "PRIVATE_PROVIDER_ERROR_BODY_123"

    if upstream_status is None:
        if error_type == "APITimeoutError":
            error = openai.APITimeoutError(request=request)
        else:
            error = openai.APIConnectionError(
                message=sensitive,
                request=request,
            )
    else:
        error = getattr(openai, error_type)(
            sensitive,
            response=httpx.Response(
                upstream_status,
                request=request,
            ),
            body={"code": provider_code, "message": sensitive},
        )

    client.chat.completions.create.side_effect = error

    with pytest.raises(llm_client.LLMProviderError) as caught:
        llm_client.generate_response("PRIVATE_USER_PROMPT_123")

    assert caught.value.code == expected_code
    assert caught.value.status_code == expected_status
    assert f"code={expected_code}" in caplog.text

    assert sensitive not in caplog.text
    assert sensitive not in str(caught.value)
    assert "PRIVATE_USER_PROMPT_123" not in caplog.text
    assert "test-only-key" not in caplog.text

    # Classification alone must not introduce retries.
    reserve.assert_called_once()
    client.chat.completions.create.assert_called_once()


@pytest.mark.parametrize(
    "code",
    [
        "LOCAL_DAILY_QUOTA_EXCEEDED",
        "LOCAL_TOTAL_QUOTA_EXCEEDED",
        "INPUT_SIZE_EXCEEDED",
        "LOCAL_QUOTA_UNAVAILABLE",
    ],
)
def test_local_quota_error_propagation(
    monkeypatch, openai_mock, caplog, code
):
    _, client = openai_mock

    reserve = MagicMock(
        side_effect=llm_client.QuotaError(
            "PRIVATE_QUOTA_DETAIL_123",
            code=code,
        )
    )

    monkeypatch.setattr(
        llm_client, "reserve_openai_call", reserve
    )

    with pytest.raises(llm_client.LLMProviderError) as caught:
        llm_client.generate_response("질문")

    assert caught.value.code == code
    assert caught.value.status_code == 503
    assert f"code={code}" in caplog.text

    assert "PRIVATE_QUOTA_DETAIL_123" not in caplog.text
    assert "PRIVATE_QUOTA_DETAIL_123" not in str(caught.value)

    reserve.assert_called_once()
    client.chat.completions.create.assert_not_called()


def test_empty_provider_response(
    monkeypatch, openai_mock, caplog
):
    _, client = openai_mock

    monkeypatch.setattr(
        llm_client, "reserve_openai_call", MagicMock()
    )

    client.chat.completions.create.return_value.choices = []

    with pytest.raises(llm_client.LLMProviderError) as caught:
        llm_client.generate_response("질문")

    assert caught.value.code == "PROVIDER_EMPTY_RESPONSE"
    assert caught.value.status_code == 502
    assert "code=PROVIDER_EMPTY_RESPONSE" in caplog.text
