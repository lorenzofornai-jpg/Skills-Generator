"""Convert source files to markdown before chunking.

Markdown and text pass through. DOCX, PPTX and PDF use light converters (python-docx, python-pptx, pypdf:
a few MB, no machine-learning stack), which keep headings, lists and tables. Docling (optional extra
`parsing`, which pulls in PyTorch and several GB) is used instead when installed and enabled with
SKILLSGEN_USE_DOCLING=1: it reads scanned PDFs and complex layouts better.
BPMN, XPDL and ARIS AML get dedicated parsers in a later milestone.
"""

import os
import re
from pathlib import Path
from typing import Any

TEXT_SUFFIXES = {".md", ".markdown", ".txt"}
OFFICE_SUFFIXES = {".pdf", ".docx", ".pptx"}
DOCLING_SUFFIXES = {".pdf", ".docx", ".pptx", ".html"}


class UnsupportedFormatError(ValueError):
    pass


def to_markdown(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in TEXT_SUFFIXES:
        return path.read_text(encoding="utf-8")
    if suffix in DOCLING_SUFFIXES and (os.environ.get("SKILLSGEN_USE_DOCLING") == "1" or suffix == ".html"):
        return _docling(path)
    if suffix == ".docx":
        return docx_to_markdown(path)
    if suffix == ".pptx":
        return pptx_to_markdown(path)
    if suffix == ".pdf":
        return pdf_to_markdown(path)
    raise UnsupportedFormatError(f"Unsupported format: {suffix}")


def _docling(path: Path) -> str:
    try:
        from docling.document_converter import DocumentConverter
    except ImportError as exc:
        raise UnsupportedFormatError(
            f"{path.suffix} needs the optional dependency: pip install 'skillsgen[parsing]'"
        ) from exc
    result = DocumentConverter().convert(str(path))
    return str(result.document.export_to_markdown())


def _cell(text: str) -> str:
    return re.sub(r"\s+", " ", text).replace("|", "/").strip()


def _table(rows: list[list[str]]) -> str:
    rows = [r for r in rows if any(c.strip() for c in r)]
    if not rows:
        return ""
    width = max(len(r) for r in rows)
    rows = [[_cell(c) for c in r] + [""] * (width - len(r)) for r in rows]
    lines = ["| " + " | ".join(rows[0]) + " |", "|" + " --- |" * width]
    lines += ["| " + " | ".join(r) + " |" for r in rows[1:]]
    return "\n".join(lines)


def docx_to_markdown(path: Path) -> str:
    """Headings (Heading n / Title styles), list items and tables, in document order."""
    try:
        from docx import Document
        from docx.table import Table
        from docx.text.paragraph import Paragraph
    except ImportError as exc:
        raise UnsupportedFormatError(".docx needs python-docx: pip install python-docx") from exc
    doc: Any = Document(str(path))
    out: list[str] = []
    for block in doc.element.body.iterchildren():
        tag = block.tag.rsplit("}", 1)[-1]
        if tag == "tbl":
            table = Table(block, doc)
            rows = []
            for row in table.rows:
                cells: list[str] = []
                for cell in row.cells:  # merged cells repeat: keep one copy
                    text = cell.text
                    if not cells or text != cells[-1] or not text:
                        cells.append(text)
                rows.append(cells)
            out.append(_table(rows))
        elif tag == "p":
            p = Paragraph(block, doc)
            text = p.text.strip()
            if not text:
                continue
            style = (p.style.name if p.style is not None else "").lower()
            level = re.search(r"heading (\d)|titolo (\d)", style)
            if style in {"title", "titolo"}:
                out.append(f"# {text}")
            elif level:
                out.append("#" * (int(level.group(1) or level.group(2)) + 1) + " " + text)
            elif "list" in style or "elenco" in style:
                out.append(f"- {text}")
            else:
                out.append(text)
    return "\n\n".join(x for x in out if x)


def pptx_to_markdown(path: Path) -> str:
    """One section per slide: title as heading, text frames as paragraphs, tables as tables."""
    try:
        from pptx import Presentation
    except ImportError as exc:
        raise UnsupportedFormatError(".pptx needs python-pptx: pip install python-pptx") from exc
    out: list[str] = []
    for i, slide in enumerate(Presentation(str(path)).slides, start=1):
        title = slide.shapes.title.text_frame.text.strip() if slide.shapes.title is not None else ""
        out.append(f"## {title or f'Slide {i}'}")
        for shape in slide.shapes:
            if shape == slide.shapes.title:
                continue
            if getattr(shape, "has_table", False):
                out.append(_table([[c.text for c in row.cells] for row in shape.table.rows]))
            elif getattr(shape, "has_text_frame", False):
                for para in shape.text_frame.paragraphs:
                    text = "".join(r.text for r in para.runs).strip()
                    if text:
                        out.append(("  " * para.level) + f"- {text}" if para.level else text)
    return "\n\n".join(x for x in out if x)


def pdf_to_markdown(path: Path) -> str:
    """Text of each page. Numbered lines like "3.2 Approvals" become headings so chunking finds sections;
    tables come out as plain text (scanned PDFs need Docling)."""
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise UnsupportedFormatError(".pdf needs pypdf: pip install pypdf") from exc
    lines: list[str] = []
    for page in PdfReader(str(path)).pages:
        for raw in (page.extract_text() or "").splitlines():
            line = raw.strip()
            if not line:
                continue
            m = re.match(r"^(\d+(?:\.\d+){0,3})\.?\s+([A-ZÀ-Ü][^.!?]{2,80})$", line)
            if m:
                lines.append("\n" + "#" * (m.group(1).count(".") + 2) + " " + line + "\n")
            else:
                lines.append(line)
    text = "\n".join(lines)
    if not text.strip():
        raise UnsupportedFormatError("The PDF has no text layer (scanned?): enable Docling to read it")
    return text
