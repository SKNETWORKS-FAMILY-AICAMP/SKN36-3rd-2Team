"""Expanded runtime operational health endpoints."""

from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


def parse_cors_origins(value: str | None) -> list[str] | None:
    """Return explicit origins; None retains development defaults."""
    if value is None:
        return None

    origins = []

    for origin in value.split(","):
        origin = origin.strip()

        if not origin:
            continue

        parsed = urlsplit(origin)

        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path
            or parsed.query
            or parsed.fragment
            or "*" in origin
            or any(char.isspace() for char in origin)
        ):
            raise ValueError("Invalid CORS origin")

        # Validate port syntax and range.
        _ = parsed.port

        if origin not in origins:
            origins.append(origin)

    return origins


def register_operational_health(app: FastAPI) -> None:
    """Expose operational status without private runtime details."""

    @app.get("/health/live", include_in_schema=False)
    def liveness():
        return JSONResponse(
            {"status": "ok"},
            headers={"Cache-Control": "no-store"},
        )

    @app.get("/health/ready", include_in_schema=False)
    def readiness(request: Request):
        ready = (
            getattr(
                request.app.state,
                "expanded_runtime_ready",
                False,
            ) is True
        )

        return JSONResponse(
            {"status": "ready" if ready else "not_ready"},
            status_code=200 if ready else 503,
            headers={"Cache-Control": "no-store"},
        )
