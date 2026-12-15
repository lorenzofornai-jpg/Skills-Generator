"""Taxonomy: flat node list (the UI builds the tree), level-1 domains defined by the user, renaming."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from skillsgen.api.deps import MethodologyDep, SessionDep, TenantDep, UserDep
from skillsgen.changesets import (
    NotFoundError,
    create_domain,
    create_node,
    delete_node,
    move_node,
    rename_node,
    update_node_description,
)
from skillsgen.domain.models import NodeAlias, NodeStatus, Skill, SkillNodeLink, SkillStatus, TaxonomyNode

router = APIRouter(prefix="/api/taxonomy", tags=["taxonomy"])


class NodeOut(BaseModel):
    code: str
    name: str
    kind: str  # domain | process | subprocess
    description: str
    parent_code: str | None
    depth: int
    path: str
    skills: int
    aliases: list[str]
    locked_fields: list[str]


class NodePatch(BaseModel):
    name: str | None = Field(default=None, min_length=1)
    description: str | None = None


class NodeMove(BaseModel):
    parent_code: str | None = None  # None: back to the root


class DomainIn(BaseModel):
    code: str = Field(min_length=1, max_length=4)
    name: str = Field(min_length=1)
    description: str = ""


class NodeIn(BaseModel):
    name: str = Field(min_length=1)
    description: str = ""


class DefaultDomain(BaseModel):
    code: str
    name: str
    description: str


@router.get("", response_model=list[NodeOut])
def list_nodes(session: SessionDep) -> list[NodeOut]:
    nodes = session.scalars(
        select(TaxonomyNode).where(TaxonomyNode.status == NodeStatus.ACTIVE).order_by(TaxonomyNode.path)
    ).all()
    # roots (the user's domains first) in creation order, then every branch in code order
    roots = sorted(
        (n for n in nodes if n.parent_id is None), key=lambda n: (n.kind != "domain", n.created_at)
    )
    root_rank = {n.path.split(".")[0]: i for i, n in enumerate(roots)}
    nodes = sorted(nodes, key=lambda n: (root_rank.get(n.path.split(".")[0], len(roots)), n.path))
    codes = {n.id: n.code for n in nodes}
    skills = dict(
        session.execute(
            select(SkillNodeLink.node_id, func.count())
            .join(Skill, Skill.id == SkillNodeLink.skill_id)
            .where(Skill.status != SkillStatus.DEPRECATED)
            .group_by(SkillNodeLink.node_id)
        ).all()
    )
    aliases: dict[object, list[str]] = {}
    for node_id, alias in session.execute(select(NodeAlias.node_id, NodeAlias.alias)).all():
        aliases.setdefault(node_id, []).append(alias)
    return [
        NodeOut(
            code=n.code,
            name=n.name,
            kind=n.kind,
            description=n.description,
            parent_code=codes.get(n.parent_id) if n.parent_id else None,
            depth=n.depth,
            path=n.path,
            skills=skills.get(n.id, 0),
            aliases=aliases.get(n.id, []),
            locked_fields=list(n.locked_fields or []),
        )
        for n in nodes
    ]


@router.get("/domains/defaults", response_model=list[DefaultDomain])
def default_domains(m: MethodologyDep) -> list[DefaultDomain]:
    """The standard level-1 domains of the methodology, offered when none exists yet."""
    return [DefaultDomain.model_validate(d) for d in m.taxonomy.get("default_domains", [])]


@router.post("/domains", response_model=NodeOut, status_code=201)
def post_domain(
    body: DomainIn, session: SessionDep, tenant: TenantDep, m: MethodologyDep, user: UserDep
) -> NodeOut:
    try:
        create_domain(session, tenant, body.code, body.name, body.description, m, user)
    except ValueError as exc:
        raise HTTPException(409 if "Esiste già" in str(exc) else 422, str(exc)) from exc
    code = body.code.strip().upper()
    return next(n for n in list_nodes(session) if n.code == code)


@router.post("/{code}/children", response_model=NodeOut, status_code=201)
def post_child(
    code: str, body: NodeIn, session: SessionDep, tenant: TenantDep, m: MethodologyDep, user: UserDep
) -> NodeOut:
    """A process under a domain, or a sub-process under a process, added by hand."""
    try:
        _, new_code = create_node(session, tenant, code, body.name, body.description, m, user)
    except NotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return next(n for n in list_nodes(session) if n.code == new_code)


@router.patch("/{code}", response_model=NodeOut)
def patch_node(
    code: str, body: NodePatch, session: SessionDep, tenant: TenantDep, m: MethodologyDep, user: UserDep
) -> NodeOut:
    try:
        if body.name is not None:
            rename_node(session, tenant, code, body.name, m, user)
        if body.description is not None:
            update_node_description(session, tenant, code, body.description, m, user)
    except NotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
    return next(n for n in list_nodes(session) if n.code == code)


@router.post("/{code}/move", response_model=NodeOut)
def post_move(
    code: str, body: NodeMove, session: SessionDep, tenant: TenantDep, m: MethodologyDep, user: UserDep
) -> NodeOut:
    """Move a node and its whole branch under another parent; the old codes keep resolving as aliases."""
    try:
        _, new_code = move_node(session, tenant, code, body.parent_code, m, user)
    except NotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return next(n for n in list_nodes(session) if n.code == new_code)


@router.delete("/{code}", status_code=204)
def delete_node_route(
    code: str, session: SessionDep, tenant: TenantDep, m: MethodologyDep, user: UserDep
) -> None:
    """Delete a node, its branch and the skills that live there (history kept, codes never reused)."""
    try:
        delete_node(session, tenant, code, m, user)
    except NotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
