"""Opt-in first-party browser analytics, isolated from gameplay state."""
import hashlib
import hmac
import logging
import os
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

from fastapi import FastAPI, HTTPException, Response
from pydantic import BaseModel, ConfigDict

LOG = logging.getLogger(__name__)
PATH = Path("/var/lib/case001/game/visitor-analytics.sqlite3")
ROUTE = "/api/games/analytics/visit"


class VisitRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    visitorId: str


def visitor_key(secret: bytes, value: str) -> str:
    if not re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}", value):
        raise ValueError("Invalid visitor ID")
    return hmac.new(secret, b"case001-analytics-v1\x00" + UUID(value).bytes, hashlib.sha256).hexdigest()


def record_visit(path: Path, visitor_hash: str, now: datetime) -> None:
    if path.is_symlink():
        raise OSError("Unsafe analytics path")
    utc = now.astimezone(timezone.utc)
    hour = utc.replace(minute=0, second=0, microsecond=0).isoformat()
    with closing(sqlite3.connect(path, timeout=1)) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS hourly_visitors (
            hour_utc TEXT NOT NULL, visitor_hash TEXT NOT NULL,
            first_seen_utc TEXT NOT NULL,
            PRIMARY KEY (hour_utc, visitor_hash)
        )""")
        # Bound the growth of this public, best-effort endpoint.
        # Existing keys are idempotent even if the cap is reached.
        db.execute("""INSERT OR IGNORE INTO hourly_visitors
            (hour_utc, visitor_hash, first_seen_utc)
            SELECT ?, ?, ? WHERE (SELECT COUNT(*) FROM hourly_visitors
            WHERE hour_utc = ?) < 10000""",
            (hour, visitor_hash, utc.isoformat(), hour))


def install_visit_analytics(app: FastAPI, secret: bytes, *, path: Path = PATH) -> None:
    def enabled() -> bool:
        if os.getenv("CRIMESCENE_ANALYTICS_VISITS", "") != "1":
            return False
        try:
            end = datetime.fromisoformat(os.environ["CRIMESCENE_ANALYTICS_VISITS_END_UTC"])
            return end.tzinfo is not None and datetime.now(timezone.utc) < end
        except (KeyError, ValueError):
            return False

    @app.get(ROUTE, include_in_schema=False)
    def analytics_status(response: Response):
        response.headers["Cache-Control"] = "private, no-store"
        return {"enabled": enabled()}

    @app.post(ROUTE, include_in_schema=False)
    def analytics_visit(body: VisitRequest, response: Response):
        response.headers["Cache-Control"] = "private, no-store"
        if not enabled():
            raise HTTPException(404, "Analytics unavailable")
        try:
            key = visitor_key(secret, body.visitorId)
        except ValueError:
            raise HTTPException(422, "Invalid visitor ID") from None
        try:
            record_visit(path, key, datetime.now(timezone.utc))
        except (OSError, sqlite3.Error):
            LOG.warning("VISITOR_ANALYTICS_WRITE_FAILED")
            raise HTTPException(503, "Analytics unavailable") from None
        return {"recorded": True}
