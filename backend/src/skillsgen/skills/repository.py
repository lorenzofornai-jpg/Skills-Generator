"""Read-side access to skills and taxonomy in the database (tenant-scoped sessions)."""

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from skillsgen.domain.models import (
    Chunk,
    Document,
    DocumentVersion,
    ElementSource,
    ElementStatus,
    NodeStatus,
    Skill,
    SkillElement,
    SkillNodeLink,
    SkillResource,
    SkillStatus,
    TaxonomyNode,
)
from skillsgen.domain.schemas import Element, NodeRef, SkillDocument, SourceRef


def node_ref(node: TaxonomyNode) -> NodeRef:
    return NodeRef(code=node.code, name=node.name, path=node.path)


def load_skill_document(session: Session, skill: Skill) -> SkillDocument:
    links = session.scalars(select(SkillNodeLink).where(SkillNodeLink.skill_id == skill.id)).all()
    nodes = {
        n.id: n
        for n in session.scalars(
            select(TaxonomyNode).where(TaxonomyNode.id.in_([lk.node_id for lk in links]))
        )
    }
    primary = next((nodes[lk.node_id] for lk in links if lk.role == "primary"), None)
    secondary = [node_ref(nodes[lk.node_id]) for lk in links if lk.role != "primary"]

    elements = session.scalars(
        select(SkillElement)
        .where(SkillElement.skill_id == skill.id, SkillElement.status == ElementStatus.ACTIVE)
        .order_by(SkillElement.position)
    ).all()
    source_rows = session.execute(
        select(
            ElementSource.element_id,
            Document.code,
            DocumentVersion.version_label,
            Chunk.locator,
            ElementSource.support,
        )
        .join(Chunk, Chunk.id == ElementSource.chunk_id)
        .join(DocumentVersion, DocumentVersion.id == Chunk.document_version_id)
        .join(Document, Document.id == DocumentVersion.document_id)
        .where(ElementSource.element_id.in_([e.id for e in elements]))
        .order_by(Document.code, Chunk.position)
    ).all()
    sources: dict[object, list[SourceRef]] = {}
    contradicted: dict[object, list[SourceRef]] = {}
    for element_id, code, version, locator, support in source_rows:
        target = sources if support == "supports" else contradicted
        target.setdefault(element_id, []).append(
            SourceRef(document_code=code, version=version, locator=locator)
        )

    resources = session.scalars(select(SkillResource.name).where(SkillResource.skill_id == skill.id)).all()
    return SkillDocument(
        code=skill.code,
        name=skill.name,
        title=skill.title,
        type=skill.type,
        status=skill.status,
        version=skill.version,
        owner=skill.owner,
        trigger_description=skill.trigger_description,
        confidence=skill.confidence,
        primary_node=node_ref(primary) if primary else NodeRef(code="", name="", path=""),
        secondary_nodes=secondary,
        methodology_version=skill.methodology_version,
        elements=[
            Element(
                key=e.key,
                section=e.section,
                kind=e.kind,
                text=e.text,
                structured=e.structured,
                locked=e.locked,
                confidence=e.confidence,
                sources=sources.get(e.id, []),
                contradicted_by=contradicted.get(e.id, []),
            )
            for e in elements
        ],
        resources=list(resources),
    )


def active_skills(session: Session) -> list[Skill]:
    return list(
        session.scalars(
            select(Skill)
            .where(Skill.merged_into_id.is_(None), Skill.status != SkillStatus.DEPRECATED)
            .options(selectinload(Skill.node_links))
        )
    )


def active_nodes(session: Session) -> list[TaxonomyNode]:
    return list(session.scalars(select(TaxonomyNode).where(TaxonomyNode.status == NodeStatus.ACTIVE)))
