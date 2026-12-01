"""Taxonomy: flat node list (the UI builds the tree) and renaming."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from skillsgen.api.deps import MethodologyDep, SessionDep, TenantDep, UserDep
from skillsgen.changesets import NotFoundError, rename_node
from skillsgen.domain.models import NodeAlias, NodeStatus, SkillNodeLink, TaxonomyNode

router = APIRouter(prefix="/api/taxonomy", tags=["taxonomy"])


class NodeOut(BaseModel):
    code: str
    name: str
    description: str
    parent_code: str | None
    depth: int
    path: str
    skills: int
    aliases: list[str]
    locked_fields: list[str]


class NodePatch(BaseModel):
    name: str = Field(min_length=1)


@router.get("", response_model=list[NodeOut])
def list_nodes(session: SessionDep) -> list[NodeOut]:
    nodes = session.scalars(
        select(TaxonomyNode).where(TaxonomyNode.status == NodeStatus.ACTIVE).order_by(TaxonomyNode.path)
    ).all()
    codes = {n.id: n.code for n in nodes}
    skills = dict(
        session.execute(select(SkillNodeLink.node_id, func.count()).group_by(SkillNodeLink.node_id)).all()
    )
    aliases: dict[object, list[str]] = {}
    for node_id, alias in session.execute(select(NodeAlias.node_id, NodeAlias.alias)).all():
        aliases.setdefault(node_id, []).append(alias)
    return [
        NodeOut(
            code=n.code,
            name=n.name,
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


@router.patch("/{code}", response_model=NodeOut)
def patch_node(
    code: str, body: NodePatch, session: SessionDep, tenant: TenantDep, m: MethodologyDep, user: UserDep
) -> NodeOut:
    try:
        rename_node(session, tenant, code, body.name, m, user)
    except NotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
    node = next(n for n in list_nodes(session) if n.code == code)
    return node
