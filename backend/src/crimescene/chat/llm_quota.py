"""Persistent OpenAI request quota for public operation."""

import logging
import os
import sqlite3

from contextlib import closing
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


def reserve_openai_call(
    messages: list[dict[str, str]],
) -> None:
    raw_path = os.getenv("CRIMESCENE_OPENAI_QUOTA_DB", "")

    keys = (
        "CRIMESCENE_OPENAI_DAILY_CALLS",
        "CRIMESCENE_OPENAI_TOTAL_CALLS",
        "CRIMESCENE_OPENAI_MAX_INPUT_BYTES",
    )

    raw_limits = [os.getenv(key) for key in keys]

    # Preserve existing development behavior when not configured.
    if not raw_path and all(value is None for value in raw_limits):
        return

    try:
        if not raw_path or any(value is None for value in raw_limits):
            raise ValueError("Incomplete quota configuration")

        daily, total, max_bytes = map(int, raw_limits)

        if not 1 <= daily <= total <= 1_000_000:
            raise ValueError("Invalid call limits")

        if not 1024 <= max_bytes <= 1024**2:
            raise ValueError("Invalid input limit")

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
