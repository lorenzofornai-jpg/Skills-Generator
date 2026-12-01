"""MCP connection profiles: one per agent platform/use, each with its credential, scope and tools.

API keys are shown once at creation and stored only as SHA-256 in `mcp_credential` (a lookup table without
Row Level Security: authentication must find the tenant before a tenant context exists).
"""

import hashlib
import secrets
from dataclasses import dataclass, field
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from skillsgen.domain.models import McpCredential, McpProfile
from skillsgen.methodology import Methodology

KEY_PREFIX = "skg_"
Platform = Literal["claude", "claude_code", "chatgpt", "copilot_studio", "n8n", "llama", "other"]
WRITE_TOOLS = {"propose_skill_change"}


@dataclass(frozen=True)
class ProfileContext:
    """Resolved profile of an authenticated MCP request."""

    profile_id: UUID | None
    tenant_id: UUID
    name: str
    platform: str
    scope_node_codes: tuple[str, ...] = ()
    include_drafts: bool = False
    allow_proposals: bool = False
    enabled_tools: frozenset[str] = field(default_factory=frozenset)
    rate_limit_per_min: int = 120

    def allows(self, tool: str) -> bool:
        if tool in WRITE_TOOLS and not self.allow_proposals:
            return False
        return tool in self.enabled_tools


def hash_key(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def issue_api_key() -> tuple[str, str, str]:
    """(key shown once, display prefix, stored hash)."""
    raw = KEY_PREFIX + secrets.token_urlsafe(32)
    return raw, raw[:12], hash_key(raw)


def effective_tools(profile: McpProfile, m: Methodology) -> list[str]:
    tools = list(profile.enabled_tools or m.mcp.default_tools(profile.platform))
    if profile.allow_proposals and "propose_skill_change" not in tools:
        tools.append("propose_skill_change")
    return [t for t in tools if t in m.mcp.tools]


def to_context(profile: McpProfile, m: Methodology) -> ProfileContext:
    return ProfileContext(
        profile_id=profile.id,
        tenant_id=profile.tenant_id,
        name=profile.name,
        platform=profile.platform,
        scope_node_codes=tuple(profile.scope_node_codes or ()),
        include_drafts=profile.include_drafts,
        allow_proposals=profile.allow_proposals,
        enabled_tools=frozenset(effective_tools(profile, m)),
        rate_limit_per_min=profile.rate_limit_per_min,
    )


def lookup_credential(session: Session, kind: str, lookup: str) -> tuple[UUID, UUID] | None:
    """(profile id, tenant id) for a credential; `session` needs no tenant context."""
    row = session.execute(
        select(McpCredential.profile_id, McpCredential.tenant_id).where(
            McpCredential.kind == kind, McpCredential.lookup == lookup
        )
    ).first()
    return (row[0], row[1]) if row else None


class ProfileIn(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    description: str = ""
    platform: Platform = "other"
    auth_type: Literal["api_key", "oauth"] = "api_key"
    oauth_client_id: str | None = None
    scope_node_codes: list[str] = Field(default_factory=list)
    enabled_tools: list[str] = Field(default_factory=list)  # empty = platform defaults
    include_drafts: bool = False
    allow_proposals: bool = False
    rate_limit_per_min: int = Field(default=120, ge=1, le=10_000)


class ProfilePatch(BaseModel):
    name: str | None = None
    description: str | None = None
    oauth_client_id: str | None = None
    scope_node_codes: list[str] | None = None
    enabled_tools: list[str] | None = None
    include_drafts: bool | None = None
    allow_proposals: bool | None = None
    rate_limit_per_min: int | None = Field(default=None, ge=1, le=10_000)
    active: bool | None = None


def _set_oauth_client(session: Session, profile: McpProfile, client_id: str | None) -> None:
    session.execute(
        delete(McpCredential).where(
            McpCredential.profile_id == profile.id, McpCredential.kind == "oauth_client"
        )
    )
    if client_id:
        session.add(
            McpCredential(
                kind="oauth_client", lookup=client_id, profile_id=profile.id, tenant_id=profile.tenant_id
            )
        )


def create_profile(session: Session, tenant_id: UUID, data: ProfileIn) -> tuple[McpProfile, str | None]:
    """Create a profile; returns the API key (shown once) for api_key profiles."""
    profile = McpProfile(tenant_id=tenant_id, **data.model_dump())
    session.add(profile)
    session.flush()
    key = None
    if data.auth_type == "api_key":
        key, prefix, digest = issue_api_key()
        profile.key_prefix = prefix
        session.add(McpCredential(kind="api_key", lookup=digest, profile_id=profile.id, tenant_id=tenant_id))
    else:
        _set_oauth_client(session, profile, data.oauth_client_id)
    session.flush()
    return profile, key


def update_profile(session: Session, profile: McpProfile, patch: ProfilePatch) -> McpProfile:
    changes: dict[str, Any] = patch.model_dump(exclude_unset=True)
    for name, value in changes.items():
        setattr(profile, name, value)
    if "oauth_client_id" in changes and profile.auth_type == "oauth":
        _set_oauth_client(session, profile, changes["oauth_client_id"])
    if changes.get("active") is False:  # deactivation revokes every credential
        session.execute(delete(McpCredential).where(McpCredential.profile_id == profile.id))
    session.flush()
    return profile


def rotate_key(session: Session, profile: McpProfile) -> str:
    session.execute(
        delete(McpCredential).where(McpCredential.profile_id == profile.id, McpCredential.kind == "api_key")
    )
    key, prefix, digest = issue_api_key()
    profile.key_prefix = prefix
    profile.auth_type = "api_key"
    profile.active = True
    session.add(
        McpCredential(kind="api_key", lookup=digest, profile_id=profile.id, tenant_id=profile.tenant_id)
    )
    session.flush()
    return key
