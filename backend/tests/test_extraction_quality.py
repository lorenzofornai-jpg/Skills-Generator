"""Safeguards against weak extractions (any model): header skipped, ungrounded elements dropped, values not
extracted reported, fragmented activities consolidated. Built on the shapes a small local model produced on
the sample SOP-HR-002."""

from pathlib import Path

from skillsgen.domain.schemas import ChunkExtraction, ExtractedElement
from skillsgen.extraction import extract_document
from skillsgen.extraction.quality import check_extraction, coverage_values
from skillsgen.ingestion import Chunk, chunk_markdown, identify_document
from skillsgen.skills.composer import compose_skills

SOP = Path(__file__).parents[2] / "samples" / "documents" / "SOP-HR-002_rev1.0.md"
PDF_HEADER = (
    "## NEXORA MANUFACTURING S.p.A. | SOP-HR-002 | Rimborso spese di trasferta Rev. 1.0\n\n"
    "| Campo | Dettaglio |\n| --- | --- |\n| Codice documento | SOP-HR-002 |\n| Versione | 1.0 |\n"
    "| Data di emissione | 1 dicembre 2026 |\n| Owner | Direttore Amministrazione e Finanza |\n"
    "| Classificazione | Uso interno |\n\n"
)


def el(section: str, kind: str, activity: str, text: str, **kw) -> ExtractedElement:
    return ExtractedElement(section=section, kind=kind, activity=activity, text=text, **kw)


# What qwen2.5:7b returned, simplified: examples copied from the prompt, every step its own activity,
# the limits of §3 summarised without values.
SMALL_MODEL = {
    "§1": [
        el("scope", "item", "Rimborsare spese", "Nessun ordine nessun pagamento", scope="process"),
        el(
            "scope",
            "item",
            "Rimborsare spese",
            "Si applica a tutti i dipendenti di Nexora Manufacturing S.p.A.",
            scope="process",
        ),
    ],
    "§2": [
        el(
            "procedure",
            "step",
            "Compilare nota spese",
            "Compilare la nota spese nel sistema Concur entro 15 giorni dal rientro, una voce per ogni spesa.",
        ),
        el(
            "procedure",
            "step",
            "Allegare ricevuta o fattura",
            "Allegare la fotografia leggibile della ricevuta.",
        ),
        el(
            "procedure",
            "step",
            "Indicare codice commessa",
            "Indicare il codice della commessa o del centro di costo.",
        ),
        el(
            "procedure",
            "step",
            "Inviare nota spese in approvazione",
            "Inviare la nota spese in approvazione.",
        ),
    ],
    "§3": [
        el(
            "rules",
            "rule",
            "Controllare ricevute e limiti di spesa",
            "Controllare ricevute e limiti di spesa",
        )
    ],
    "§4": [el("procedure", "step", "Approvare nota spese", "Il responsabile diretto approva la nota spese.")],
}


class Replay:
    def extract(self, chunk: Chunk, ctx: object) -> ChunkExtraction:
        return ChunkExtraction(elements=SMALL_MODEL.get(chunk.locator, []))


def test_document_header_is_not_extracted(methodology):
    chunks = chunk_markdown(PDF_HEADER + SOP.read_text(encoding="utf-8"), methodology)
    header = next(c for c in chunks if "Codice documento" in c.text)
    assert header.skipped
    assert not next(c for c in chunks if c.locator == "§3").skipped


def test_weak_extraction_is_cleaned_and_reported(methodology):
    text = SOP.read_text(encoding="utf-8")
    identity = identify_document(text, methodology)
    extracted, report = check_extraction(
        extract_document(identity, chunk_markdown(text, methodology), Replay()), methodology
    )
    kept = [e.text for ec in extracted for e in ec.extraction.elements]
    assert "Nessun ordine nessun pagamento" not in kept  # copied from the prompt, not in the text
    assert any("Si applica a tutti i dipendenti" in t for t in kept)
    assert any("Nessun ordine" in n for n in report.notes())

    missing = report.missing_values["§3"]
    for value in ("25 €", "40 €", "150 €", "200 €", "0,35 €", "60 giorni"):
        assert value in missing
    assert "§2" not in report.missing_values  # "15 giorni" was extracted

    skills = compose_skills(identity, extracted, methodology)
    titles = [s.title for s in skills.skills]
    assert "Compilare nota spese" in titles
    assert not {"Allegare ricevuta o fattura", "Indicare codice commessa"} & set(titles)  # merged into §2's
    compile_skill = next(s for s in skills.skills if s.title == "Compilare nota spese")
    assert len([e for e in compile_skill.elements if e.section.value == "procedure"]) == 4


def test_numbers_match_across_formats_and_codes_are_ignored(methodology):
    assert [
        n for _, n in coverage_values("Oltre € 100k e fino a EUR 1.000,50; 3 ore", ["€", "eur", "ore"])
    ] == [
        "100000",
        "1000.5",
        "3",
    ]
    chunk = Chunk("§1", "Regole", ["Regole"], "Per due mesi; transazione ME54N; fornitori oltre € 50M.", 0)
    extraction = ChunkExtraction(
        elements=[
            el("rules", "rule", "Monitorare KPI", "Per 2 mesi consecutivi serve un piano correttivo."),
            el("procedure", "step", "Rilasciare richiesta", "Rilasciare la richiesta in SAP (ME54N)."),
            el("rules", "rule", "Pagare fornitori", "Termine 60 giorni solo oltre € 50 milioni."),
        ]
    )
    from skillsgen.extraction.extractor import ExtractedChunk

    _, report = check_extraction([ExtractedChunk(chunk, extraction)], methodology)
    flagged = [text for _, text, _ in report.flagged]
    assert flagged == ["Termine 60 giorni solo oltre € 50 milioni."]  # 60 is not in the chunk


def test_fragments_of_another_role_are_not_merged(methodology):
    """Claude, told to split on hand-offs, gives one-step activities with different actors: they stay apart."""
    text = SOP.read_text(encoding="utf-8")
    identity = identify_document(text, methodology)
    step = "procedure"
    by_chunk = {
        "§4": [
            el(
                step,
                "step",
                "Approvare nota spese",
                "Il responsabile diretto verifica la coerenza delle spese e approva.",
                actors=["Responsabile diretto"],
            ),
            el(
                step,
                "step",
                "Approvare nota spese oltre soglia",
                "Se il totale supera 1.000 € approva anche il Direttore.",
                actors=["Direttore Amministrazione e Finanza"],
            ),
            el(
                step,
                "step",
                "Rimborsare nota spese",
                "La Contabilità controlla le ricevute e i limiti di spesa.",
                actors=["Ufficio Contabilità"],
            ),
            el(
                step,
                "step",
                "Rimborsare nota spese",
                "La Contabilità registra e paga il rimborso in SAP S/4HANA.",
                actors=["Ufficio Contabilità"],
            ),
        ]
    }

    class ByActor:
        def extract(self, chunk: Chunk, ctx: object) -> ChunkExtraction:
            return ChunkExtraction(elements=by_chunk.get(chunk.locator, []))

    extracted = extract_document(identity, chunk_markdown(text, methodology), ByActor())
    titles = {s.title for s in compose_skills(identity, extracted, methodology).skills}
    assert {"Approvare nota spese", "Approvare nota spese oltre soglia", "Rimborsare nota spese"} <= titles


def test_english_raci_table_is_not_taken_for_italian():
    """Single letters (A = Accountable, I = Informed) are not Italian articles: translated elements of an
    English table must not be dropped as ungrounded."""
    from skillsgen.extraction.quality import chunk_language

    raci = (
        "| Activity | Requester | Buyer | Plant Manager | AP Clerk | CFO |\n| --- | --- | --- | --- | --- | --- |\n"
        "| Create PR | R | I | A | - | - |\n| Approve PR | I | I | R/A | - | C |\n"
        "| Supplier selection / RFQ | C | R/A | I | - | C |\n| Issue PO | I | R | A | - | A |\n"
        "Legend: R = Responsible, A = Accountable, C = Consulted, I = Informed. "
        "The CFO is involved only for transactions above the thresholds in Section 5.2."
    )
    assert chunk_language(raci) in ("en", "")
    chunk = Chunk("§3.1", "RACI", ["RACI"], raci, 0)
    extraction = ChunkExtraction(
        elements=[
            el(
                "rules",
                "role",
                "Approvare richiesta di acquisto",
                "Il CFO è consultato sull'approvazione della richiesta solo sopra le soglie della Sezione 5.2.",
            )
        ]
    )
    from skillsgen.extraction.extractor import ExtractedChunk

    kept, report = check_extraction([ExtractedChunk(chunk, extraction)], _methodology())
    assert kept[0].extraction.elements and not report.dropped


def _methodology():
    from skillsgen.methodology import load_methodology

    return load_methodology(Path(__file__).parents[2] / "methodology")


def test_numbers_written_in_words_are_recognized():
    from skillsgen.extraction.quality import _source_numbers, italian_number

    words = "cinquecento ventiquattro venticinquemila cinquemila quindici trenta mille novantacinque ventuno"
    assert [italian_number(w) for w in words.split()] == [500, 24, 25000, 5000, 15, 30, 1000, 95, 21]
    assert [italian_number(w) for w in ("milano", "centro", "settembre", "mila")] == [None] * 4
    assert {"24", "500", "3000"} <= _source_numbers(
        "twenty-four hours, five hundred euros, three thousand units"
    )


def test_closing_handoff_joins_the_activity_of_the_same_role(methodology):
    """'Avvisare il Quality Engineer' sent by the Customer Service closes its registration; a notice sent by a
    different role, and a hand-off with no predecessor, stay as they are."""
    text = SOP.read_text(encoding="utf-8")
    identity = identify_document(text, methodology)
    cs, qe = ["Customer Service"], ["Quality Engineer"]
    by_chunk = {
        "§2": [
            el(
                "procedure",
                "step",
                "Inoltrare la segnalazione",
                "Chi riceve il reclamo lo inoltra.",
                actors=["Chiunque"],
            ),
            el("procedure", "step", "Registrare il reclamo", "Il CS apre il caso in Salesforce.", actors=cs),
            el("procedure", "step", "Registrare il reclamo", "Il CS attribuisce la classe.", actors=cs),
            el(
                "procedure",
                "step",
                "Avvisare il Quality Engineer",
                "Il CS avvisa il QE per telefono.",
                actors=cs,
            ),
            el("procedure", "step", "Avviare il contenimento", "Il QE blocca il lotto.", actors=qe),
            el("procedure", "step", "Informare l'AD", "Il RQG informa l'AD entro 4 ore.", actors=["RQG"]),
        ]
    }

    class Fixed:
        def extract(self, chunk: Chunk, ctx: object) -> ChunkExtraction:
            return ChunkExtraction(elements=by_chunk.get(chunk.locator, []))

    extracted = extract_document(identity, chunk_markdown(text, methodology), Fixed())
    skills = {s.title: s for s in compose_skills(identity, extracted, methodology).skills}
    assert "Avvisare il Quality Engineer" not in skills
    assert len(skills["Registrare il reclamo"].elements) == 3
    assert {"Inoltrare la segnalazione", "Avviare il contenimento", "Informare l'AD"} <= set(skills)


def test_document_codes_are_not_numbers_and_italian_revisions_are_versions(methodology):
    from skillsgen.extraction.quality import _numbers

    assert _numbers("vedi SOP-QUA-004 e IO-QUA-011 nei 3 stabilimenti") == {"3"}
    text = (SOP.parent / "SOP-QUA-004_rev2.0.md").read_text(encoding="utf-8")
    assert identify_document(text, methodology).version == "2.0"  # "revisione 2.0", not the replaced 1.3
