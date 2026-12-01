"""Ingestion pipeline: identify → chunk → register → extract → compose → changeset (for review)."""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from skillsgen.changesets import (
    ExistingElement,
    ExistingNode,
    ExistingSkill,
    ProposedChangeset,
    build_changeset,
    save_changeset,
)
from skillsgen.domain.models import Changeset, SkillElement
from skillsgen.domain.models import Chunk as ChunkRow
from skillsgen.extraction import Extractor, ProgressCallback, extract_document
from skillsgen.ingestion import (
    Chunk,
    ChunkChange,
    DocumentIdentity,
    RegisteredVersion,
    chunk_markdown,
    diff_chunks,
    identify_document,
    register_document_version,
)
from skillsgen.methodology import Methodology
from skillsgen.skills import Composition, compose_skills
from skillsgen.skills.composer import MetaWriter
from skillsgen.skills.repository import active_nodes, active_skills
from skillsgen.taxonomy import TaxonomyProposal, bootstrap_taxonomy


@dataclass
class DryRun:
    identity: DocumentIdentity
    chunks: list[Chunk]
    composition: Composition
    taxonomy: TaxonomyProposal
    changeset: ProposedChangeset


@dataclass
class IngestResult:
    identity: DocumentIdentity
    registered: RegisteredVersion
    changeset: Changeset | None
    composition: Composition | None
    extracted_chunks: int


def propose(
    identity: DocumentIdentity,
    chunks: list[Chunk],
    extractor: Extractor,
    methodology: Methodology,
    meta_writer: MetaWriter | None = None,
    existing_skills: list[ExistingSkill] | None = None,
    existing_nodes: list[ExistingNode] | None = None,
    on_progress: ProgressCallback | None = None,
) -> tuple[Composition, TaxonomyProposal, ProposedChangeset]:
    extracted = extract_document(identity, chunks, extractor, on_progress)
    composition = compose_skills(identity, extracted, methodology, meta_writer)
    taxonomy = bootstrap_taxonomy(composition)
    changeset = build_changeset(
        composition,
        taxonomy,
        methodology,
        existing_skills=existing_skills,
        existing_nodes=existing_nodes,
    )
    return composition, taxonomy, changeset


def dry_run(
    text: str,
    filename: str,
    extractor: Extractor,
    methodology: Methodology,
    meta_writer: MetaWriter | None = None,
) -> DryRun:
    identity = identify_document(text, methodology, filename=filename)
    chunks = chunk_markdown(text, methodology)
    composition, taxonomy, changeset = propose(identity, chunks, extractor, methodology, meta_writer)
    return DryRun(identity, chunks, composition, taxonomy, changeset)


def _existing(session: Session) -> tuple[list[ExistingSkill], list[ExistingNode]]:
    skills = []
    for sk in active_skills(session):
        primary = next((lk.node_id for lk in sk.node_links if lk.role == "primary"), None)
        elements = session.scalars(select(SkillElement).where(SkillElement.skill_id == sk.id)).all()
        skills.append(
            ExistingSkill(
                id=sk.id,
                code=sk.code,
                title=sk.title,
                primary_node_id=primary,
                elements=[ExistingElement(id=e.id, section=e.section.value, text=e.text) for e in elements],
            )
        )
    nodes = [ExistingNode(id=n.id, name=n.name, parent_id=n.parent_id) for n in active_nodes(session)]
    return skills, nodes


def ingest(
    session: Session,
    tenant_id: UUID,
    text: str,
    filename: str,
    extractor: Extractor,
    methodology: Methodology,
    meta_writer: MetaWriter | None = None,
    created_by: str = "system",
    on_progress: ProgressCallback | None = None,
) -> IngestResult:
    """Register the document version and store a changeset for review. Nothing is published here."""
    identity = identify_document(text, methodology, filename=filename)
    chunks = chunk_markdown(text, methodology)
    registered = register_document_version(
        session, tenant_id, identity, chunks, methodology, file_uri=f"upload://{filename}"
    )
    if registered.already_ingested:
        return IngestResult(identity, registered, None, None, 0)

    to_extract = chunks
    if registered.previous is not None:  # new version: only new or modified chunks are re-extracted
        old_rows = session.scalars(
            select(ChunkRow).where(ChunkRow.document_version_id == registered.previous.id)
        ).all()
        old = [Chunk(r.locator, "", [], r.text, r.position) for r in old_rows]
        for c in old:
            c.title = next((n.title for n in chunks if n.locator == c.locator), "")
        changed = {
            d.new.locator
            for d in diff_chunks(old, chunks)
            if d.new is not None and d.change in (ChunkChange.ADDED, ChunkChange.MODIFIED)
        }
        to_extract = [c for c in chunks if c.locator in changed]

    existing_skills, existing_nodes = _existing(session)
    composition, _, proposed = propose(
        identity,
        to_extract,
        extractor,
        methodology,
        meta_writer,
        existing_skills,
        existing_nodes,
        on_progress,
    )
    changeset = save_changeset(
        session, tenant_id, proposed, document_version_id=registered.version.id, created_by=created_by
    )
    return IngestResult(
        identity, registered, changeset, composition, sum(1 for c in to_extract if not c.skipped)
    )
