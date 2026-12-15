"""Prompts for agentic platforms: per skill × platform and per MCP profile (the agent's instructions)."""

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from skillsgen.api.deps import MethodologyDep, SessionDep, TenantDep, UserDep
from skillsgen.platform_prompts import (
    NotFoundError,
    PromptView,
    agent_prompt,
    set_agent_prompt,
    set_skill_prompt,
    skill_prompts,
)

router = APIRouter(prefix="/api/prompts", tags=["prompts"])


class PromptOut(BaseModel):
    platform: str
    label: str
    text: str
    locked: bool
    paste_hint: str
    updated_by: str | None
    updated_at: datetime | None


class PromptIn(BaseModel):
    text: str


def _out(v: PromptView) -> PromptOut:
    return PromptOut(**v.__dict__)


@router.get("/skills/{code}", response_model=list[PromptOut])
def get_skill_prompts(code: str, session: SessionDep, m: MethodologyDep, lang: str = "it") -> list[PromptOut]:
    try:
        return [_out(v) for v in skill_prompts(session, code, m, lang)]
    except NotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.put("/skills/{code}/{platform}", response_model=list[PromptOut])
def put_skill_prompt(
    code: str,
    platform: str,
    body: PromptIn,
    session: SessionDep,
    tenant: TenantDep,
    m: MethodologyDep,
    user: UserDep,
    lang: str = "it",
) -> list[PromptOut]:
    """The user's text for this platform: locked, no template overwrites it."""
    try:
        set_skill_prompt(session, tenant, code, platform, body.text, m, user)
        return [_out(v) for v in skill_prompts(session, code, m, lang)]
    except NotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/skills/{code}/{platform}/reset", response_model=list[PromptOut])
def reset_skill_prompt(
    code: str,
    platform: str,
    session: SessionDep,
    tenant: TenantDep,
    m: MethodologyDep,
    user: UserDep,
    lang: str = "it",
) -> list[PromptOut]:
    """Back to the draft from the template."""
    try:
        set_skill_prompt(session, tenant, code, platform, None, m, user)
        return [_out(v) for v in skill_prompts(session, code, m, lang)]
    except NotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.get("/profiles/{profile_id}", response_model=PromptOut)
def get_agent_prompt(profile_id: UUID, session: SessionDep, m: MethodologyDep, lang: str = "it") -> PromptOut:
    try:
        return _out(agent_prompt(session, profile_id, m, lang))
    except NotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.put("/profiles/{profile_id}", response_model=PromptOut)
def put_agent_prompt(
    profile_id: UUID,
    body: PromptIn,
    session: SessionDep,
    tenant: TenantDep,
    m: MethodologyDep,
    user: UserDep,
    lang: str = "it",
) -> PromptOut:
    try:
        set_agent_prompt(session, tenant, profile_id, body.text, m, user)
        return _out(agent_prompt(session, profile_id, m, lang))
    except NotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/profiles/{profile_id}/reset", response_model=PromptOut)
def reset_agent_prompt(
    profile_id: UUID,
    session: SessionDep,
    tenant: TenantDep,
    m: MethodologyDep,
    user: UserDep,
    lang: str = "it",
) -> PromptOut:
    try:
        set_agent_prompt(session, tenant, profile_id, None, m, user)
        return _out(agent_prompt(session, profile_id, m, lang))
    except NotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
