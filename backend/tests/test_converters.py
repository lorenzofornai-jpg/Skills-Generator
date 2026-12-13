from pathlib import Path

from docx import Document
from pptx import Presentation

from skillsgen.ingestion.converters import to_markdown


def test_docx_keeps_headings_lists_and_tables(tmp_path: Path):
    doc = Document()
    doc.add_heading("Gestione dei reclami", level=0)
    doc.add_heading("1. Registrazione", level=1)
    doc.add_paragraph("Il Customer Service apre il caso entro 1 giorno.")
    doc.add_paragraph("Allegare le foto", style="List Bullet")
    table = doc.add_table(rows=2, cols=2)
    table.rows[0].cells[0].text, table.rows[0].cells[1].text = "Soglia", "Approvatore"
    table.rows[1].cells[0].text, table.rows[1].cells[1].text = "≤ 500 €", "Customer | Service"
    path = tmp_path / "sop.docx"
    doc.save(str(path))
    md = to_markdown(path)
    assert md.startswith("# Gestione dei reclami")
    assert "## 1. Registrazione" in md and "- Allegare le foto" in md
    assert "| Soglia | Approvatore |" in md and "| ≤ 500 € | Customer / Service |" in md


def test_pptx_one_section_per_slide(tmp_path: Path):
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[1])
    slide.shapes.title.text = "Approvazioni"
    slide.placeholders[1].text_frame.text = "Oltre 5.000 € decide il CFO"
    path = tmp_path / "deck.pptx"
    prs.save(str(path))
    md = to_markdown(path)
    assert "## Approvazioni" in md and "Oltre 5.000 € decide il CFO" in md
