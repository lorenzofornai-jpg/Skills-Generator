"""Postgres backend of the MCP server: profile-scoped stores, agent proposals, telemetry."""

from collections.abc import Callable
from contextlib import AbstractContextManager
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from skillsgen.changesets import NotFoundError
from skillsgen.changesets.proposals import propose_change
from skillsgen.core.config import get_settings
from skillsgen.core.db import SessionLocal, tenant_session
from skillsgen.domain.models import ToolCallLog
from skillsgen.mcp.auth import JwtVerifier, ProfileResolver
from skillsgen.mcp.profiles import ProfileContext
from skillsgen.methodology import Methodology
from skillsgen.search import PostgresSkillStore, StoreScope, configured_embedder
from skillsgen.skills.store import SkillStore


def _short(value: Any, limit: int = 500) -> Any:
    if isinstance(value, str):
        return value[:limit]
    if isinstance(value, dict):
        return {k: _short(v, limit) for k, v in list(value.items())[:30]}
    if isinstance(value, list):
        return [_short(v, limit) for v in value[:30]]
    return value


def _skill_codes(result: dict[str, Any], arguments: dict[str, Any]) -> list[str]:
    codes = [r.get("code") or r.get("id") for r in result.get("results", []) if isinstance(r, dict)]
    for key in ("code", "id"):
        if isinstance(result.get(key), str):
            codes.append(result[key])
    if isinstance(arguments.get("skill_code"), str):
        codes.append(arguments["skill_code"])
    return sorted({c for c in codes if c})


class PostgresBackend:
    def __init__(
        self,
        methodology: Methodology,
        *,
        plain_session: Callable[[], AbstractContextManager[Session]] | None = None,
        tenant_session_factory: Callable[[UUID], AbstractContextManager[Session]] | None = None,
        verifier: JwtVerifier | None = None,
    ) -> None:
        self.m = methodology
        self.stdio_profile: ProfileContext | None = None
        self._verifier = verifier
        self._plain = plain_session or (lambda: SessionLocal())
        self._tenant = tenant_session_factory or tenant_session

    # ------------------------------------------------------------------ profiles

    def local_profile(self, tenant_id: UUID | None = None) -> ProfileContext:
        """Full read access to one tenant: stdio on a local install, or development without auth."""
        return ProfileContext(
            profile_id=None,
            tenant_id=tenant_id or UUID(get_settings().default_tenant_id),
            name="locale",
            platform="other",
            enabled_tools=frozenset(t for t in self.m.mcp.tools if t != "propose_skill_change"),
        )

    def resolver(self) -> ProfileResolver:
        settings = get_settings()
        if self._verifier is None and settings.oidc_issuer:
            self._verifier = JwtVerifier(settings.oidc_issuer, settings.oidc_audience)
        return ProfileResolver(
            plain_session=self._plain,
            tenant_session=self._tenant,
            methodology=self.m,
            verifier=self._verifier,
            tenant_claim=settings.oidc_tenant_claim,
            anonymous=self.local_profile() if settings.mcp_allow_anonymous else None,
        )

    def _profile(self, profile: ProfileContext | None) -> ProfileContext:
        resolved = profile or self.stdio_profile
        if resolved is None:
            raise PermissionError("Richiesta MCP senza profilo")
        return resolved

    # ------------------------------------------------------------------ McpBackend

    def store_for(self, profile: ProfileContext | None) -> SkillStore:
        p = self._profile(profile)
        return PostgresSkillStore(
            lambda: self._tenant(p.tenant_id),
            methodology=self.m,
            embedder=configured_embedder(),
            scope=StoreScope(
                include_drafts=p.include_drafts, node_codes=list(p.scope_node_codes), profile_id=p.profile_id
            ),
        )

    def propose(self, profile: ProfileContext | None, proposal: dict[str, Any]) -> dict[str, Any]:
        p = self._profile(profile)
        if not p.allow_proposals:
            return {"status": "forbidden", "message": "Il profilo non consente proposte"}
        if self.store_for(p).get(proposal["skill_code"]) is None:  # respects the profile scope
            return {"status": "not_found"}
        try:
            with self._tenant(p.tenant_id) as s:
                cs = propose_change(s, p.tenant_id, author=f"mcp:{p.name}", **proposal)
                return {
                    "status": "submitted",
                    "changeset_id": str(cs.id),
                    "message": "Proposta inviata: sarà valutata da una persona prima della pubblicazione.",
                }
        except (NotFoundError, ValueError) as exc:
            return {"status": "invalid", "message": str(exc)}

    def log_call(
        self,
        profile: ProfileContext | None,
        tool: str,
        arguments: dict[str, Any],
        result: dict[str, Any],
        ms: int,
    ) -> None:
        p = profile or self.stdio_profile
        if p is None:
            return
        with self._tenant(p.tenant_id) as s:
            s.add(
                ToolCallLog(
                    tenant_id=p.tenant_id,
                    profile_id=p.profile_id,
                    tool=tool,
                    arguments=_short(arguments),
                    skill_codes=_skill_codes(result, arguments),
                    no_match=result.get("status") == "no_confident_match",
                    latency_ms=ms,
                )
            )
