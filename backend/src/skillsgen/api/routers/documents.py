"""Upload documents (background ingestion with progress) and list documents with their versions."""

import hashlib
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy import func, select

from skillsgen.api.deps import (
    FactoryDep,
    MethodologyDep,
    SessionDep,
    SessionFactory,
    TenantDep,
    UserDep,
)
from skillsgen.api.jobs import Job, JobAlreadyActiveError, jobs
from skillsgen.domain.models import Chunk, Document, DocumentVersion
from skillsgen.extraction import LLMExtractor
from skillsgen.ingestion import to_markdown
from skillsgen.ingestion.converters import UnsupportedFormatError
from skillsgen.llmconfig import load_llm_config
from skillsgen.methodology import Methodology
from skillsgen.search import configured_embedder
from skillsgen.workers.components import Components, NoExtractorError, build_components
from skillsgen.workers.pipeline import ingest

router = APIRouter(prefix="/api", tags=["documents"])


class VersionOut(BaseModel):
    version: str
    uploaded_at: datetime
    chunks: int


class DocumentOut(BaseModel):
    id: UUID
    code: str
    title: str
    doc_type: str
    authority_rank: int
    versions: list[VersionOut]


@router.get("/documents", response_model=list[DocumentOut])
def list_documents(session: SessionDep) -> list[DocumentOut]:
    out = []
    for doc in session.scalars(select(Document).order_by(Document.code)):
        rows = session.execute(
            select(DocumentVersion.version_label, DocumentVersion.created_at, func.count(Chunk.id))
            .outerjoin(Chunk, Chunk.document_version_id == DocumentVersion.id)
            .where(DocumentVersion.document_id == doc.id)
            .group_by(DocumentVersion.id)
            .order_by(DocumentVersion.created_at.desc())
        ).all()
        out.append(
            DocumentOut(
                id=doc.id,
                code=doc.code,
                title=doc.title,
                doc_type=doc.doc_type.value,
                authority_rank=doc.authority_rank,
                versions=[VersionOut(version=v, uploaded_at=t, chunks=n) for v, t, n in rows],
            )
        )
    return out


def _components(m: Methodology, golden_yaml: bytes | None, factory: SessionFactory) -> Components:
    path = None
    if golden_yaml is not None:
        with tempfile.NamedTemporaryFile(suffix=".yaml", delete=False) as f:
            f.write(golden_yaml)
        path = Path(f.name)
    try:
        with factory() as session:
            llm = load_llm_config(session)
        return build_components(m, path, llm)
    except NoExtractorError as exc:
        raise HTTPException(400, str(exc)) from exc


def _run_job(
    job: Job,
    factory: FactoryDep,
    tenant: UUID,
    text: str,
    components: Components,
    m: Methodology,
    user: str,
) -> None:
    jobs.update(job.id, status="running", message="")
    try:
        with factory() as session:
            result = ingest(
                session,
                tenant,
                text,
                job.filename,
                components.extractor,
                m,
                components.meta_writer,
                created_by=user,
                adjudicator=components.adjudicator,
                planner=components.planner,
                embedder=configured_embedder(),
                on_progress=lambda done, total: jobs.update(job.id, done=done, total=total),
                on_phase=lambda phase: jobs.update(job.id, phase=phase),
            )
            if result.changeset is None:
                jobs.update(job.id, status="duplicate", message="Questa versione è già stata caricata")
                return
            jobs.update(
                job.id,
                status="done",
                phase="",
                message=result.changeset.summary,
                changeset_id=result.changeset.id,
            )
    except Exception as exc:  # reported to the UI; the transaction is rolled back
        jobs.update(job.id, status="failed", phase="", message=f"{type(exc).__name__}: {exc}")


@router.post("/documents", response_model=Job, status_code=202)
async def upload_document(
    factory: FactoryDep,
    tenant: TenantDep,
    m: MethodologyDep,
    user: UserDep,
    file: Annotated[UploadFile, File()],
    golden: Annotated[UploadFile | None, File()] = None,
) -> Job:
    """Starts ingestion in the background; poll GET /api/jobs/{id}. The result is a changeset in review."""
    name = file.filename or "documento.md"
    content = await file.read()
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / name
        path.write_bytes(content)
        try:
            text = to_markdown(path)
        except (UnsupportedFormatError, UnicodeDecodeError) as exc:
            raise HTTPException(415, str(exc)) from exc
    components = _components(m, await golden.read() if golden else None, factory)
    try:
        job = jobs.create(
            name,
            uses_llm=isinstance(components.extractor, LLMExtractor),
            llm_label=components.llm_label,
            content_hash=hashlib.sha256(text.encode()).hexdigest(),
        )
    except JobAlreadyActiveError as exc:
        raise HTTPException(409, f"{exc.job.filename} è già in elaborazione: attendi che finisca.") from exc
    jobs.submit(job.id, lambda: _run_job(job, factory, tenant, text, components, m, user))
    return job


@router.get("/jobs", response_model=list[Job])
def list_jobs() -> list[Job]:
    return jobs.recent()


@router.get("/jobs/{job_id}", response_model=Job)
def get_job(job_id: UUID) -> Job:
    job = jobs.get(job_id)
    if job is None:
        raise HTTPException(404, "Job non trovato")
    return job
