"""Convert source files to markdown before chunking.

Markdown and text pass through. PDF, DOCX and PPTX use Docling (optional extra `parsing`).
BPMN, XPDL and ARIS AML get dedicated parsers in a later milestone.
"""

from pathlib import Path

TEXT_SUFFIXES = {".md", ".markdown", ".txt"}
DOCLING_SUFFIXES = {".pdf", ".docx", ".pptx", ".html"}


class UnsupportedFormatError(ValueError):
    pass


def to_markdown(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in TEXT_SUFFIXES:
        return path.read_text(encoding="utf-8")
    if suffix in DOCLING_SUFFIXES:
        try:
            from docling.document_converter import DocumentConverter
        except ImportError as exc:
            raise UnsupportedFormatError(
                f"{suffix} needs the optional dependency: pip install 'skillsgen[parsing]'"
            ) from exc
        result = DocumentConverter().convert(str(path))
        return str(result.document.export_to_markdown())
    raise UnsupportedFormatError(f"Unsupported format: {suffix}")
