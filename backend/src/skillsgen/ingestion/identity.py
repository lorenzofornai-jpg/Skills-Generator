"""Recognise a document: code, version, title, type and content hash."""

import hashlib
import re

from pydantic import BaseModel

from skillsgen.domain.models import DocType
from skillsgen.methodology import Methodology

DOC_CODE_RE = re.compile(r"\b([A-Z]{2,5}-[A-Z]{2,6}-\d{2,4})\b")
VERSION_RE = re.compile(
    r"(?<![^\W\d_])(?:Rev\.?|Revision|Revisione|Version|Versione)"
    r"\s*(?:\*\*)?\s*[:|]?\s*(?:\*\*)?\s*(\d+(?:\.\d+)*)",
    re.I,
)
MD_MARKS_RE = re.compile(r"[*_`]+")


class DocumentIdentity(BaseModel):
    code: str
    version: str
    title: str
    doc_type: DocType
    sha256: str


def clean_inline(text: str) -> str:
    """Strip markdown emphasis and collapse whitespace."""
    return re.sub(r"\s+", " ", MD_MARKS_RE.sub("", text)).strip()


def identify_document(
    text: str,
    methodology: Methodology,
    *,
    filename: str = "",
    code: str | None = None,
    version: str | None = None,
    title: str | None = None,
    doc_type: DocType | None = None,
) -> DocumentIdentity:
    """Best-effort identification from the document header; explicit arguments win."""
    head = text[:4000]
    found_code = code or _first(DOC_CODE_RE, head) or _first(DOC_CODE_RE, filename) or ""
    found_version = version or _first(VERSION_RE, head) or _first(VERSION_RE, filename) or "1.0"
    found_title = title or _title(head, found_code, filename)
    prefixes: dict[str, str] = methodology.ingestion.get("code_prefixes", {})
    prefix = found_code.split("-")[0] if found_code else ""
    found_type = doc_type or DocType(prefixes.get(prefix, DocType.OTHER.value))
    return DocumentIdentity(
        code=found_code,
        version=found_version,
        title=found_title,
        doc_type=found_type,
        sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
    )


def _first(pattern: re.Pattern[str], text: str) -> str | None:
    m = pattern.search(text)
    return m.group(1) if m else None


def _title(head: str, code: str, filename: str) -> str:
    # Running header style: "COMPANY | CODE | Title   Rev. x"
    for line in head.splitlines()[:5]:
        if code and code in line and "|" in line:
            parts = [clean_inline(p) for p in line.split("|")]
            for i, p in enumerate(parts):
                if code in p and i + 1 < len(parts):
                    candidate = re.split(r"\s{2,}|\t|Rev\.", parts[i + 1])[0].strip()
                    if candidate:
                        return candidate
    for line in head.splitlines():
        if line.startswith("# "):
            return clean_inline(line[2:])
    return filename.rsplit(".", 1)[0] or "Untitled"
