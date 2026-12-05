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


from crimescene.chat.llm_turn_budget import track_openai_turn


def test_turn_budget_limits_calls(monkeypatch, openai_mock, caplog):
    import logging

    _, client = openai_mock
    reserve = MagicMock()
    monkeypatch.setattr(llm_client, "reserve_openai_call", reserve)
    monkeypatch.setenv("CRIMESCENE_OPENAI_MAX_CALLS_PER_TURN", "2")

    caplog.set_level(logging.INFO)

    @track_openai_turn
    def run():
        llm_client.generate_response("question")
        llm_client.generate_response("question")

        with pytest.raises(llm_client.LLMProviderError) as caught:
            llm_client.generate_response("question")

        assert caught.value.code == "LOCAL_TURN_BUDGET_EXCEEDED"

    run()

    assert client.chat.completions.create.call_count == 2
    assert reserve.call_count == 2
    assert "sdk_attempts=2" in caplog.text
    assert "prompt_tokens=1800" in caplog.text
    assert "output_tokens=90" in caplog.text
    assert "budget_blocked=1" in caplog.text


def test_turn_budget_resets_between_requests(monkeypatch, openai_mock):
    _, client = openai_mock
    monkeypatch.setattr(
        llm_client, "reserve_openai_call", MagicMock()
    )
    monkeypatch.setenv("CRIMESCENE_OPENAI_MAX_CALLS_PER_TURN", "1")

    @track_openai_turn
    def run():
        llm_client.generate_response("question")

    run()
    run()

    assert client.chat.completions.create.call_count == 2


def test_nested_turn_shares_budget(monkeypatch, openai_mock):
    _, client = openai_mock
    monkeypatch.setattr(
        llm_client, "reserve_openai_call", MagicMock()
    )
    monkeypatch.setenv("CRIMESCENE_OPENAI_MAX_CALLS_PER_TURN", "1")

    @track_openai_turn
    def nested():
        llm_client.generate_response("question")

    @track_openai_turn
    def run():
        nested()

        with pytest.raises(llm_client.LLMProviderError) as caught:
            nested()

        assert caught.value.code == "LOCAL_TURN_BUDGET_EXCEEDED"

    run()

    client.chat.completions.create.assert_called_once()


@pytest.mark.parametrize("value", ["invalid", "0", "33"])
def test_invalid_turn_budget_fails_closed(
    monkeypatch, openai_mock, value
):
    _, client = openai_mock
    reserve = MagicMock()

    monkeypatch.setattr(llm_client, "reserve_openai_call", reserve)
    monkeypatch.setenv("CRIMESCENE_OPENAI_MAX_CALLS_PER_TURN", value)

    @track_openai_turn
    def run():
        llm_client.generate_response("question")

    with pytest.raises(llm_client.LLMProviderError) as caught:
        run()

    assert caught.value.code == "LOCAL_TURN_BUDGET_UNAVAILABLE"

    reserve.assert_not_called()
    client.chat.completions.create.assert_not_called()


def test_failed_provider_attempt_consumes_turn_budget(
    monkeypatch, openai_mock
):
    _, client = openai_mock

    monkeypatch.setattr(
        llm_client, "reserve_openai_call", MagicMock()
    )
    monkeypatch.setenv("CRIMESCENE_OPENAI_MAX_CALLS_PER_TURN", "1")

    client.chat.completions.create.side_effect = (
        openai.APITimeoutError(request=MagicMock())
    )

    @track_openai_turn
    def run():
        with pytest.raises(llm_client.LLMProviderError) as first:
            llm_client.generate_response("question")

        assert first.value.code == "PROVIDER_TIMEOUT"

        with pytest.raises(llm_client.LLMProviderError) as second:
            llm_client.generate_response("question")

        assert second.value.code == "LOCAL_TURN_BUDGET_EXCEEDED"

    run()

    client.chat.completions.create.assert_called_once()


def test_unconfigured_turn_preserves_behavior(monkeypatch, openai_mock):
    _, client = openai_mock

    monkeypatch.setattr(
        llm_client, "reserve_openai_call", MagicMock()
    )
    monkeypatch.delenv(
        "CRIMESCENE_OPENAI_MAX_CALLS_PER_TURN",
        raising=False,
    )

    @track_openai_turn
    def run():
        for _ in range(3):
            llm_client.generate_response("question")

    run()

    assert client.chat.completions.create.call_count == 3


def test_concurrent_openai_limit(monkeypatch, openai_mock):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    _, client = openai_mock
    reserve = MagicMock()

    monkeypatch.setattr(llm_client, "reserve_openai_call", reserve)
    monkeypatch.setenv(
        "CRIMESCENE_OPENAI_MAX_CONCURRENT_CALLS", "1"
    )

    entered = Event()
    release = Event()

    response = client.chat.completions.create.return_value

    def delayed_response(**kwargs):
        entered.set()

        if not release.wait(timeout=5):
            raise AssertionError("Test synchronization timeout")

        return response

    client.chat.completions.create.side_effect = delayed_response

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(
            llm_client.generate_response, "first"
        )

        try:
            assert entered.wait(timeout=5)

            with pytest.raises(llm_client.LLMProviderError) as caught:
                llm_client.generate_response("second")

            assert caught.value.code == (
                "LOCAL_CONCURRENCY_LIMIT_EXCEEDED"
            )
            assert caught.value.status_code == 503

            reserve.assert_called_once()

        finally:
            release.set()

        first.result(timeout=5)

    client.chat.completions.create.side_effect = None

    # A completed request must release its slot.
    llm_client.generate_response("third")

    assert reserve.call_count == 2
    assert client.chat.completions.create.call_count == 2


def test_concurrency_slot_released_after_error(
    monkeypatch, openai_mock
):
    _, client = openai_mock

    monkeypatch.setattr(
        llm_client, "reserve_openai_call", MagicMock()
    )
    monkeypatch.setenv(
        "CRIMESCENE_OPENAI_MAX_CONCURRENT_CALLS", "1"
    )

    client.chat.completions.create.side_effect = (
        openai.APITimeoutError(request=MagicMock())
    )

    with pytest.raises(llm_client.LLMProviderError):
        llm_client.generate_response("first")

    client.chat.completions.create.side_effect = None

    llm_client.generate_response("second")

    assert client.chat.completions.create.call_count == 2


@pytest.mark.parametrize("value", ["invalid", "0", "65"])
def test_invalid_concurrency_limit_fails_closed(
    monkeypatch, openai_mock, value
):
    _, client = openai_mock
    reserve = MagicMock()

    monkeypatch.setattr(
        llm_client, "reserve_openai_call", reserve
    )
    monkeypatch.setenv(
        "CRIMESCENE_OPENAI_MAX_CONCURRENT_CALLS", value
    )

    with pytest.raises(llm_client.LLMProviderError) as caught:
        llm_client.generate_response("question")

    assert caught.value.code == "LOCAL_CONCURRENCY_UNAVAILABLE"

    reserve.assert_not_called()
    client.chat.completions.create.assert_not_called()


def test_integrated_turn_and_session_quota(
    monkeypatch, openai_mock, tmp_path
):
    import sqlite3

    _, client = openai_mock
    db = tmp_path / "quota.sqlite3"

    limits = {
        "CRIMESCENE_OPENAI_QUOTA_DB": str(db),
        "CRIMESCENE_OPENAI_DAILY_CALLS": "10",
        "CRIMESCENE_OPENAI_TOTAL_CALLS": "20",
        "CRIMESCENE_OPENAI_MAX_INPUT_BYTES": "65536",
        "CRIMESCENE_OPENAI_MAX_CALLS_PER_SESSION": "2",
        "CRIMESCENE_OPENAI_MAX_CALLS_PER_TURN": "2",
        "CRIMESCENE_OPENAI_MAX_CONCURRENT_CALLS": "1",
    }

    for key, value in limits.items():
        monkeypatch.setenv(key, value)

    @track_openai_turn
    def run(*, state):
        return llm_client.generate_response("question")

    session_a = SimpleNamespace(session_id="session-a")
    session_b = SimpleNamespace(session_id="session-b")

    run(state=session_a)
    run(state=session_a)

    with pytest.raises(llm_client.LLMProviderError) as caught:
        run(state=session_a)

    assert caught.value.code == "LOCAL_SESSION_QUOTA_EXCEEDED"

    run(state=session_b)

    assert client.chat.completions.create.call_count == 3

    with sqlite3.connect(db) as conn:
        total = conn.execute(
            "SELECT SUM(calls) FROM daily_usage"
        ).fetchone()[0]

        sessions = conn.execute(
            "SELECT calls FROM session_usage ORDER BY calls"
        ).fetchall()

    assert total == 3
    assert sessions == [(1,), (2,)]
