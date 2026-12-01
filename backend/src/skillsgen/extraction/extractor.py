"""Extract operational elements from chunks.

`Extractor` is the seam: `LLMExtractor` calls a model with the methodology prompt, `GoldenExtractor`
replays a reference extraction (evals, demos, offline runs).
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

import yaml

from skillsgen.domain.schemas import ChunkExtraction
from skillsgen.ingestion import Chunk, DocumentIdentity
from skillsgen.llm import LLMClient, render_template
from skillsgen.methodology import Methodology


@dataclass
class ExtractionContext:
    identity: DocumentIdentity
    known_activities: list[str] = field(default_factory=list)


class Extractor(Protocol):
    def extract(self, chunk: Chunk, ctx: ExtractionContext) -> ChunkExtraction: ...


class LLMExtractor:
    def __init__(self, llm: LLMClient, methodology: Methodology) -> None:
        self.llm = llm
        self.m = methodology

    def build_prompt(self, chunk: Chunk, ctx: ExtractionContext) -> str:
        return render_template(
            self.m.prompt("extract_elements"),
            output_language=self.m.extraction.get("output_language", "italiano"),
            known_activities="\n".join(f"  - {a}" for a in ctx.known_activities) or "  (nessuna)",
            document_title=ctx.identity.title,
            document_code=ctx.identity.code,
            doc_type=ctx.identity.doc_type.value,
            version=ctx.identity.version,
            locator=chunk.locator,
            heading_path=" > ".join(chunk.heading_path),
            chunk_text=chunk.text,
        )

    def extract(self, chunk: Chunk, ctx: ExtractionContext) -> ChunkExtraction:
        return self.llm.structured(
            self.build_prompt(chunk, ctx),
            ChunkExtraction,
            model=self.m.models["extraction"],
            max_tokens=int(self.m.extraction.get("max_tokens", 8000)),
        )


class GoldenExtractor:
    """Reference extraction stored as YAML:
    {document_code, version, chunks: {locator: [elements]}, metadata: {activity: {title, trigger_description,
    trigger_tests}}}. `metadata` replays the write_trigger step (key `__process__` for the composite)."""

    def __init__(self, path: Path) -> None:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        self.document_code: str = data["document_code"]
        self.metadata: dict[str, dict[str, object]] = {
            k.strip().lower(): v for k, v in (data.get("metadata") or {}).items()
        }
        self.chunks: dict[str, ChunkExtraction] = {
            loc: ChunkExtraction.model_validate({"elements": els or []})
            for loc, els in (data.get("chunks") or {}).items()
        }

    def extract(self, chunk: Chunk, ctx: ExtractionContext) -> ChunkExtraction:
        return self.chunks.get(chunk.locator, ChunkExtraction())


@dataclass
class ExtractedChunk:
    chunk: Chunk
    extraction: ChunkExtraction


ProgressCallback = Callable[[int, int], None]


def extract_document(
    identity: DocumentIdentity,
    chunks: list[Chunk],
    extractor: Extractor,
    on_progress: ProgressCallback | None = None,
    known_activities: list[str] | None = None,
) -> list[ExtractedChunk]:
    """Extract chunk by chunk, feeding the activities found so far (and those of existing skills) to keep
    naming consistent across chunks and documents."""
    ctx = ExtractionContext(identity, list(known_activities or []))
    results: list[ExtractedChunk] = []
    todo = [c for c in chunks if not c.skipped]
    for i, chunk in enumerate(todo):
        if on_progress:
            on_progress(i, len(todo))
        extraction = extractor.extract(chunk, ctx)
        for el in extraction.elements:
            if el.activity not in ctx.known_activities:
                ctx.known_activities.append(el.activity)
        results.append(ExtractedChunk(chunk, extraction))
    if on_progress:
        on_progress(len(todo), len(todo))
    return results
