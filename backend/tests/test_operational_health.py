"""Issue #185 - Operational health and CORS contracts."""

import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from crimescene.api.operational_health import (
    parse_cors_origins,
    register_operational_health,
)


@pytest.fixture
def app():
    application = FastAPI()
    application.state.expanded_runtime_ready = False

    register_operational_health(application)

    return application


def test_liveness(app):
    with TestClient(app) as client:
        response = client.get("/health/live")

        assert response.status_code == 200
        assert response.json() == {"status": "ok"}
        assert response.headers["cache-control"] == "no-store"


def test_readiness_before_startup(app):
    with TestClient(app) as client:
        response = client.get("/health/ready")

        assert response.status_code == 503
        assert response.json() == {"status": "not_ready"}


def test_readiness_after_startup(app):
    app.state.expanded_runtime_ready = True

    with TestClient(app) as client:
        response = client.get("/health/ready")

        assert response.status_code == 200
        assert response.json() == {"status": "ready"}


def test_readiness_after_shutdown(app):
    app.state.expanded_runtime_ready = True

    with TestClient(app) as client:
        assert client.get("/health/ready").status_code == 200

        app.state.expanded_runtime_ready = False

        assert client.get("/health/ready").status_code == 503


def test_health_excluded_from_game_openapi(app):
    assert "/health/live" not in app.openapi()["paths"]
    assert "/health/ready" not in app.openapi()["paths"]


def test_cors_default():
    assert parse_cors_origins(None) is None


def test_same_origin_only():
    assert parse_cors_origins("") == []


def test_explicit_origins():
    assert parse_cors_origins(
        "https://example.com, https://example.org"
    ) == [
        "https://example.com",
        "https://example.org",
    ]


def test_duplicate_origins():
    assert parse_cors_origins(
        "https://example.com,https://example.com"
    ) == ["https://example.com"]


@pytest.mark.parametrize(
    "value",
    [
        "*",
        "https://*.example.com",
        "https://example.com/path",
        "https://user:pass@example.com",
        "https://example.com?key=value",
        "https://example.com#fragment",
        "https://example.com:99999",
        "file:///etc/passwd",
        "not-an-origin",
    ],
)
def test_invalid_origin_rejected(value):
    with pytest.raises(ValueError):
        parse_cors_origins(value)
