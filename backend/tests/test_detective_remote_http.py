"""OAuth HTTP and remote MCP integration tests."""

from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from test_expanded_ending_http import runtime, prepare
from crimescene.api.detective_auth import pkce_challenge


ORIGIN = "https://game.example"
CLIENT = "case001-test-client"
REDIRECT = "https://client.example/callback"
ISSUER = "/api/detective/oauth"
MCP = "/api/detective/mcp"
RESOURCE = ORIGIN + MCP

VERIFIER = "a" * 64


@pytest.fixture(autouse=True)
def remote_config(monkeypatch):
    monkeypatch.setenv(
        "CRIMESCENE_DETECTIVE_PUBLIC_ORIGIN", ORIGIN
    )

    monkeypatch.setenv(
        "CRIMESCENE_DETECTIVE_CLIENT_ID", CLIENT
    )

    monkeypatch.setenv(
        "CRIMESCENE_DETECTIVE_REDIRECT_URI", REDIRECT
    )


def authorize_params():
    return {
        "response_type": "code",
        "client_id": CLIENT,
        "redirect_uri": REDIRECT,
        "resource": RESOURCE,
        "scope": "investigation:read",
        "state": "oauth-test-state",
        "code_challenge": pkce_challenge(VERIFIER),
        "code_challenge_method": "S256",
    }


def pair(client, sid):
    response = client.post(
        f"/api/games/{sid}/detective/pair",
        json={"consent": True},
    )

    assert response.status_code == 200, response.text

    return response.json()["pairingCode"]


def authorize(client, pairing):
    response = client.post(
        ISSUER + "/authorize",
        data={
            **authorize_params(),
            "pairing_code": pairing,
        },
        follow_redirects=False,
    )

    assert response.status_code == 303, response.text

    location = urlsplit(response.headers["location"])
    query = parse_qs(location.query)

    assert query["state"] == ["oauth-test-state"]
    assert query["iss"] == [ORIGIN + ISSUER]

    return query["code"][0]


def exchange(client, code, **overrides):
    return client.post(
        ISSUER + "/token",
        data={
            "grant_type": "authorization_code",
            "code": code,
            "client_id": CLIENT,
            "redirect_uri": REDIRECT,
            "resource": RESOURCE,
            "code_verifier": VERIFIER,
            **overrides,
        },
    )


def connect(client, sid):
    response = exchange(
        client,
        authorize(client, pair(client, sid)),
    )

    assert response.status_code == 200, response.text

    return response.json()["access_token"]


def mcp_request(client, token, method, params=None):
    headers = {
        "Host": "game.example",
        "Accept": "application/json, text/event-stream",
        "MCP-Protocol-Version": "2025-11-25",
    }

    if token:
        headers["Authorization"] = "Bearer " + token

    return client.post(
        MCP,
        headers=headers,
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": method,
            "params": params or {},
        },
    )


def test_resource_discovery(runtime):
    _, client, _, _, _ = runtime

    response = client.get(
        "/.well-known/oauth-protected-resource" + MCP
    )

    assert response.status_code == 200
    assert response.json()["resource"] == RESOURCE

    assert response.json()["authorization_servers"] == [
        ORIGIN + ISSUER
    ]


def test_oauth_discovery(runtime):
    _, client, _, _, _ = runtime

    response = client.get(
        "/.well-known/oauth-authorization-server" + ISSUER
    )

    assert response.status_code == 200

    data = response.json()

    assert data["issuer"] == ORIGIN + ISSUER
    assert data["code_challenge_methods_supported"] == ["S256"]


def test_pair_requires_explicit_consent(runtime):
    _, client, _, sid, _ = runtime

    response = client.post(
        f"/api/games/{sid}/detective/pair",
        json={"consent": False},
    )

    assert response.status_code == 422


def test_pair_requires_owner(runtime):
    app, _, _, sid, _ = runtime

    with TestClient(app) as outsider:
        response = outsider.post(
            f"/api/games/{sid}/detective/pair",
            json={"consent": True},
        )

        assert response.status_code == 404


def test_cross_origin_pairing_denied(runtime):
    _, client, _, sid, _ = runtime

    response = client.post(
        f"/api/games/{sid}/detective/pair",
        json={"consent": True},
        headers={"Origin": "https://other.example"},
    )

    assert response.status_code == 403


def test_oauth_form_escapes_state(runtime):
    _, client, _, _, _ = runtime

    response = client.get(
        ISSUER + "/authorize",
        params={
            **authorize_params(),
            "state": '"><script>alert(1)</script>',
        },
    )

    assert response.status_code == 200
    assert "<script>alert(1)</script>" not in response.text
    assert "frame-ancestors 'none'" in response.headers[
        "Content-Security-Policy"
    ]


def test_open_redirect_denied(runtime):
    _, client, _, _, _ = runtime

    response = client.get(
        ISSUER + "/authorize",
        params={
            **authorize_params(),
            "redirect_uri": "https://evil.example/callback",
        },
    )

    assert response.status_code == 400


def test_http_oauth_exchange(runtime):
    _, client, _, sid, _ = runtime

    code = authorize(client, pair(client, sid))

    response = exchange(client, code)

    assert response.status_code == 200
    assert response.json()["scope"] == "investigation:read"

    assert exchange(client, code).status_code == 400


def test_wrong_pkce_http_denied(runtime):
    _, client, _, sid, _ = runtime

    code = authorize(client, pair(client, sid))

    response = exchange(
        client, code, code_verifier="b" * 64
    )

    assert response.status_code == 400


def test_remote_requires_bearer(runtime):
    _, client, _, _, _ = runtime

    response = mcp_request(client, None, "tools/list")

    assert response.status_code == 401
    assert "resource_metadata" in response.headers[
        "WWW-Authenticate"
    ]


def test_remote_sdk_initialize(runtime):
    _, client, _, sid, _ = runtime
    token = connect(client, sid)

    response = mcp_request(
        client,
        token,
        "initialize",
        {
            "protocolVersion": "2025-11-25",
            "capabilities": {},
            "clientInfo": {
                "name": "integration-test",
                "version": "1.0",
            },
        },
    )

    assert response.status_code == 200, response.text
    assert "serverInfo" in response.json()["result"]


def test_remote_sdk_tools_list(runtime):
    _, client, _, sid, _ = runtime
    token = connect(client, sid)

    response = mcp_request(client, token, "tools/list")

    assert response.status_code == 200, response.text

    names = {
        tool["name"]
        for tool in response.json()["result"]["tools"]
    }

    assert names == {
        "get_game_progress",
        "list_collected_evidence",
        "read_collected_evidence",
    }


def test_remote_sdk_call_read_only(runtime):
    prepare(runtime, full=False)

    _, client, repository, sid, _ = runtime

    before = repository.load_state(sid)
    token = connect(client, sid)

    response = mcp_request(
        client,
        token,
        "tools/call",
        {
            "name": "get_game_progress",
            "arguments": {},
        },
    )

    assert response.status_code == 200, response.text

    result = response.json()["result"]

    assert not result.get("isError", False)
    assert result["structuredContent"][
        "shareableEvidenceCount"
    ] == 1

    assert repository.load_state(sid) == before


def test_remote_revocation(runtime):
    _, client, _, sid, _ = runtime

    token = connect(client, sid)

    response = client.post(
        f"/api/games/{sid}/detective/revoke"
    )

    assert response.status_code == 200

    response = mcp_request(
        client, token, "tools/list"
    )

    assert response.status_code == 401


def test_remote_wrong_host_denied(runtime):
    _, client, _, sid, _ = runtime

    token = connect(client, sid)

    response = client.post(
        MCP,
        headers={
            "Host": "evil.example",
            "Authorization": "Bearer " + token,
            "Accept": "application/json, text/event-stream",
        },
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/list",
        },
    )

    assert response.status_code in (400, 403, 421)


def test_remote_status_enabled(runtime):
    _, client, _, sid, _ = runtime

    response = client.get(
        f"/api/games/{sid}/detective/remote-status"
    )

    assert response.status_code == 200
    assert response.json() == {"enabled": True}
    assert response.headers["Cache-Control"] == "private, no-store"


def test_remote_status_requires_owner(runtime):
    app, _, _, sid, _ = runtime

    with TestClient(app) as outsider:
        response = outsider.get(
            f"/api/games/{sid}/detective/remote-status"
        )

    assert response.status_code == 404


def test_remote_protected_content_excluded(runtime):
    from crimescene.scenario.expanded_ending import DEEP_FLAGS

    prepare(runtime, deep=True, flags=DEEP_FLAGS)

    _, client, repository, sid, _ = runtime
    before = repository.load_state(sid)

    token = connect(client, sid)

    response = mcp_request(
        client,
        token,
        "tools/call",
        {
            "name": "list_collected_evidence",
            "arguments": {},
        },
    )

    assert response.status_code == 200

    items = response.json()["result"]["structuredContent"]["items"]

    assert not {"E26", "E30"}.intersection(
        item["id"] for item in items
    )

    assert repository.load_state(sid) == before


def test_remote_sessions_are_isolated(runtime):
    from crimescene.scenario.schemas.game_state import GameState

    prepare(runtime, full=False)

    app, client_a, repository, sid_a, _ = runtime
    token_a = connect(client_a, sid_a)

    with TestClient(app) as client_b:
        created = client_b.post("/api/games")
        assert created.status_code == 201

        sid_b = created.json()["sessionId"]

        assert sid_a != sid_b

        completed = client_b.post(
            f"/api/games/{sid_b}/prologue/complete"
        )

        assert completed.status_code == 200

        before = repository.load_state(sid_b)

        updated = GameState.model_validate({
            **before.model_dump(),
            "evidence": {},
            "score": 0,
            "revision": before.revision + 1,
        })

        repository.commit_state(
            expected_state=before,
            updated_state=updated,
        )

        token_b = connect(client_b, sid_b)

        response_a = mcp_request(
            client_a, token_a, "tools/call",
            {
                "name": "read_collected_evidence",
                "arguments": {"evidence_id": "E01"},
            },
        )

        assert response_a.status_code == 200
        assert not response_a.json()["result"].get("isError", False)

        response_b = mcp_request(
            client_b, token_b, "tools/call",
            {
                "name": "read_collected_evidence",
                "arguments": {"evidence_id": "E01"},
            },
        )

        assert response_b.status_code == 200
        assert response_b.json()["result"]["isError"] is True

        assert client_b.post(
            f"/api/games/{sid_a}/detective/revoke"
        ).status_code == 404

        assert client_b.post(
            f"/api/games/{sid_b}/detective/revoke"
        ).status_code == 200

        assert mcp_request(
            client_b, token_b, "tools/list"
        ).status_code == 401

        assert mcp_request(
            client_a, token_a, "tools/list"
        ).status_code == 200


def test_remote_unknown_mutation_tool_denied(runtime):
    _, client, repository, sid, _ = runtime

    token = connect(client, sid)
    before = repository.load_state(sid)

    response = mcp_request(
        client, token, "tools/call",
        {
            "name": "collect_evidence",
            "arguments": {"evidence_id": "E30"},
        },
    )

    assert response.status_code == 200

    result = response.json()

    assert (
        "error" in result
        or result["result"].get("isError") is True
    )

    assert repository.load_state(sid) == before
