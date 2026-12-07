"""Request-scoped OpenAI call accounting and optional limits."""

import logging
import os

from contextlib import contextmanager
from contextvars import ContextVar
from threading import Lock
from dataclasses import dataclass
from functools import wraps
from time import perf_counter
from typing import Callable, ParamSpec, TypeVar

from crimescene.chat.llm_quota import (
    QuotaError,
    bind_quota_session,
)

logger = logging.getLogger(__name__)

P = ParamSpec("P")
T = TypeVar("T")


@dataclass
class TurnBudget:
    limit: int | None
    valid: bool
    sdk_attempts: int = 0
    responses: int = 0
    prompt_tokens: int = 0
    output_tokens: int = 0
    usage_missing: int = 0
    blocked: int = 0


_current: ContextVar[TurnBudget | None] = ContextVar(
    "openai_turn_budget", default=None
)


def _configuration() -> tuple[int | None, bool]:
    raw = os.getenv("CRIMESCENE_OPENAI_MAX_CALLS_PER_TURN")

    if raw is None:
        return None, True

    try:
        limit = int(raw)
    except ValueError:
        return None, False

    return (limit, True) if 1 <= limit <= 32 else (None, False)


def track_openai_turn(func: Callable[P, T]) -> Callable[P, T]:
    @wraps(func)
    def wrapped(*args: P.args, **kwargs: P.kwargs) -> T:
        if _current.get() is not None:
            return func(*args, **kwargs)

        limit, valid = _configuration()
        budget = TurnBudget(limit=limit, valid=valid)
        token = _current.set(budget)
        started = perf_counter()

        try:
            state = kwargs.get("state")
            session_id = getattr(state, "session_id", None)

            with bind_quota_session(session_id):
                return func(*args, **kwargs)
        finally:
            _current.reset(token)

            logger.info(
                "NPC_OPENAI_TURN_USAGE sdk_attempts=%s "
                "responses=%s prompt_tokens=%s output_tokens=%s "
                "usage_missing=%s budget_blocked=%s "
                "max_calls=%s wall_sec=%.3f",
                budget.sdk_attempts,
                budget.responses,
                budget.prompt_tokens,
                budget.output_tokens,
                budget.usage_missing,
                budget.blocked,
                (
                    "INVALID" if not budget.valid
                    else budget.limit if budget.limit is not None
                    else "OFF"
                ),
                perf_counter() - started,
            )

    return wrapped


def check_turn_budget() -> None:
    budget = _current.get()

    if budget is None:
        return

    if not budget.valid:
        budget.blocked += 1
        raise QuotaError(
            "Turn budget unavailable",
            code="LOCAL_TURN_BUDGET_UNAVAILABLE",
        )

    if (
        budget.limit is not None
        and budget.sdk_attempts >= budget.limit
    ):
        budget.blocked += 1
        raise QuotaError(
            "Turn call limit exceeded",
            code="LOCAL_TURN_BUDGET_EXCEEDED",
        )


def record_openai_attempt() -> None:
    budget = _current.get()

    if budget is not None:
        budget.sdk_attempts += 1


def record_openai_response(usage: object) -> None:
    budget = _current.get()

    if budget is None:
        return

    budget.responses += 1

    prompt = getattr(usage, "prompt_tokens", None)
    output = getattr(usage, "completion_tokens", None)

    prompt_valid = type(prompt) is int and prompt >= 0
    output_valid = type(output) is int and output >= 0

    if prompt_valid:
        budget.prompt_tokens += prompt

    if output_valid:
        budget.output_tokens += output

    if not prompt_valid or not output_valid:
        budget.usage_missing += 1


# Process-local admission control.
_concurrency_lock = Lock()
_active_calls = 0


@contextmanager
def openai_call_slot():
    global _active_calls

    raw = os.getenv("CRIMESCENE_OPENAI_MAX_CONCURRENT_CALLS")
    limit = None

    if raw is not None:
        try:
            limit = int(raw)
        except ValueError:
            limit = 0

        if not 1 <= limit <= 64:
            raise QuotaError(
                "Concurrency configuration unavailable",
                code="LOCAL_CONCURRENCY_UNAVAILABLE",
            )

    with _concurrency_lock:
        if limit is not None and _active_calls >= limit:
            raise QuotaError(
                "AI service concurrency limit reached",
                code="LOCAL_CONCURRENCY_LIMIT_EXCEEDED",
            )

        _active_calls += 1

    try:
        yield
    finally:
        with _concurrency_lock:
            _active_calls -= 1
