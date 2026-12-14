"""Ingestion pipeline: identify → chunk → register → extract → compose → reconcile → changeset."""

from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from skillsgen.changesets import (
    ExistingElement,
    ExistingSkill,
    OpType,
    ProposedChangeset,
    SourceContext,
    VersionContext,
    build_changeset,
    save_changeset,
)
from skillsgen.domain.models import (
    Changeset,
    Document,
    DocumentVersion,
    ElementSource,
    ElementStatus,
    SkillElement,
    SkillType,
)
from skillsgen.domain.models import Chunk as ChunkRow
from skillsgen.extraction import Extractor, ProgressCallback, extract_document
from skillsgen.extraction.quality import check_extraction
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
from skillsgen.llm import Embedder
from skillsgen.methodology import Methodology
from skillsgen.reconciliation import Adjudicator
from skillsgen.skills import Composition, DraftSource, compose_skills
from skillsgen.skills.composer import MetaWriter
from skillsgen.skills.lint import best_practice_issues
from skillsgen.skills.repository import active_nodes, active_skills
from skillsgen.taxonomy import (
    Domain,
    ExistingProcess,
    ExistingSubprocess,
    ExistingTaxonomy,
    TaxonomyPlanner,
    TaxonomyProposal,
    propose_taxonomy,
)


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


@dataclass
class Existing:
    skills: list[ExistingSkill]
    taxonomy: ExistingTaxonomy
    ranks: dict[str, int]


PhaseCallback = Callable[[str], None]
"""Called with the stage being entered: extracting, composing, reconciling, saving."""


def propose(
    identity: DocumentIdentity,
    chunks: list[Chunk],
    extractor: Extractor,
    methodology: Methodology,
    meta_writer: MetaWriter | None = None,
    existing: Existing | None = None,
    on_progress: ProgressCallback | None = None,
    adjudicator: Adjudicator | None = None,
    version: VersionContext | None = None,
    authority_rank: int = 50,
    embedder: Embedder | None = None,
    on_phase: PhaseCallback | None = None,
    planner: TaxonomyPlanner | None = None,
) -> tuple[Composition, TaxonomyProposal, ProposedChangeset]:
    def phase(name: str) -> None:
        if on_phase:
            on_phase(name)

    existing = existing or Existing([], ExistingTaxonomy(), {})
    known = [s.title for s in existing.skills]
    phase("extracting")
    extracted = extract_document(identity, chunks, extractor, on_progress, known_activities=known)
    extracted, quality = check_extraction(extracted, methodology)
    phase("composing")
    composition = compose_skills(identity, extracted, methodology, meta_writer)
    composition, taxonomy = propose_taxonomy(
        composition, methodology, existing.taxonomy, planner, meta_writer
    )
    phase("reconciling")
    changeset = build_changeset(
        composition,
        taxonomy,
        methodology,
        existing_skills=existing.skills,
        adjudicator=adjudicator,
        sources=SourceContext(
            identity.code, authority_rank, {**existing.ranks, identity.code: authority_rank}
        ),
        version=version,
    )
    changeset.notes = (
        taxonomy.notes + quality.notes() + _best_practice_notes(composition, changeset, methodology)
    )
    return composition, taxonomy, changeset


def _best_practice_notes(
    composition: Composition, changeset: ProposedChangeset, methodology: Methodology
) -> list[str]:
    """One note per new skill that departs from the skill authoring best practices."""
    new_refs = {op.target_ref for op in changeset.operations if op.op_type is OpType.CREATE_SKILL}
    notes = []
    for skill in composition.skills:
        if skill.ref not in new_refs:
            continue
        issues = best_practice_issues(
            title=skill.title,
            name=skill.name,
            description=skill.trigger_description,
            trigger_tests=skill.trigger_tests,
            elements=[(e.section, e.text) for e in skill.elements],
            methodology=methodology,
            composite=skill.type is SkillType.COMPOSITE,
        )
        if issues:
            notes.append(f"Best practice, «{skill.title}»: " + "; ".join(issues))
    return notes


def dry_run(
    text: str,
    filename: str,
    extractor: Extractor,
    methodology: Methodology,
    meta_writer: MetaWriter | None = None,
) -> DryRun:
    identity = identify_document(text, methodology, filename=filename)
    chunks = chunk_markdown(text, methodology)
    rank = methodology.sources.get("authority_rank", {}).get(identity.doc_type.value, 50)
    composition, taxonomy, changeset = propose(
        identity, chunks, extractor, methodology, meta_writer, authority_rank=rank
    )
    return DryRun(identity, chunks, composition, taxonomy, changeset)


def load_existing(session: Session) -> Existing:
    """Snapshot of current content for reconciliation (only sources that support an element)."""
    source_rows = session.execute(
        select(ElementSource.element_id, Document.code, DocumentVersion.version_label)
        .join(ChunkRow, ChunkRow.id == ElementSource.chunk_id)
        .join(DocumentVersion, DocumentVersion.id == ChunkRow.document_version_id)
        .join(Document, Document.id == DocumentVersion.document_id)
        .where(ElementSource.support == "supports")
        .order_by(DocumentVersion.created_at)
    ).all()
    versions: dict[UUID, dict[str, str]] = {}
    for element_id, code, label in source_rows:
        versions.setdefault(element_id, {})[code] = label  # latest version wins (ordered by date)

    skills = []
    for sk in active_skills(session):
        primary = next((lk.node_id for lk in sk.node_links if lk.role == "primary"), None)
        elements = session.scalars(
            select(SkillElement).where(
                SkillElement.skill_id == sk.id, SkillElement.status == ElementStatus.ACTIVE
            )
        ).all()
        skills.append(
            ExistingSkill(
                id=sk.id,
                code=sk.code,
                title=sk.title,
                primary_node_id=primary,
                type=sk.type,
                elements=[
                    ExistingElement(
                        id=e.id,
                        section=e.section.value,
                        text=e.text,
                        kind=e.kind,
                        structured=e.structured,
                        locked=e.locked,
                        source_versions=versions.get(e.id, {}),
                        embedding=list(e.embedding) if e.embedding is not None else None,
                    )
                    for e in elements
                ],
            )
        )
    ranks = {
        code: rank for code, rank in session.execute(select(Document.code, Document.authority_rank)).all()
    }
    return Existing(skills, load_taxonomy(session, skills), ranks)


def load_taxonomy(session: Session, skills: list[ExistingSkill]) -> ExistingTaxonomy:
    nodes = active_nodes(session)
    titles: dict[UUID, list[str]] = {}
    for s in skills:
        if s.primary_node_id is not None:
            titles.setdefault(s.primary_node_id, []).append(s.title)
    domains = [
        Domain(id=n.id, code=n.code, name=n.name, description=n.description)
        for n in nodes
        if n.kind == "domain"
    ]
    domain_ids = {d.id for d in domains}
    processes = []
    for n in nodes:
        if n.kind != "process" or (n.parent_id is not None and n.parent_id not in domain_ids):
            continue
        subs = [
            ExistingSubprocess(id=c.id, code=c.code, name=c.name, skill_titles=titles.get(c.id, []))
            for c in nodes
            if c.parent_id == n.id and c.kind == "subprocess"
        ]
        processes.append(
            ExistingProcess(id=n.id, code=n.code, name=n.name, domain_id=n.parent_id, subprocesses=subs)
        )
    return ExistingTaxonomy(domains=domains, processes=processes)


def _version_context(
    session: Session, identity: DocumentIdentity, previous: DocumentVersion, chunks: list[Chunk]
) -> tuple[VersionContext, list[Chunk]]:
    """Diff with the previous version: chunks to extract, sources to move, elements affected."""
    old_rows = session.scalars(select(ChunkRow).where(ChunkRow.document_version_id == previous.id)).all()
    titles = {c.locator: c.title for c in chunks}
    old = [Chunk(r.locator, titles.get(r.locator, ""), [], r.text, r.position) for r in old_rows]
    row_by_locator = {r.locator: r for r in old_rows}

    unchanged: dict[UUID, Chunk] = {}  # old chunk id -> new chunk
    to_extract: set[str] = set()
    for d in diff_chunks(old, chunks):
        if d.change is ChunkChange.UNCHANGED and d.old and d.new:
            unchanged[row_by_locator[d.old.locator].id] = d.new
        elif d.change in (ChunkChange.ADDED, ChunkChange.MODIFIED) and d.new:
            to_extract.add(d.new.locator)

    refs = session.execute(
        select(ElementSource.element_id, ElementSource.chunk_id)
        .join(SkillElement, SkillElement.id == ElementSource.element_id)
        .where(
            ElementSource.chunk_id.in_([r.id for r in old_rows]),
            ElementSource.support == "supports",
            SkillElement.status == ElementStatus.ACTIVE,
        )
    ).all()
    supported_elsewhere = set(
        session.scalars(
            select(ElementSource.element_id)
            .join(ChunkRow, ChunkRow.id == ElementSource.chunk_id)
            .join(DocumentVersion, DocumentVersion.id == ChunkRow.document_version_id)
            .where(DocumentVersion.document_id != previous.document_id, ElementSource.support == "supports")
        ).all()
    )
    ctx = VersionContext(document_code=identity.code)
    for element_id, chunk_id in refs:
        if chunk_id in unchanged:
            ctx.moved_sources.setdefault(element_id, []).append(
                DraftSource(
                    document_code=identity.code, version=identity.version, locator=unchanged[chunk_id].locator
                )
            )
    for element_id, _ in refs:
        if element_id not in ctx.moved_sources:
            ctx.affected[element_id] = element_id in supported_elsewhere
    return ctx, [c for c in chunks if c.locator in to_extract]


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
    adjudicator: Adjudicator | None = None,
    embedder: Embedder | None = None,
    on_phase: PhaseCallback | None = None,
    planner: TaxonomyPlanner | None = None,
) -> IngestResult:
    """Register the document version and store a changeset for review. Nothing is published here."""
    identity = identify_document(text, methodology, filename=filename)
    chunks = chunk_markdown(text, methodology)
    registered = register_document_version(
        session, tenant_id, identity, chunks, methodology, file_uri=f"upload://{filename}"
    )
    if registered.already_ingested:
        return IngestResult(identity, registered, None, None, 0)

    version: VersionContext | None = None
    to_extract = chunks
    if registered.previous is not None:  # new version: only new or modified chunks are re-extracted
        version, to_extract = _version_context(session, identity, registered.previous, chunks)

    composition, _, proposed = propose(
        identity,
        to_extract,
        extractor,
        methodology,
        meta_writer,
        load_existing(session),
        on_progress,
        adjudicator,
        version,
        registered.document.authority_rank,
        embedder,
        on_phase,
        planner,
    )
    if on_phase:
        on_phase("saving")
    changeset = save_changeset(
        session, tenant_id, proposed, document_version_id=registered.version.id, created_by=created_by
    )
    return IngestResult(
        identity, registered, changeset, composition, sum(1 for c in to_extract if not c.skipped)
    )
