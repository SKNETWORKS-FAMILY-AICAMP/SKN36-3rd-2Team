"""Opt-in OAuth and Streamable HTTP transport for Detective MCP."""

import html
import json
import os
import re

from urllib.parse import parse_qs, urlencode, urlsplit

from fastapi import Cookie, FastAPI, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from mcp.server.transport_security import TransportSecuritySettings
from starlette.routing import Route

from crimescene.api.detective_auth import (
    ACCESS_TTL,
    PAIR_TTL,
    SCOPE,
    DetectiveAuthError,
    DetectiveAuthStore,
)
from crimescene.mcp.detective_partner import (
    create_detective_partner_mcp_server,
)
from crimescene.scenario.schemas.game_state import GamePhase


PREFIX = "/api/detective"
MCP_PATH = PREFIX + "/mcp"
ISSUER_PATH = PREFIX + "/oauth"

RESOURCE_METADATA = (
    "/.well-known/oauth-protected-resource" + MCP_PATH
)

AUTH_METADATA = (
    "/.well-known/oauth-authorization-server" + ISSUER_PATH
)

PRIVATE = {
    "Cache-Control": "private, no-store",
    "Pragma": "no-cache",
    "Referrer-Policy": "no-referrer",
}

FORM_HEADERS = {
    **PRIVATE,
    "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": (
        "default-src 'none'; "
        "form-action 'self'; "
        "frame-ancestors 'none'; "
        "base-uri 'none'; "
        "style-src 'unsafe-inline'"
    ),
}


async def limited_body(request: Request, limit=8192):
    body = bytearray()

    async for chunk in request.stream():
        body.extend(chunk)

        if len(body) > limit:
            raise HTTPException(
                413, "Request too large", headers=PRIVATE
            )

    return bytes(body)


async def read_form(request: Request):
    content_type = request.headers.get("content-type", "")

    if content_type.split(";", 1)[0].strip() != (
        "application/x-www-form-urlencoded"
    ):
        raise HTTPException(
            415, "Invalid form type", headers=PRIVATE
        )

    try:
        values = parse_qs(
            (await limited_body(request)).decode("utf-8"),
            keep_blank_values=True,
            strict_parsing=True,
            max_num_fields=20,
        )

        if any(len(value) != 1 for value in values.values()):
            raise ValueError("Duplicate fields")

        return {
            key: value[0]
            for key, value in values.items()
        }

    except (UnicodeError, ValueError):
        raise HTTPException(
            400, "Invalid form", headers=PRIVATE
        ) from None


def install_detective_remote(
    app: FastAPI,
    *,
    load_owned_request,
    build_context,
    owner_token,
):
    origin = os.getenv(
        "CRIMESCENE_DETECTIVE_PUBLIC_ORIGIN", ""
    ).rstrip("/")

    client_id = os.getenv(
        "CRIMESCENE_DETECTIVE_CLIENT_ID", ""
    )

    redirect_uri = os.getenv(
        "CRIMESCENE_DETECTIVE_REDIRECT_URI", ""
    )

    if not any((origin, client_id, redirect_uri)):
        return

    if not all((origin, client_id, redirect_uri)):
        raise RuntimeError(
            "Incomplete detective OAuth configuration"
        )

    parsed = urlsplit(origin)

    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.path
        or parsed.query
        or parsed.fragment
        or parsed.username is not None
        or parsed.password is not None
    ):
        raise ValueError("Invalid detective public origin")

    issuer = origin + ISSUER_PATH
    resource = origin + MCP_PATH

    store = DetectiveAuthStore(
        client_id=client_id,
        redirect_uri=redirect_uri,
        resource=resource,
    )

    app.state.detective_auth = store

    def check_origin(request: Request):
        supplied = request.headers.get("origin")

        if supplied is not None and supplied != origin:
            raise HTTPException(
                403, "Invalid origin", headers=PRIVATE
            )

    def authorize_params(data):
        required = (
            "response_type",
            "client_id",
            "redirect_uri",
            "resource",
            "scope",
            "state",
            "code_challenge",
            "code_challenge_method",
        )

        if any(
            key not in data
            or not isinstance(data[key], str)
            or not 1 <= len(data[key]) <= 2048
            for key in required
        ):
            raise DetectiveAuthError("Invalid authorization")

        fields = {
            key: data[key] for key in required
        }

        store.validate_client(
            client_id=fields["client_id"],
            redirect_uri=fields["redirect_uri"],
            resource=fields["resource"],
        )

        if (
            fields["response_type"] != "code"
            or fields["scope"] != SCOPE
            or fields["code_challenge_method"] != "S256"
            or not re.fullmatch(
                r"[A-Za-z0-9_-]{43}",
                fields["code_challenge"],
            )
        ):
            raise DetectiveAuthError("Invalid authorization")

        return fields

    @app.get(RESOURCE_METADATA)
    def protected_resource_metadata():
        return JSONResponse({
            "resource": resource,
            "authorization_servers": [issuer],
            "scopes_supported": [SCOPE],
            "bearer_methods_supported": ["header"],
        }, headers=PRIVATE)

    @app.get(AUTH_METADATA)
    def authorization_metadata():
        return JSONResponse({
            "issuer": issuer,
            "authorization_endpoint": issuer + "/authorize",
            "token_endpoint": issuer + "/token",
            "response_types_supported": ["code"],
            "grant_types_supported": ["authorization_code"],
            "code_challenge_methods_supported": ["S256"],
            "token_endpoint_auth_methods_supported": ["none"],
            "scopes_supported": [SCOPE],
            "authorization_response_iss_parameter_supported": True,
        }, headers=PRIVATE)

    @app.post("/api/games/{session_id}/detective/pair")
    async def issue_pairing(
        session_id: str,
        request: Request,
        case001_owner: str | None = Cookie(default=None),
    ):
        check_origin(request)

        state = load_owned_request(
            session_id, request, case001_owner
        )

        if state.phase != GamePhase.INVESTIGATION:
            raise HTTPException(
                409, "Investigation unavailable",
                headers=PRIVATE,
            )

        if request.headers.get(
            "content-type", ""
        ).split(";", 1)[0] != "application/json":
            raise HTTPException(
                415, "JSON required", headers=PRIVATE
            )

        try:
            payload = json.loads(await limited_body(request))
        except (ValueError, UnicodeError):
            raise HTTPException(
                400, "Invalid request", headers=PRIVATE
            ) from None

        if (
            not isinstance(payload, dict)
            or set(payload) != {"consent"}
            or payload["consent"] is not True
        ):
            raise HTTPException(
                422, "Explicit consent required",
                headers=PRIVATE,
            )

        try:
            code = store.issue_pairing(session_id)
        except DetectiveAuthError:
            raise HTTPException(
                503, "Connection unavailable",
                headers=PRIVATE,
            ) from None

        return JSONResponse({
            "pairingCode": code,
            "expiresIn": PAIR_TTL,
            "mcpUrl": resource,
        }, headers=PRIVATE)

    @app.post("/api/games/{session_id}/detective/revoke")
    def revoke_pairing(
        session_id: str,
        request: Request,
        case001_owner: str | None = Cookie(default=None),
    ):
        check_origin(request)

        load_owned_request(
            session_id, request, case001_owner
        )

        store.revoke_session(session_id)

        return JSONResponse(
            {"revoked": True}, headers=PRIVATE
        )

    @app.get(ISSUER_PATH + "/authorize")
    def authorization_page(request: Request):
        try:
            pairs = request.query_params.multi_items()

            if len(dict(pairs)) != len(pairs):
                raise DetectiveAuthError("Duplicate fields")

            fields = authorize_params(dict(pairs))

        except DetectiveAuthError:
            raise HTTPException(
                400, "Invalid authorization",
                headers=PRIVATE,
            ) from None

        hidden = "".join(
            '<input type="hidden" name="'
            + html.escape(key, quote=True)
            + '" value="'
            + html.escape(value, quote=True)
            + '">'
            for key, value in fields.items()
        )

        page = """
<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>CASE-001 Detective Partner</title>
<style>
body{background:#111317;color:#ddd4c4;font:16px sans-serif;
max-width:480px;margin:64px auto;padding:20px;line-height:1.6}
h1{color:#c5a471}
input,button{box-sizing:border-box;width:100%;padding:14px;
margin:8px 0;border:1px solid #75634b;border-radius:6px}
button{background:#c5a471;color:#111317;cursor:pointer}
</style>
</head>
<body>
<h1>Detective Partner</h1>
<p>Connect your CASE-001 investigation to your AI assistant.</p>
<p>Only acquired, shareable evidence will be accessible.
Protected evidence and private testimony are excluded.</p>
<p>The assistant cannot change your game state.</p>
<form method="post">
""" + hidden + """
<label for="pairing_code">Pairing code</label>
<input id="pairing_code" name="pairing_code"
required maxlength="43" autocomplete="off" spellcheck="false">
<button type="submit">Authorize read-only access</button>
</form>
<p>The pairing code expires after five minutes.</p>
</body>
</html>
"""

        return HTMLResponse(page, headers=FORM_HEADERS)

    @app.post(ISSUER_PATH + "/authorize")
    async def authorize(request: Request):
        check_origin(request)

        data = await read_form(request)

        try:
            fields = authorize_params(data)

            code = store.authorize(
                pairing_code=data.get("pairing_code", ""),
                client_id=fields["client_id"],
                redirect_uri=fields["redirect_uri"],
                resource=fields["resource"],
                scope=fields["scope"],
                challenge=fields["code_challenge"],
                challenge_method=fields["code_challenge_method"],
            )

        except DetectiveAuthError:
            return HTMLResponse(
                "Authorization failed. Generate a new pairing code.",
                status_code=400,
                headers=FORM_HEADERS,
            )

        query = urlencode({
            "code": code,
            "state": fields["state"],
            "iss": issuer,
        })

        return RedirectResponse(
            redirect_uri + "?" + query,
            status_code=303,
            headers=PRIVATE,
        )

    @app.post(ISSUER_PATH + "/token")
    async def exchange_token(request: Request):
        data = await read_form(request)

        if (
            data.get("grant_type") != "authorization_code"
            or "client_secret" in data
            or "client_assertion" in data
            or request.headers.get("authorization")
        ):
            return JSONResponse(
                {"error": "invalid_request"},
                status_code=400,
                headers=PRIVATE,
            )

        try:
            token = store.exchange(
                code=data.get("code", ""),
                client_id=data.get("client_id", ""),
                redirect_uri=data.get("redirect_uri", ""),
                resource=data.get("resource", ""),
                verifier=data.get("code_verifier", ""),
            )

        except DetectiveAuthError:
            return JSONResponse(
                {"error": "invalid_grant"},
                status_code=400,
                headers=PRIVATE,
            )

        return JSONResponse({
            "access_token": token,
            "token_type": "Bearer",
            "expires_in": ACCESS_TTL,
            "scope": SCOPE,
        }, headers=PRIVATE)

    challenge = (
        'Bearer resource_metadata="'
        + origin + RESOURCE_METADATA
        + '", scope="' + SCOPE + '"'
    )

    security = TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=[parsed.netloc],
        allowed_origins=[origin, "https://chatgpt.com"],
    )

    class RemoteMCP:
        async def __call__(self, scope, receive, send):
            request = Request(scope, receive)

            authorization = request.headers.get(
                "authorization", ""
            ).split()

            try:
                if (
                    len(authorization) != 2
                    or authorization[0].lower() != "bearer"
                ):
                    raise DetectiveAuthError("Bearer required")

                token = authorization[1]
                grant = store.verify(token)

            except DetectiveAuthError:
                response = JSONResponse(
                    {"error": "unauthorized"},
                    status_code=401,
                    headers={
                        **PRIVATE,
                        "WWW-Authenticate": challenge,
                    },
                )

                await response(scope, receive, send)
                return

            def load_context():
                current = store.verify(token)

                if current != grant:
                    raise DetectiveAuthError(
                        "Access grant changed"
                    )

                # The token determines the session.
                # Never accept a session ID from tool arguments.
                internal_request = Request({
                    "type": "http",
                    "app": app,
                    "method": "GET",
                    "path": "/",
                    "headers": [],
                })

                context = build_context(
                    current.session_id,
                    internal_request,
                    Response(),
                    owner_token(current.session_id),
                    include_testimonies=False,
                )

                # Check expiry and revocation again before return.
                if store.verify(token) != current:
                    raise DetectiveAuthError(
                        "Access grant changed"
                    )

                return context

            server = create_detective_partner_mcp_server(
                load_context
            )

            transport = server.streamable_http_app(
                streamable_http_path=MCP_PATH,
                stateless_http=True,
                json_response=True,
                max_request_body_size=32768,
                transport_security=security,
            )

            async def private_send(message):
                if message["type"] == "http.response.start":
                    headers = [
                        (key, value)
                        for key, value in message.get("headers", [])
                        if key.lower() != b"cache-control"
                    ]

                    headers.append((
                        b"cache-control",
                        b"private, no-store",
                    ))

                    message["headers"] = headers

                await send(message)

            # Isolate transport lifecycle and authorization
            # context for each external HTTP request.
            async with server.session_manager.run():
                await transport(
                    scope, receive, private_send
                )

    app.router.routes.append(Route(
        MCP_PATH,
        endpoint=RemoteMCP(),
        methods=["POST", "GET", "DELETE"],
    ))
