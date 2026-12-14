"""Convert source files to markdown before chunking.

Markdown and text pass through. DOCX, PPTX and PDF use light converters (python-docx, python-pptx, pdfplumber:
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
    """Rebuild the structure a PDF has lost: headings from font size and weight (larger than the body text,
    or a short line all in bold), paragraphs from vertical gaps, page headers and footers dropped.
    Scanned PDFs have no text layer: they need Docling (OCR)."""
    try:
        import pdfplumber
    except ImportError as exc:
        raise UnsupportedFormatError(".pdf needs pdfplumber: pip install pdfplumber") from exc

    lines: list[dict[str, Any]] = []  # text, size, bold, top, gap, page
    with pdfplumber.open(str(path)) as pdf:
        for page_no, page in enumerate(pdf.pages):
            previous_bottom = None
            for line in page.extract_text_lines(keep_blank_chars=False):
                chars = [c for c in line["chars"] if c["text"].strip()]
                if not chars:
                    continue
                sizes: dict[float, int] = {}
                for c in chars:
                    sizes[round(c["size"], 1)] = sizes.get(round(c["size"], 1), 0) + 1
                gap = 0.0 if previous_bottom is None else line["top"] - previous_bottom
                lines.append(
                    {
                        "text": line["text"].strip(),
                        "size": max(sizes, key=lambda k: sizes[k]),
                        "bold": all("bold" in str(c.get("fontname", "")).lower() for c in chars),
                        "gap": gap,
                        "page": page_no,
                    }
                )
                previous_bottom = line["bottom"]
    if not lines:
        raise UnsupportedFormatError("The PDF has no text layer (scanned?): enable Docling to read it")

    # page headers and footers: the same short line on most pages (dates, URLs, page numbers)
    pages = max(line["page"] for line in lines) + 1
    if pages >= 3:

        def key(text: str) -> str:
            return re.sub(r"\d+", "#", text)

        counts: dict[str, set[int]] = {}
        for line in lines:
            counts.setdefault(key(line["text"]), set()).add(line["page"])
        repeated = {k for k, on in counts.items() if len(on) >= pages * 0.6 and len(k) < 120}
        lines = [line for line in lines if key(line["text"]) not in repeated]

    weight: dict[float, int] = {}
    for line in lines:
        weight[line["size"]] = weight.get(line["size"], 0) + len(line["text"])
    body = max(weight, key=lambda k: weight[k])
    heading_sizes = sorted({line["size"] for line in lines if line["size"] >= body * 1.15}, reverse=True)
    gaps = sorted(line["gap"] for line in lines if line["gap"] > 0)
    usual_gap = gaps[len(gaps) // 2] if gaps else 0.0

    out: list[str] = []
    paragraph: list[str] = []
    last_heading: tuple[int, int] | None = None  # (level, index in out) to join wrapped titles

    def flush() -> None:
        if paragraph:
            out.append(" ".join(paragraph))
            paragraph.clear()

    for line in lines:
        text = line["text"]
        level = None
        if line["size"] in heading_sizes:
            level = heading_sizes.index(line["size"]) + 1
        elif (
            line["bold"]
            and line["size"] >= body * 0.95
            and len(text) <= 90
            and not text.endswith((".", ":", ";"))
        ):
            level = len(heading_sizes) + 1
        elif (
            re.match(r"^\d+(?:\.\d+){0,3}\.?\s+[A-ZÀ-Ü][^.!?]{2,80}$", text) and line["gap"] > usual_gap * 1.3
        ):
            level = text.split()[0].rstrip(".").count(".") + len(heading_sizes) + 1
        if level is not None:
            flush()
            # a title wrapped on two lines: same level, right below the previous one
            if last_heading and last_heading == (level, len(out) - 1) and line["gap"] <= line["size"]:
                out[-1] += " " + text  # a title wrapped on two lines
            else:
                out.append("#" * min(level, 6) + " " + text)
                last_heading = (level, len(out) - 1)
            continue
        if line["gap"] > usual_gap * 1.5 or re.match(r"^([-•▪◦*]|\d+[.)])\s", text):
            flush()
        paragraph.append(text)
        last_heading = None
    flush()
    return "\n\n".join(out)
