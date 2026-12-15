"""Skills: list and search, detail with rendered SKILL.md and history, human edits, export."""

from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from skillsgen.api.deps import FactoryDep, MethodologyDep, SessionDep, TenantDep, UserDep
from skillsgen.changesets import (
    ApplyResult,
    NotFoundError,
    add_element,
    create_skill,
    delete_skill,
    deprecate_element,
    edit_element,
    edit_skill,
)
from skillsgen.domain.models import (
    Changeset,
    ElementStatus,
    Section,
    Skill,
    SkillElement,
    SkillNodeLink,
    SkillStatus,
    SkillType,
    SkillVersion,
    TaxonomyNode,
    node_code_is,
)
from skillsgen.domain.schemas import SkillDocument
from skillsgen.search import PostgresSkillStore, StoreScope, configured_embedder, refresh_if_configured
from skillsgen.skills import render_skill_md
from skillsgen.skills.export import export_zip
from skillsgen.skills.repository import load_skill_document

router = APIRouter(prefix="/api/skills", tags=["skills"])


class Usage(BaseModel):
    execute: bool
    validate_action: bool
    validate_output: bool


class SkillListItem(BaseModel):
    code: str
    title: str
    type: str
    status: str
    version: str
    node_code: str | None
    node_name: str | None
    elements: int
    locked_elements: int
    confidence: float
    updated_at: datetime
    usage: Usage
    score: float | None = None


class VersionItem(BaseModel):
    version: str
    published_at: datetime
    changelog: str
    created_by: str | None


def _usage(skill: Skill) -> Usage:
    return Usage(
        execute=skill.usage_execute,
        validate_action=skill.usage_validate_action,
        validate_output=skill.usage_validate_output,
    )


class SkillDetail(BaseModel):
    document: SkillDocument
    usage: Usage
    trigger_tests: list[str]
    locked_fields: list[str]
    markdown: str
    versions: list[VersionItem]


class EditResult(BaseModel):
    version: str
    applied: int


class SkillPatch(BaseModel):
    title: str | None = None
    trigger_description: str | None = None
    trigger_tests: list[str] | None = None
    owner: str | None = None
    usage_execute: bool | None = None
    usage_validate_action: bool | None = None
    usage_validate_output: bool | None = None


class ElementPatch(BaseModel):
    text: str | None = None
    structured: dict[str, Any] | None = None
    section: Section | None = None
    kind: str | None = None
    locked: bool | None = None


class SkillIn(BaseModel):
    node_code: str = Field(min_length=1)
    title: str = Field(min_length=1, max_length=255)
    type: SkillType = SkillType.PROCEDURAL
    trigger_description: str = ""


class CreatedSkill(BaseModel):
    code: str


class ElementIn(BaseModel):
    section: Section
    text: str = Field(min_length=1)
    kind: str = "item"
    structured: dict[str, Any] | None = None


@router.get("", response_model=list[SkillListItem])
def list_skills(
    session: SessionDep,
    factory: FactoryDep,
    m: MethodologyDep,
    q: str | None = None,
    node: str | None = None,
) -> list[SkillListItem]:
    counts = dict(
        session.execute(
            select(SkillElement.skill_id, func.count())
            .where(SkillElement.status == ElementStatus.ACTIVE)
            .group_by(SkillElement.skill_id)
        ).all()
    )
    locked = dict(
        session.execute(
            select(SkillElement.skill_id, func.count())
            .where(SkillElement.status == ElementStatus.ACTIVE, SkillElement.locked.is_(True))
            .group_by(SkillElement.skill_id)
        ).all()
    )
    rows = session.execute(
        select(Skill, TaxonomyNode.code, TaxonomyNode.name, TaxonomyNode.path)
        .outerjoin(SkillNodeLink, (SkillNodeLink.skill_id == Skill.id) & (SkillNodeLink.role == "primary"))
        .outerjoin(TaxonomyNode, TaxonomyNode.id == SkillNodeLink.node_id)
        .where(Skill.merged_into_id.is_(None), Skill.status != SkillStatus.DEPRECATED)
        .order_by(Skill.code)
    ).all()
    if node:
        root = session.scalar(select(TaxonomyNode.path).where(node_code_is(node)))
        rows = [r for r in rows if root and r[3] and (r[3] == root or r[3].startswith(root + "."))]
    scores: dict[str, float] | None = None
    if q:
        store = PostgresSkillStore(
            factory,
            scope=StoreScope(include_drafts=True, instructions_only=False),
            methodology=m,
            embedder=configured_embedder(),
        )
        scores = {c.code: c.score for c in store.search(q, top_k=50)}
        rows = [r for r in rows if r[0].code in scores]
    items = [
        SkillListItem(
            code=sk.code,
            title=sk.title,
            type=sk.type.value,
            status=sk.status.value,
            version=sk.version,
            node_code=ncode,
            node_name=nname,
            elements=counts.get(sk.id, 0),
            locked_elements=locked.get(sk.id, 0),
            confidence=sk.confidence,
            updated_at=sk.updated_at,
            usage=_usage(sk),
            score=scores.get(sk.code) if scores is not None else None,
        )
        for sk, ncode, nname, _ in rows
    ]
    if scores is not None:
        items.sort(key=lambda i: i.score or 0, reverse=True)
    return items


def _skill_or_404(session: SessionDep, code: str) -> Skill:
    skill = session.scalar(select(Skill).where(Skill.code == code))
    if skill is None:
        raise HTTPException(404, f"Skill {code} non trovata")
    return skill


@router.get("/export.zip")
def export_skills(session: SessionDep, m: MethodologyDep, citations: bool = True) -> Response:
    skills = session.scalars(
        select(Skill).where(Skill.status == SkillStatus.PUBLISHED).order_by(Skill.code)
    ).all()
    data = export_zip([load_skill_document(session, s) for s in skills], m, citations=citations)
    return Response(
        data,
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="skills.zip"'},
    )


@router.post("", response_model=CreatedSkill, status_code=201)
def post_skill(
    body: SkillIn, session: SessionDep, tenant: TenantDep, m: MethodologyDep, user: UserDep
) -> CreatedSkill:
    """An empty skill written by hand under a process or sub-process; content is added in the editor."""
    try:
        result = create_skill(
            session, tenant, body.node_code, body.title, body.type, body.trigger_description, m, user
        )
    except NotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    refresh_if_configured(session)
    return CreatedSkill(code=result.created_skills[0])


@router.get("/{code}", response_model=SkillDetail)
def get_skill(code: str, session: SessionDep, m: MethodologyDep) -> SkillDetail:
    skill = _skill_or_404(session, code)
    doc = load_skill_document(session, skill)
    versions = session.execute(
        select(SkillVersion.version, SkillVersion.published_at, SkillVersion.changelog, Changeset.created_by)
        .outerjoin(Changeset, Changeset.id == SkillVersion.changeset_id)
        .where(SkillVersion.skill_id == skill.id)
        .order_by(SkillVersion.published_at.desc())
    ).all()
    return SkillDetail(
        document=doc,
        usage=_usage(skill),
        trigger_tests=list(skill.trigger_tests or []),
        locked_fields=list(skill.locked_fields or []),
        markdown=render_skill_md(doc, m),
        versions=[
            VersionItem(version=v, published_at=t, changelog=c, created_by=u) for v, t, c, u in versions
        ],
    )


@router.get("/{code}/versions/{version}")
def get_skill_version(
    code: str, version: str, session: SessionDep, m: MethodologyDep, format: Literal["md", "json"] = "md"
) -> Response:
    skill = _skill_or_404(session, code)
    snap = session.scalar(
        select(SkillVersion.snapshot).where(
            SkillVersion.skill_id == skill.id, SkillVersion.version == version
        )
    )
    if snap is None:
        raise HTTPException(404, "Versione non trovata")
    doc = SkillDocument.model_validate(snap)
    if format == "json":
        return Response(doc.model_dump_json(), media_type="application/json")
    return Response(render_skill_md(doc, m), media_type="text/markdown; charset=utf-8")


def _edited(session: SessionDep, code: str, result: ApplyResult) -> EditResult:
    refresh_if_configured(session)
    skill = _skill_or_404(session, code)
    return EditResult(version=skill.version, applied=result.applied)


def _call(fn: Any, *args: Any, **kwargs: Any) -> ApplyResult:
    try:
        result: ApplyResult = fn(*args, **kwargs)
    except NotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return result


@router.patch("/{code}", response_model=EditResult)
def patch_skill(
    code: str, body: SkillPatch, session: SessionDep, tenant: TenantDep, m: MethodologyDep, user: UserDep
) -> EditResult:
    fields = body.model_dump(exclude_none=True)
    if not fields:
        raise HTTPException(400, "Nessun campo da modificare")
    return _edited(session, code, _call(edit_skill, session, tenant, code, fields, m, user))


@router.patch("/{code}/elements/{key}", response_model=EditResult)
def patch_element(
    code: str,
    key: str,
    body: ElementPatch,
    session: SessionDep,
    tenant: TenantDep,
    m: MethodologyDep,
    user: UserDep,
) -> EditResult:
    changes = body.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(400, "Nessun campo da modificare")
    return _edited(session, code, _call(edit_element, session, tenant, code, key, changes, m, user))


@router.post("/{code}/elements", response_model=EditResult, status_code=201)
def post_element(
    code: str, body: ElementIn, session: SessionDep, tenant: TenantDep, m: MethodologyDep, user: UserDep
) -> EditResult:
    result = _call(
        add_element,
        session,
        tenant,
        code,
        body.section.value,
        body.text,
        m,
        user,
        kind=body.kind,
        structured=body.structured,
    )
    return _edited(session, code, result)


@router.delete("/{code}/elements/{key}", response_model=EditResult)
def delete_element(
    code: str, key: str, session: SessionDep, tenant: TenantDep, m: MethodologyDep, user: UserDep
) -> EditResult:
    return _edited(session, code, _call(deprecate_element, session, tenant, code, key, m, user))


class DeleteResult(BaseModel):
    deleted: str
    updated_skills: list[str]  # composites that lost the step invoking it


@router.delete("/{code}", response_model=DeleteResult)
def delete_skill_route(
    code: str, session: SessionDep, tenant: TenantDep, m: MethodologyDep, user: UserDep
) -> DeleteResult:
    """Delete a skill: hidden from lists, search, MCP and export; history kept; code never reused."""
    result = _call(delete_skill, session, tenant, code, m, user)
    return DeleteResult(deleted=code, updated_skills=result.updated_skills)
