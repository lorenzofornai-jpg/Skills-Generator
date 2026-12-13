"""MCP connection profiles: CRUD, key rotation, connection snippets, usage and coverage gaps."""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from skillsgen.api.deps import MethodologyDep, SessionDep, TenantDep
from skillsgen.core.config import get_settings
from skillsgen.domain.models import McpProfile, Skill, SkillOutcome, ToolCallLog
from skillsgen.mcp.profiles import (
    ProfileIn,
    ProfilePatch,
    create_profile,
    effective_tools,
    rotate_key,
    update_profile,
)
from skillsgen.mcp.snippets import snippets

router = APIRouter(prefix="/api", tags=["mcp"])


class ProfileOut(BaseModel):
    id: UUID
    name: str
    description: str
    platform: str
    auth_type: str
    key_prefix: str | None
    oauth_client_id: str | None
    scope_node_codes: list[str]
    enabled_tools: list[str]
    custom_tools: bool
    include_drafts: bool
    allow_proposals: bool
    rate_limit_per_min: int
    active: bool
    created_at: datetime
    calls_7d: int = 0
    no_match_7d: int = 0
    last_call: datetime | None = None


class CreatedProfile(BaseModel):
    profile: ProfileOut
    api_key: str | None  # shown only once


class ToolInfo(BaseModel):
    name: str
    description: str


class UsageOut(BaseModel):
    calls: int
    by_tool: dict[str, int]
    top_skills: list[tuple[str, int]]
    no_match_queries: list[dict[str, Any]]
    outcomes: dict[str, int]
    recent: list[dict[str, Any]]


def _out(session: SessionDep, p: McpProfile, m: Any) -> ProfileOut:
    since = datetime.now(UTC) - timedelta(days=7)
    calls, no_match, last = session.execute(
        select(
            func.count(),
            func.count().filter(ToolCallLog.no_match.is_(True)),
            func.max(ToolCallLog.created_at),
        ).where(ToolCallLog.profile_id == p.id, ToolCallLog.created_at >= since)
    ).one()
    return ProfileOut(
        id=p.id,
        name=p.name,
        description=p.description,
        platform=p.platform,
        auth_type=p.auth_type,
        key_prefix=p.key_prefix,
        oauth_client_id=p.oauth_client_id,
        scope_node_codes=list(p.scope_node_codes or []),
        enabled_tools=effective_tools(p, m),
        custom_tools=bool(p.enabled_tools),
        include_drafts=p.include_drafts,
        allow_proposals=p.allow_proposals,
        rate_limit_per_min=p.rate_limit_per_min,
        active=p.active,
        created_at=p.created_at,
        calls_7d=calls,
        no_match_7d=no_match,
        last_call=last,
    )


def _get(session: SessionDep, profile_id: UUID) -> McpProfile:
    p = session.get(McpProfile, profile_id)
    if p is None:
        raise HTTPException(404, "Profilo non trovato")
    return p


def _check_tools(tools: list[str] | None, m: Any) -> None:
    unknown = [t for t in tools or [] if t not in m.mcp.tools]
    if unknown:
        raise HTTPException(400, f"Tool sconosciuti: {', '.join(unknown)}")


@router.get("/mcp-tools", response_model=list[ToolInfo])
def list_tools(m: MethodologyDep) -> list[ToolInfo]:
    return [ToolInfo(name=n, description=d.strip()) for n, d in m.mcp.tools.items()]


@router.get("/mcp-tools/defaults")
def platform_defaults(m: MethodologyDep) -> dict[str, list[str]]:
    return m.mcp.platform_defaults


@router.get("/mcp-profiles", response_model=list[ProfileOut])
def list_profiles(session: SessionDep, m: MethodologyDep) -> list[ProfileOut]:
    profiles = session.scalars(select(McpProfile).order_by(McpProfile.created_at)).all()
    return [_out(session, p, m) for p in profiles]


@router.post("/mcp-profiles", response_model=CreatedProfile, status_code=201)
def post_profile(
    body: ProfileIn, session: SessionDep, tenant: TenantDep, m: MethodologyDep
) -> CreatedProfile:
    _check_tools(body.enabled_tools, m)
    if body.auth_type == "oauth" and not body.oauth_client_id:
        raise HTTPException(400, "Per OAuth indica il client id registrato nell'identity provider")
    try:
        with session.begin_nested():
            profile, key = create_profile(session, tenant, body)
    except IntegrityError as exc:
        raise HTTPException(409, "Client OAuth già associato a un altro profilo") from exc
    return CreatedProfile(profile=_out(session, profile, m), api_key=key)


@router.patch("/mcp-profiles/{profile_id}", response_model=ProfileOut)
def patch_profile(profile_id: UUID, body: ProfilePatch, session: SessionDep, m: MethodologyDep) -> ProfileOut:
    _check_tools(body.enabled_tools, m)
    try:
        with session.begin_nested():
            profile = update_profile(session, _get(session, profile_id), body)
    except IntegrityError as exc:
        raise HTTPException(409, "Client OAuth già associato a un altro profilo") from exc
    return _out(session, profile, m)


@router.post("/mcp-profiles/{profile_id}/rotate-key", response_model=CreatedProfile)
def post_rotate(profile_id: UUID, session: SessionDep, m: MethodologyDep) -> CreatedProfile:
    p = _get(session, profile_id)
    key = rotate_key(session, p)
    return CreatedProfile(profile=_out(session, p, m), api_key=key)


@router.get("/mcp-profiles/{profile_id}/snippets")
def get_snippets(profile_id: UUID, session: SessionDep, lang: str = "it") -> list[dict[str, Any]]:
    s = get_settings()
    return snippets(_get(session, profile_id), s.mcp_public_url, s.oidc_issuer, lang)


@router.get("/mcp-profiles/{profile_id}/usage", response_model=UsageOut)
def get_usage(profile_id: UUID, session: SessionDep, days: int = 30) -> UsageOut:
    _get(session, profile_id)
    since = datetime.now(UTC) - timedelta(days=days)
    logs = session.scalars(
        select(ToolCallLog)
        .where(ToolCallLog.profile_id == profile_id, ToolCallLog.created_at >= since)
        .order_by(ToolCallLog.created_at.desc())
    ).all()
    by_tool: dict[str, int] = {}
    skills: dict[str, int] = {}
    gaps: dict[str, dict[str, Any]] = {}
    for log in logs:
        by_tool[log.tool] = by_tool.get(log.tool, 0) + 1
        for code in log.skill_codes or []:
            skills[code] = skills.get(code, 0) + 1
        if log.no_match:
            query = str(log.arguments.get("task") or log.arguments.get("query") or "")
            g = gaps.setdefault(query.lower(), {"query": query, "count": 0, "last": log.created_at})
            g["count"] += 1
    outcomes = dict(
        session.execute(
            select(SkillOutcome.outcome, func.count())
            .where(SkillOutcome.profile_id == profile_id, SkillOutcome.created_at >= since)
            .group_by(SkillOutcome.outcome)
        ).all()
    )
    titles = dict(session.execute(select(Skill.code, Skill.title)).all())
    return UsageOut(
        calls=len(logs),
        by_tool=by_tool,
        top_skills=[
            (f"{c} {titles.get(c, '')}".strip(), n)
            for c, n in sorted(skills.items(), key=lambda x: -x[1])[:10]
        ],
        no_match_queries=sorted(gaps.values(), key=lambda g: -g["count"])[:20],
        outcomes=outcomes,
        recent=[
            {
                "at": log.created_at,
                "tool": log.tool,
                "arguments": log.arguments,
                "ms": log.latency_ms,
                "no_match": log.no_match,
            }
            for log in logs[:30]
        ],
    )
