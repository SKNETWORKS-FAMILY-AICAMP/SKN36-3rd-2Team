from datetime import datetime, timezone
import sqlite3
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from crimescene.api.visit_analytics import ROUTE, install_visit_analytics, record_visit, visitor_key


def test_disabled_does_not_create_analytics_db(tmp_path, monkeypatch):
    monkeypatch.delenv("CRIMESCENE_ANALYTICS_VISITS", raising=False)
    path = tmp_path / "visits.sqlite3"
    app = FastAPI()
    install_visit_analytics(app, b"test-secret", path=path)
    with TestClient(app) as client:
        assert client.get(ROUTE).json() == {"enabled": False}
        assert client.post(ROUTE, json={"visitorId": str(uuid4())}).status_code == 404
    assert not path.exists()


def test_enabled_validates_and_deduplicates(tmp_path, monkeypatch):
    monkeypatch.setenv("CRIMESCENE_ANALYTICS_VISITS", "1")
    monkeypatch.setenv("CRIMESCENE_ANALYTICS_VISITS_END_UTC", "2099-01-01T00:00:00+00:00")
    path = tmp_path / "visits.sqlite3"
    app = FastAPI()
    install_visit_analytics(app, b"test-secret", path=path)
    visitor = str(uuid4())
    with TestClient(app) as client:
        assert client.get(ROUTE).json() == {"enabled": True}
        assert client.post(ROUTE, json={"visitorId": "bad"}).status_code == 422
        assert client.post(ROUTE, json={"visitorId": visitor, "timestamp": 0}).status_code == 422
        for _ in range(2):
            response = client.post(ROUTE, json={"visitorId": visitor})
            assert response.status_code == 200
            assert "no-store" in response.headers["cache-control"]
    with sqlite3.connect(path) as db:
        rows = db.execute("SELECT visitor_hash FROM hourly_visitors").fetchall()
    assert rows == [(visitor_key(b"test-secret", visitor),)]
    assert visitor.encode() not in path.read_bytes()


def test_hourly_counts(tmp_path):
    path = tmp_path / "visits.sqlite3"
    key = visitor_key(b"test-secret", str(uuid4()))
    record_visit(path, key, datetime(2026, 12, 10, 13, 30, tzinfo=timezone.utc))
    record_visit(path, key, datetime(2026, 12, 10, 13, 45, tzinfo=timezone.utc))
    record_visit(path, key, datetime(2026, 12, 10, 14, 0, tzinfo=timezone.utc))
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT COUNT(*), COUNT(DISTINCT visitor_hash) FROM hourly_visitors").fetchone() == (2, 1)
