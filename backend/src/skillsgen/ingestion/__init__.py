"""Document ingestion: identity and versioning, conversion to markdown, chunking with stable locators,
per-chunk diff between versions."""

from skillsgen.ingestion.chunking import Chunk, ChunkChange, ChunkDiff, chunk_markdown, diff_chunks
from skillsgen.ingestion.converters import to_markdown
from skillsgen.ingestion.identity import DocumentIdentity, clean_inline, identify_document
from skillsgen.ingestion.repository import RegisteredVersion, register_document_version

__all__ = [
    "Chunk",
    "ChunkChange",
    "ChunkDiff",
    "DocumentIdentity",
    "RegisteredVersion",
    "chunk_markdown",
    "clean_inline",
    "diff_chunks",
    "identify_document",
    "register_document_version",
    "to_markdown",
]
