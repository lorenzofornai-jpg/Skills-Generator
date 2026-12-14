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


def test_pdf_headings_from_font_size_and_paragraphs(tmp_path: Path):
    """A PDF printed from a web page has no numbered headings (seen with SOP-QUA-004 from an iPad)."""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    path = tmp_path / "sop.pdf"
    c = canvas.Canvas(str(path), pagesize=A4)
    y = 800
    for size, text in [
        (22, "Gestione dei reclami"),
        (12, "Codice documento SOP-QUA-004, revisione 2.0."),
        (16, "Registrazione"),
        (12, "Il Customer Service registra il reclamo"),
        (12, "entro un giorno lavorativo."),
        (16, "Risarcimenti"),
        (12, "Fino a cinquecento euro decide il Customer Service."),
    ]:
        c.setFont("Helvetica", size)
        y -= size + 10 if size > 12 else size + 2
        c.drawString(50, y, text)
    c.save()
    md = to_markdown(path)
    assert md.startswith("# Gestione dei reclami")
    assert "## Registrazione\n\nIl Customer Service registra il reclamo entro un giorno lavorativo." in md
    assert "## Risarcimenti" in md


def test_text_without_headings_is_content_not_front_matter(methodology):
    from skillsgen.ingestion import chunk_markdown

    plain = "\n".join(
        f"Riga {i}: il Customer Service registra il reclamo entro un giorno." for i in range(300)
    )
    chunks = chunk_markdown(plain, methodology)
    assert len(chunks) >= 3 and not any(c.skipped for c in chunks)
    assert all(len(c.text) <= int(methodology.ingestion["max_chunk_chars"]) for c in chunks)
