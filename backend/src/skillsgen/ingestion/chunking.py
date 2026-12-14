"""Split a markdown document into section chunks with stable locators, and diff two versions.

Locators come from section numbers ("§7.1.1"); unnumbered sub-headings are appended to the parent
locator ("§3.2/Buyer / Category Manager"). Content before the first heading has locator "§0".
"""

import hashlib
import re
from dataclasses import dataclass, field
from enum import StrEnum

from skillsgen.ingestion.identity import clean_inline
from skillsgen.methodology import Methodology

HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
SECTION_NO_RE = re.compile(r"^(\d+(?:\.\d+)*)\.?\s+(.*)$")


@dataclass
class Chunk:
    locator: str
    title: str
    heading_path: list[str]
    text: str
    position: int
    skipped: bool = False  # non-operational section (document control, TOC...)
    content_hash: str = field(init=False)

    def __post_init__(self) -> None:
        normalized = re.sub(r"\s+", " ", self.text).strip().lower()
        self.content_hash = hashlib.sha256(normalized.encode("utf-8")).hexdigest()


@dataclass
class _Heading:
    level: int
    number: str | None
    title: str
    locator: str


def chunk_markdown(text: str, methodology: Methodology) -> list[Chunk]:
    skip_titles = [s.lower() for s in methodology.ingestion.get("skip_sections", [])]
    metadata_labels = [s.lower() for s in methodology.ingestion.get("metadata_labels", [])]
    metadata_min = int(methodology.ingestion.get("metadata_min_labels", 3))
    metadata_max_chars = int(methodology.ingestion.get("metadata_max_chars", 1500))

    def is_metadata(body: str) -> bool:
        """Cover page, header or document-control table: labels like code, version, owner, classification."""
        low = body.lower()
        return len(body) <= metadata_max_chars and sum(lb in low for lb in metadata_labels) >= metadata_min

    max_chars = int(methodology.ingestion.get("max_chunk_chars", 6000))
    # a document with no headings at all (plain text, a PDF that lost its structure) is all content:
    # its "front matter" must not be skipped
    has_headings = any(HEADING_RE.match(line.strip()) for line in text.splitlines())

    chunks: list[Chunk] = []
    stack: list[_Heading] = []
    buffer: list[str] = []
    current: _Heading | None = None

    def flush() -> None:
        body = "\n".join(buffer).strip()
        buffer.clear()
        if not _has_content(body):
            return
        locator = current.locator if current else "§0"
        title = current.title if current else ("Front matter" if has_headings else "Testo")
        path = [h.title for h in stack] if current else []
        skipped = (
            (current is None and has_headings)
            or any(any(h.title.lower().startswith(s) for s in skip_titles) for h in stack)
            or (bool(metadata_labels) and is_metadata(f"{current.title if current else ''}\n{body}"))
        )
        for i, part in enumerate(_split(body, max_chars)):
            loc = locator if i == 0 else f"{locator}#{i + 1}"
            chunks.append(Chunk(loc, title, path, part, len(chunks), skipped=skipped))

    for line in text.splitlines():
        m = HEADING_RE.match(line.strip())
        if not m:
            buffer.append(line.rstrip())
            continue
        flush()
        level = len(m.group(1))
        raw_title = clean_inline(m.group(2))
        if not raw_title:
            continue
        num_match = SECTION_NO_RE.match(raw_title)
        number = num_match.group(1) if num_match else None
        title = num_match.group(2).strip() if num_match else raw_title
        while stack and stack[-1].level >= level:
            stack.pop()
        if number:
            locator = f"§{number}"
        elif stack:
            locator = f"{stack[-1].locator}/{title}"
        else:
            locator = f"§{title}"
        current = _Heading(level, number, title, locator)
        stack.append(current)
    flush()
    return chunks


def _has_content(body: str) -> bool:
    return bool(re.sub(r"[\s|\-*_#>]+", "", body))


def _split(body: str, max_chars: int) -> list[str]:
    """Paragraphs up to max_chars; a text without blank lines is split by lines, a single huge line by
    sentences, so no chunk is ever far larger than the limit."""
    if len(body) <= max_chars:
        return [body]
    units = body.split("\n\n")
    if max(len(u) for u in units) > max_chars:
        units = [piece for u in units for piece in (u.splitlines() if len(u) > max_chars else [u])]
    if max(len(u) for u in units) > max_chars:
        units = [
            piece for u in units for piece in (re.split(r"(?<=[.!?;])\s+", u) if len(u) > max_chars else [u])
        ]
    parts: list[str] = []
    current = ""
    for unit in units:
        if current and len(current) + len(unit) > max_chars:
            parts.append(current.strip())
            current = ""
        current += unit + "\n\n"
    if current.strip():
        parts.append(current.strip())
    return parts


class ChunkChange(StrEnum):
    UNCHANGED = "unchanged"
    MODIFIED = "modified"
    ADDED = "added"
    REMOVED = "removed"


@dataclass(frozen=True)
class ChunkDiff:
    change: ChunkChange
    old: Chunk | None
    new: Chunk | None


def diff_chunks(old: list[Chunk], new: list[Chunk]) -> list[ChunkDiff]:
    """Pair chunks by locator, then by title for renumbered sections, then by identical content."""
    old_by_loc = {c.locator: c for c in old}
    paired_old: set[str] = set()
    result: list[ChunkDiff] = []
    unmatched_new: list[Chunk] = []

    for c in new:
        o = old_by_loc.get(c.locator)
        if o is None:
            unmatched_new.append(c)
            continue
        paired_old.add(o.locator)
        change = ChunkChange.UNCHANGED if o.content_hash == c.content_hash else ChunkChange.MODIFIED
        result.append(ChunkDiff(change, o, c))

    remaining = [o for o in old if o.locator not in paired_old]
    for c in unmatched_new:
        match = next((o for o in remaining if o.content_hash == c.content_hash), None)
        match = match or next((o for o in remaining if o.title.lower() == c.title.lower()), None)
        if match is None:
            result.append(ChunkDiff(ChunkChange.ADDED, None, c))
            continue
        remaining.remove(match)
        change = ChunkChange.UNCHANGED if match.content_hash == c.content_hash else ChunkChange.MODIFIED
        result.append(ChunkDiff(change, match, c))

    result += [ChunkDiff(ChunkChange.REMOVED, o, None) for o in remaining]
    return result
