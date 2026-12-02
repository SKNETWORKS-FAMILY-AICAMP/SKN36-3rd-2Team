"""Persistent OpenAI request quota for public operation."""

import os
import sqlite3

from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path


class QuotaError(RuntimeError):
    """Quota exhausted or unavailable."""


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
            raise QuotaError("Input limit exceeded")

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
                    raise QuotaError("Daily quota exceeded")

                if total_used >= total:
                    raise QuotaError("Total quota exceeded")

                conn.execute("""
                    INSERT INTO daily_usage(day, calls)
                    VALUES (?, 1)
                    ON CONFLICT(day)
                    DO UPDATE SET calls = calls + 1
                """, (day,))

    except (sqlite3.Error, OSError, ValueError, TypeError) as exc:
        # A broken configured quota must never permit a paid request.
        raise QuotaError("Quota unavailable") from exc
