"""Short-lived, session-bound OAuth grants for Detective MCP."""

import base64
import hashlib
import hmac
import re
import secrets
import time

from dataclasses import dataclass
from threading import RLock
from urllib.parse import urlsplit


SCOPE = "investigation:read"

PAIR_TTL = 300
CODE_TTL = 60
ACCESS_TTL = 7200
MAX_GRANTS = 4096

TOKEN_PATTERN = re.compile(r"^[A-Za-z0-9_-]{43}$")
VERIFIER_PATTERN = re.compile(r"^[A-Za-z0-9._~-]{43,128}$")


class DetectiveAuthError(PermissionError):
    """Sanitized authorization error."""


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def pkce_challenge(verifier: str) -> str:
    if (
        not isinstance(verifier, str)
        or not VERIFIER_PATTERN.fullmatch(verifier)
    ):
        raise DetectiveAuthError("Invalid PKCE verifier")

    digest = hashlib.sha256(verifier.encode("ascii")).digest()

    return base64.urlsafe_b64encode(
        digest
    ).decode("ascii").rstrip("=")


@dataclass(frozen=True)
class PairingGrant:
    session_id: str
    expires_at: float


@dataclass(frozen=True)
class AuthorizationGrant:
    session_id: str
    client_id: str
    redirect_uri: str
    challenge: str
    resource: str
    scope: str
    expires_at: float


@dataclass(frozen=True)
class AccessGrant:
    session_id: str
    client_id: str
    resource: str
    scope: str
    expires_at: float


class DetectiveAuthStore:
    """Process-local beta grant store.

    Call issue_pairing only after authenticating the game owner.
    Restart invalidates all grants.
    """

    def __init__(
        self,
        *,
        client_id: str,
        redirect_uri: str,
        resource: str,
        clock=time.monotonic,
    ):
        if not client_id or len(client_id) > 1024:
            raise ValueError("Invalid client ID")

        for url in (redirect_uri, resource):
            parsed = urlsplit(url)

            if (
                parsed.scheme != "https"
                or not parsed.hostname
                or parsed.username is not None
                or parsed.password is not None
                or parsed.fragment
                or parsed.query
            ):
                raise ValueError("HTTPS URL required")

        self.client_id = client_id
        self.redirect_uri = redirect_uri
        self.resource = resource
        self._clock = clock
        self._lock = RLock()

        self._pairings: dict[str, PairingGrant] = {}
        self._codes: dict[str, AuthorizationGrant] = {}
        self._tokens: dict[str, AccessGrant] = {}

    def _cleanup(self):
        now = self._clock()

        for grants in (
            self._pairings,
            self._codes,
            self._tokens,
        ):
            for key, grant in tuple(grants.items()):
                if grant.expires_at <= now:
                    del grants[key]

    def _check_capacity(self):
        if sum(map(len, (
            self._pairings,
            self._codes,
            self._tokens,
        ))) >= MAX_GRANTS:
            raise DetectiveAuthError("Connection limit reached")

    @staticmethod
    def _key(token: str) -> str:
        if (
            not isinstance(token, str)
            or not TOKEN_PATTERN.fullmatch(token)
        ):
            raise DetectiveAuthError("Invalid credential")

        return token_digest(token)

    def validate_client(
        self,
        *,
        client_id: str,
        redirect_uri: str,
        resource: str,
    ):
        if (
            client_id != self.client_id
            or redirect_uri != self.redirect_uri
            or resource != self.resource
        ):
            raise DetectiveAuthError(
                "Invalid OAuth client or resource"
            )

    def issue_pairing(self, session_id: str) -> str:
        if not isinstance(session_id, str) or not session_id:
            raise DetectiveAuthError("Invalid session")

        with self._lock:
            self._cleanup()

            # New pairing replaces older unused pairing codes.
            for key, grant in tuple(self._pairings.items()):
                if grant.session_id == session_id:
                    del self._pairings[key]

            self._check_capacity()

            token = secrets.token_urlsafe(32)

            self._pairings[self._key(token)] = PairingGrant(
                session_id=session_id,
                expires_at=self._clock() + PAIR_TTL,
            )

            return token

    def authorize(
        self,
        *,
        pairing_code: str,
        client_id: str,
        redirect_uri: str,
        resource: str,
        scope: str,
        challenge: str,
        challenge_method: str,
    ) -> str:
        self.validate_client(
            client_id=client_id,
            redirect_uri=redirect_uri,
            resource=resource,
        )

        if scope != SCOPE:
            raise DetectiveAuthError("Invalid scope")

        if (
            challenge_method != "S256"
            or not isinstance(challenge, str)
            or not TOKEN_PATTERN.fullmatch(challenge)
        ):
            raise DetectiveAuthError("Invalid PKCE challenge")

        key = self._key(pairing_code)

        with self._lock:
            self._cleanup()

            pairing = self._pairings.pop(key, None)

            if pairing is None:
                raise DetectiveAuthError(
                    "Pairing code unavailable"
                )

            code = secrets.token_urlsafe(32)

            self._codes[self._key(code)] = AuthorizationGrant(
                session_id=pairing.session_id,
                client_id=client_id,
                redirect_uri=redirect_uri,
                resource=resource,
                scope=scope,
                challenge=challenge,
                expires_at=self._clock() + CODE_TTL,
            )

            return code

    def exchange(
        self,
        *,
        code: str,
        client_id: str,
        redirect_uri: str,
        resource: str,
        verifier: str,
    ) -> str:
        self.validate_client(
            client_id=client_id,
            redirect_uri=redirect_uri,
            resource=resource,
        )

        key = self._key(code)
        challenge = pkce_challenge(verifier)

        with self._lock:
            self._cleanup()
            grant = self._codes.get(key)

            if (
                grant is None
                or grant.client_id != client_id
                or grant.redirect_uri != redirect_uri
                or grant.resource != resource
                or not hmac.compare_digest(
                    challenge, grant.challenge
                )
            ):
                raise DetectiveAuthError(
                    "Authorization code unavailable"
                )

            # Successful exchange consumes the code atomically.
            del self._codes[key]

            token = secrets.token_urlsafe(32)

            self._tokens[self._key(token)] = AccessGrant(
                session_id=grant.session_id,
                client_id=grant.client_id,
                resource=grant.resource,
                scope=grant.scope,
                expires_at=self._clock() + ACCESS_TTL,
            )

            return token

    def verify(self, token: str) -> AccessGrant:
        key = self._key(token)

        with self._lock:
            self._cleanup()
            grant = self._tokens.get(key)

            if (
                grant is None
                or grant.client_id != self.client_id
                or grant.resource != self.resource
                or grant.scope != SCOPE
            ):
                raise DetectiveAuthError(
                    "Access token unavailable"
                )

            return grant

    def revoke_session(self, session_id: str):
        with self._lock:
            self._cleanup()

            for grants in (
                self._pairings,
                self._codes,
                self._tokens,
            ):
                for key, grant in tuple(grants.items()):
                    if grant.session_id == session_id:
                        del grants[key]
