"""Persistent OpenAI request quota for public operation."""

import hashlib
import logging
import os
import sqlite3

from contextlib import closing, contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from pathlib import Path


logger = logging.getLogger(__name__)


class QuotaError(RuntimeError):
    """Quota exhausted or unavailable."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "LOCAL_QUOTA_UNAVAILABLE",
    ) -> None:
        super().__init__(message)
        self.code = code


_quota_session: ContextVar[str | None] = ContextVar(
    "openai_quota_session", default=None
)


@contextmanager
def bind_quota_session(session_id: object):
    # None means no NPC scope; an empty value means invalid NPC scope.
    value = session_id if isinstance(session_id, str) else ""
    token = _quota_session.set(value)

    try:
        yield
    finally:
        _quota_session.reset(token)


def reserve_openai_call(
    messages: list[dict[str, str]],
) -> None:
    raw_path = os.getenv("CRIMESCENE_OPENAI_QUOTA_DB", "")
    raw_session_limit = os.getenv(
        "CRIMESCENE_OPENAI_MAX_CALLS_PER_SESSION"
    )
    session_id = _quota_session.get()

    keys = (
        "CRIMESCENE_OPENAI_DAILY_CALLS",
        "CRIMESCENE_OPENAI_TOTAL_CALLS",
        "CRIMESCENE_OPENAI_MAX_INPUT_BYTES",
    )

    raw_limits = [os.getenv(key) for key in keys]

    # Preserve existing development behavior when not configured.
    if (
        not raw_path
        and all(value is None for value in raw_limits)
        and raw_session_limit is None
    ):
        return

    try:
        if not raw_path or any(value is None for value in raw_limits):
            raise ValueError("Incomplete quota configuration")

        daily, total, max_bytes = map(int, raw_limits)

        if not 1 <= daily <= total <= 1_000_000:
            raise ValueError("Invalid call limits")

        if not 1024 <= max_bytes <= 1024**2:
            raise ValueError("Invalid input limit")

        session_limit = None
        session_key = None

        if raw_session_limit is not None:
            session_limit = int(raw_session_limit)

            if not 1 <= session_limit <= total:
                raise ValueError("Invalid session call limit")

            if session_id is not None:
                if not session_id.strip():
                    raise QuotaError(
                        "Session quota unavailable",
                        code="LOCAL_SESSION_QUOTA_UNAVAILABLE",
                    )

                # Do not persist raw session identifiers.
                session_key = hashlib.sha256(
                    session_id.encode("utf-8")
                ).hexdigest()

        path = Path(raw_path)

        if not path.is_absolute() or path.is_symlink():
            raise ValueError("Invalid quota database path")

        if not path.parent.is_dir():
            raise ValueError("Quota directory missing")

        input_bytes = sum(
            len(item["content"].encode("utf-8"))
            for item in messages
        )

        if input_bytes > max_bytes:
            raise QuotaError(
                "Input limit exceeded",
                code="INPUT_SIZE_EXCEEDED",
            )

        day = datetime.now(timezone.utc).date().isoformat()

        with closing(sqlite3.connect(path, timeout=5)) as conn:
            with conn:
                # Serialize reservations across workers.
                conn.execute("BEGIN IMMEDIATE")

                conn.execute("""
                    CREATE TABLE IF NOT EXISTS daily_usage (
                        day TEXT PRIMARY KEY,
                        calls INTEGER NOT NULL CHECK(calls >= 0)
                    )
                """)

                today = conn.execute(
                    "SELECT calls FROM daily_usage WHERE day = ?",
                    (day,),
                ).fetchone()

                daily_used = today[0] if today else 0

                total_used = conn.execute("""
                    SELECT COALESCE(SUM(calls), 0)
                    FROM daily_usage
                """).fetchone()[0]

                if daily_used >= daily:
                    _log_usage("REJECTED", day, daily_used, total_used, daily, total)
                    raise QuotaError(
                        "Daily quota exceeded",
                        code="LOCAL_DAILY_QUOTA_EXCEEDED",
                    )

                if total_used >= total:
                    _log_usage("REJECTED", day, daily_used, total_used, daily, total)
                    raise QuotaError(
                        "Total quota exceeded",
                        code="LOCAL_TOTAL_QUOTA_EXCEEDED",
                    )

                if session_key is not None:
                    conn.execute("""
                        CREATE TABLE IF NOT EXISTS session_usage (
                            session_key TEXT PRIMARY KEY,
                            calls INTEGER NOT NULL CHECK(calls >= 0)
                        )
                    """)

                    row = conn.execute(
                        "SELECT calls FROM session_usage "
                        "WHERE session_key = ?",
                        (session_key,),
                    ).fetchone()

                    session_used = row[0] if row else 0

                    if session_used >= session_limit:
                        raise QuotaError(
                            "Session call limit exceeded",
                            code="LOCAL_SESSION_QUOTA_EXCEEDED",
                        )

                    conn.execute("""
                        INSERT INTO session_usage(session_key, calls)
                        VALUES (?, 1)
                        ON CONFLICT(session_key)
                        DO UPDATE SET calls = calls + 1
                    """, (session_key,))

                conn.execute("""
                    INSERT INTO daily_usage(day, calls)
                    VALUES (?, 1)
                    ON CONFLICT(day)
                    DO UPDATE SET calls = calls + 1
                """, (day,))

            # Log only after commit, using the snapshot reserved under the lock.
            _log_usage("RESERVED", day, daily_used + 1, total_used + 1, daily, total)

    except (sqlite3.Error, OSError, ValueError, TypeError) as exc:
        # A broken configured quota must never permit a paid request.
        raise QuotaError("Quota unavailable") from exc


def _log_usage(outcome, day, daily_used, total_used, daily_limit, total_limit):
    # Numeric counters only: never include the DB path, messages or credentials.
    fields = {
        "quota_outcome": outcome,
        "quota_day_utc": day,
        "daily_used": daily_used,
        "daily_remaining": max(0, daily_limit - daily_used),
        "daily_limit": daily_limit,
        "total_used": total_used,
        "total_remaining": max(0, total_limit - total_used),
        "total_limit": total_limit,
    }
    logger.log(
        logging.INFO if outcome == "RESERVED" else logging.WARNING,
        "NPC_OPENAI_QUOTA_USAGE outcome=%s day_utc=%s "
        "daily_used=%s daily_remaining=%s daily_limit=%s "
        "total_used=%s total_remaining=%s total_limit=%s",
        *fields.values(),
        extra=fields,
    )
