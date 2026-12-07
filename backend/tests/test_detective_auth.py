"""Detective OAuth grant security tests."""

import pytest

from concurrent.futures import ThreadPoolExecutor

from crimescene.api.detective_auth import (
    ACCESS_TTL,
    CODE_TTL,
    PAIR_TTL,
    SCOPE,
    DetectiveAuthError,
    DetectiveAuthStore,
    pkce_challenge,
)


CLIENT = "case001-test-client"
REDIRECT = "https://client.example/callback"
RESOURCE = "https://game.example/api/detective/mcp"
VERIFIER = "a" * 64


@pytest.fixture
def runtime():
    now = [1000.0]

    store = DetectiveAuthStore(
        client_id=CLIENT,
        redirect_uri=REDIRECT,
        resource=RESOURCE,
        clock=lambda: now[0],
    )

    return store, now


def authorize(store, pair, **overrides):
    params = {
        "pairing_code": pair,
        "client_id": CLIENT,
        "redirect_uri": REDIRECT,
        "resource": RESOURCE,
        "scope": SCOPE,
        "challenge": pkce_challenge(VERIFIER),
        "challenge_method": "S256",
    }

    return store.authorize(**(params | overrides))


def exchange(store, code, **overrides):
    params = {
        "code": code,
        "client_id": CLIENT,
        "redirect_uri": REDIRECT,
        "resource": RESOURCE,
        "verifier": VERIFIER,
    }

    return store.exchange(**(params | overrides))


def connect(store, sid="session-A"):
    return exchange(
        store,
        authorize(store, store.issue_pairing(sid)),
    )


def test_session_binding(runtime):
    store, _ = runtime

    token = connect(store)

    grant = store.verify(token)

    assert grant.session_id == "session-A"
    assert grant.scope == SCOPE
    assert grant.resource == RESOURCE


def test_pairing_replay_denied(runtime):
    store, _ = runtime
    pair = store.issue_pairing("session-A")

    authorize(store, pair)

    with pytest.raises(DetectiveAuthError):
        authorize(store, pair)


def test_pairing_expires(runtime):
    store, now = runtime
    pair = store.issue_pairing("session-A")

    now[0] += PAIR_TTL

    with pytest.raises(DetectiveAuthError):
        authorize(store, pair)


def test_code_expires(runtime):
    store, now = runtime

    code = authorize(
        store, store.issue_pairing("session-A")
    )

    now[0] += CODE_TTL

    with pytest.raises(DetectiveAuthError):
        exchange(store, code)


def test_token_expires(runtime):
    store, now = runtime
    token = connect(store)

    now[0] += ACCESS_TTL

    with pytest.raises(DetectiveAuthError):
        store.verify(token)


def test_wrong_pkce_denied(runtime):
    store, _ = runtime

    code = authorize(
        store, store.issue_pairing("session-A")
    )

    with pytest.raises(DetectiveAuthError):
        exchange(store, code, verifier="b" * 64)

    assert store.verify(exchange(store, code)).session_id == "session-A"


@pytest.mark.parametrize("overrides", [
    {"client_id": "unknown-client"},
    {"redirect_uri": "https://evil.example/callback"},
    {"resource": "https://other.example/mcp"},
    {"scope": "investigation:write"},
    {"challenge_method": "plain"},
])
def test_invalid_authorization_denied(runtime, overrides):
    store, _ = runtime
    pair = store.issue_pairing("session-A")

    with pytest.raises(DetectiveAuthError):
        authorize(store, pair, **overrides)


@pytest.mark.parametrize("overrides", [
    {"client_id": "unknown-client"},
    {"redirect_uri": "https://evil.example/callback"},
    {"resource": "https://other.example/mcp"},
])
def test_exchange_binding(runtime, overrides):
    store, _ = runtime

    code = authorize(
        store, store.issue_pairing("session-A")
    )

    with pytest.raises(DetectiveAuthError):
        exchange(store, code, **overrides)


def test_revocation_is_session_scoped(runtime):
    store, _ = runtime

    token_a = connect(store, "session-A")
    token_b = connect(store, "session-B")

    pending = authorize(
        store, store.issue_pairing("session-A")
    )
    pairing = store.issue_pairing("session-A")

    store.revoke_session("session-A")

    with pytest.raises(DetectiveAuthError):
        store.verify(token_a)

    with pytest.raises(DetectiveAuthError):
        exchange(store, pending)

    with pytest.raises(DetectiveAuthError):
        authorize(store, pairing)

    assert store.verify(token_b).session_id == "session-B"


def test_raw_token_not_stored(runtime):
    store, _ = runtime

    pair = store.issue_pairing("session-A")
    assert pair not in store._pairings

    code = authorize(store, pair)
    assert code not in store._codes

    token = exchange(store, code)
    assert token not in store._tokens


def test_atomic_code_exchange(runtime):
    store, _ = runtime

    code = authorize(
        store, store.issue_pairing("session-A")
    )

    def attempt(_):
        try:
            return exchange(store, code)
        except DetectiveAuthError:
            return None

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(attempt, range(16)))

    assert sum(item is not None for item in results) == 1


def test_new_pairing_invalidates_previous(runtime):
    store, _ = runtime

    old = store.issue_pairing("session-A")
    new = store.issue_pairing("session-A")

    with pytest.raises(DetectiveAuthError):
        authorize(store, old)

    assert authorize(store, new)
