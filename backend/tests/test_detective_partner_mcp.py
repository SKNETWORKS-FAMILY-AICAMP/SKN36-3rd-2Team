"""Detective MCP SDK integration and authorization tests."""

import asyncio

import pytest
from fastapi import HTTPException, Request
from mcp import Client
from test_expanded_ending_http import runtime, prepare

from crimescene.mcp.detective_partner import (
    create_detective_partner_mcp_server,
)


def invoke(server, name, arguments=None):
    async def run():
        async with Client(
            server,
            raise_exceptions=False,
            cache=None,
        ) as client:
            return await client.call_tool(name, arguments or {})

    return asyncio.run(run())


def owned_request(app, client):
    cookies = "; ".join(
        f"{key}={value}"
        for key, value in client.cookies.items()
    )

    return Request({
        "type": "http",
        "app": app,
        "method": "GET",
        "path": "/",
        "headers": [(b"cookie", cookies.encode())],
    })


def test_real_sdk_progress(runtime):
    prepare(runtime, full=False)

    app, client, repository, sid, _ = runtime
    before = repository.load_state(sid)

    server = app.state.create_owner_scoped_detective_partner_mcp(
        sid, owned_request(app, client)
    )

    result = invoke(server, "get_game_progress")

    assert not result.is_error
    assert result.structured_content["chapter"] == "CH04"
    assert result.structured_content["shareableEvidenceCount"] == 1
    assert repository.load_state(sid) == before


def test_real_sdk_evidence_list(runtime):
    prepare(runtime, full=False)

    app, client, _, sid, _ = runtime

    server = app.state.create_owner_scoped_detective_partner_mcp(
        sid, owned_request(app, client)
    )

    result = invoke(server, "list_collected_evidence")

    assert not result.is_error
    assert result.structured_content["items"] == [
        {"id": "E01", "title": "Test E01"}
    ]


def test_real_sdk_read_evidence(runtime):
    prepare(runtime, full=False)

    app, client, repository, sid, _ = runtime
    before = repository.load_state(sid)

    server = app.state.create_owner_scoped_detective_partner_mcp(
        sid, owned_request(app, client)
    )

    result = invoke(
        server, "read_collected_evidence", {"evidence_id": "E01"}
    )

    assert not result.is_error
    assert result.structured_content["id"] == "E01"
    assert repository.load_state(sid) == before


@pytest.mark.parametrize("eid", ["E17", "E26", "E30", "E99"])
def test_denied_evidence(runtime, eid):
    prepare(runtime, full=False)

    app, client, _, sid, _ = runtime

    server = app.state.create_owner_scoped_detective_partner_mcp(
        sid, owned_request(app, client)
    )

    result = invoke(
        server, "read_collected_evidence", {"evidence_id": eid}
    )

    assert result.is_error


def test_missing_owner_rejected(runtime):
    prepare(runtime, full=False)

    app, _, _, sid, _ = runtime

    request = Request({
        "type": "http",
        "app": app,
        "method": "GET",
        "path": "/",
        "headers": [],
    })

    with pytest.raises(HTTPException) as exc:
        app.state.create_owner_scoped_detective_partner_mcp(
            sid, request
        )

    assert exc.value.status_code == 404


def test_protected_evidence_defense_in_depth():
    server = create_detective_partner_mcp_server(
        lambda: {
            "chapter": "CH04",
            "evidence": [
                {"id": "E26", "title": "Private"},
                {"id": "E30", "title": "Protected"},
            ],
        }
    )

    result = invoke(server, "list_collected_evidence")

    assert not result.is_error
    assert result.structured_content["items"] == []


def test_context_failure_is_sanitized():
    def fail():
        raise RuntimeError("PRIVATE_INTERNAL_SECRET")

    server = create_detective_partner_mcp_server(fail)
    result = invoke(server, "get_game_progress")

    assert result.is_error
    assert "PRIVATE_INTERNAL_SECRET" not in str(result.content)
