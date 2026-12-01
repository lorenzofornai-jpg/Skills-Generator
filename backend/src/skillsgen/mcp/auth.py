"""Authentication of the MCP endpoint and profile resolution.

- `Authorization: Bearer skg_…` → API key profile (Claude Code, n8n, Copilot Studio, LLaMA hosts…)
- `Authorization: Bearer <JWT>` → OAuth 2.1 access token from the authorization server (Keycloak or the
  company IdP): signature via JWKS, issuer and audience checked; the client id (`azp`/`client_id`) selects
  the profile, the tenant claim must match it.
- Unauthenticated requests get 401 with `WWW-Authenticate: Bearer resource_metadata=…` (RFC 9728), which is
  how MCP clients such as Claude.ai and ChatGPT discover the authorization server.
"""

import json
import threading
import time
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import jwt
from sqlalchemy.orm import Session
from starlette.types import ASGIApp, Receive, Scope, Send

from skillsgen.domain.models import McpProfile
from skillsgen.mcp.profiles import KEY_PREFIX, ProfileContext, hash_key, lookup_credential, to_context
from skillsgen.methodology import Methodology

PlainSessionFactory = Callable[[], AbstractContextManager[Session]]
TenantSessionFactory = Callable[[UUID], AbstractContextManager[Session]]


class AuthError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


class JwtVerifier:
    def __init__(self, issuer: str, audience: str, jwks_client: Any | None = None) -> None:
        self.issuer = issuer.rstrip("/")
        self.audience = audience
        self._jwks = jwks_client

    def _client(self) -> Any:
        if self._jwks is None:
            import httpx

            conf = httpx.get(f"{self.issuer}/.well-known/openid-configuration", timeout=10).json()
            self._jwks = jwt.PyJWKClient(conf["jwks_uri"], cache_keys=True)
        return self._jwks

    def verify(self, token: str) -> dict[str, Any]:
        key = self._client().get_signing_key_from_jwt(token).key
        claims: dict[str, Any] = jwt.decode(
            token,
            key,
            algorithms=["RS256", "ES256", "PS256"],
            audience=self.audience,
            issuer=self.issuer,
            options={"require": ["exp", "iss", "aud"]},
        )
        return claims


@dataclass
class ProfileResolver:
    plain_session: PlainSessionFactory  # no tenant context: credential lookup only
    tenant_session: TenantSessionFactory
    methodology: Methodology
    verifier: JwtVerifier | None = None
    tenant_claim: str = "tenant_id"
    anonymous: ProfileContext | None = None  # development mode only

    def _load(self, profile_id: UUID, tenant_id: UUID) -> ProfileContext:
        with self.tenant_session(tenant_id) as s:
            profile = s.get(McpProfile, profile_id)
            if profile is None or not profile.active:
                raise AuthError(401, "Profilo non attivo")
            return to_context(profile, self.methodology)

    def resolve(self, authorization: str | None) -> ProfileContext:
        if not authorization:
            if self.anonymous is not None:
                return self.anonymous
            raise AuthError(401, "Credenziali mancanti")
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() != "bearer" or not token:
            raise AuthError(401, "Usa Authorization: Bearer <chiave o token>")
        if token.startswith(KEY_PREFIX):
            with self.plain_session() as s:
                found = lookup_credential(s, "api_key", hash_key(token))
            if found is None:
                raise AuthError(401, "Chiave API non valida o revocata")
            return self._load(*found)
        if self.verifier is None:
            raise AuthError(401, "OAuth non configurato su questo server")
        try:
            claims = self.verifier.verify(token)
        except jwt.PyJWTError as exc:
            raise AuthError(401, f"Token non valido: {exc}") from exc
        client_id = claims.get("azp") or claims.get("client_id")
        if not client_id:
            raise AuthError(403, "Token senza client id (azp)")
        with self.plain_session() as s:
            found = lookup_credential(s, "oauth_client", str(client_id))
        if found is None:
            raise AuthError(403, f"Nessun profilo MCP per il client {client_id}")
        tenant_in_token = claims.get(self.tenant_claim)
        if tenant_in_token and str(tenant_in_token) != str(found[1]):
            raise AuthError(403, "Il tenant del token non corrisponde al profilo")
        return self._load(*found)


class RateLimiter:
    """Token bucket per profile (in process)."""

    def __init__(self) -> None:
        self._buckets: dict[Any, tuple[float, float]] = {}
        self._lock = threading.Lock()

    def allow(self, key: Any, per_minute: int) -> bool:
        now = time.monotonic()
        rate = per_minute / 60.0
        with self._lock:
            tokens, last = self._buckets.get(key, (float(per_minute), now))
            tokens = min(float(per_minute), tokens + (now - last) * rate)
            if tokens < 1:
                self._buckets[key] = (tokens, now)
                return False
            self._buckets[key] = (tokens - 1, now)
            return True


class McpAuthMiddleware:
    """ASGI middleware in front of the MCP app: authenticates, rate-limits, attaches the profile to
    `scope["state"]["mcp_profile"]` (read by the MCP server middleware through the request)."""

    def __init__(self, app: ASGIApp, resolver: Callable[[], ProfileResolver], metadata_url: str) -> None:
        self.app = app
        self.resolver = resolver
        self.metadata_url = metadata_url
        self.limiter = RateLimiter()

    async def _reject(self, send: Send, status: int, message: str) -> None:
        headers = [(b"content-type", b"application/json")]
        if status == 401:
            value = f'Bearer resource_metadata="{self.metadata_url}"'
            headers.append((b"www-authenticate", value.encode()))
        await send({"type": "http.response.start", "status": status, "headers": headers})
        body = json.dumps({"error": "unauthorized" if status == 401 else "forbidden", "message": message})
        await send({"type": "http.response.body", "body": body.encode()})

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = {k.decode().lower(): v.decode() for k, v in scope.get("headers", [])}
        try:
            profile = self.resolver().resolve(headers.get("authorization"))
        except AuthError as exc:
            await self._reject(send, exc.status, exc.message)
            return
        if not self.limiter.allow(profile.profile_id or "anonymous", profile.rate_limit_per_min):
            await self._reject(send, 429, "Troppe richieste per questo profilo")
            return
        scope.setdefault("state", {})["mcp_profile"] = profile
        await self.app(scope, receive, send)
