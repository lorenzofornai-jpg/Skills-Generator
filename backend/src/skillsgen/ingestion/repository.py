"""Persist documents, versions and chunks. Ingestion owns these tables (not taxonomy/skills)."""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from skillsgen.domain.models import Chunk as ChunkRow
from skillsgen.domain.models import Document, DocumentVersion
from skillsgen.ingestion.chunking import Chunk
from skillsgen.ingestion.identity import DocumentIdentity
from skillsgen.methodology import Methodology


@dataclass
class RegisteredVersion:
    document: Document
    version: DocumentVersion
    previous: DocumentVersion | None
    already_ingested: bool


def register_document_version(
    session: Session,
    tenant_id: UUID,
    identity: DocumentIdentity,
    chunks: list[Chunk],
    methodology: Methodology,
    file_uri: str,
) -> RegisteredVersion:
    """Find the document by code (or create it) and add this version with its chunks.

    Re-uploading identical content returns the existing version with `already_ingested=True`.
    """
    doc = None
    if identity.code:
        doc = session.scalar(select(Document).where(Document.code == identity.code))
    if doc is None:
        rank = methodology.sources.get("authority_rank", {}).get(identity.doc_type.value, 10)
        doc = Document(
            tenant_id=tenant_id,
            code=identity.code,
            title=identity.title,
            doc_type=identity.doc_type,
            authority_rank=rank,
        )
        session.add(doc)
        session.flush()

    versions = session.scalars(
        select(DocumentVersion)
        .where(DocumentVersion.document_id == doc.id)
        .order_by(DocumentVersion.created_at.desc())
    ).all()
    same = next((v for v in versions if v.sha256 == identity.sha256), None)
    if same is not None:
        return RegisteredVersion(doc, same, None, already_ingested=True)

    previous = versions[0] if versions else None
    version = DocumentVersion(
        tenant_id=tenant_id,
        document_id=doc.id,
        version_label=identity.version,
        file_uri=file_uri,
        sha256=identity.sha256,
        supersedes_id=previous.id if previous else None,
    )
    session.add(version)
    session.flush()
    session.add_all(
        ChunkRow(
            tenant_id=tenant_id,
            document_version_id=version.id,
            locator=c.locator,
            position=c.position,
            text=c.text,
            content_hash=c.content_hash,
        )
        for c in chunks
    )
    session.flush()
    return RegisteredVersion(doc, version, previous, already_ingested=False)
