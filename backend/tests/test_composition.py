from uuid import uuid4

from skillsgen.changesets import (
    ExistingElement,
    ExistingSkill,
    OpType,
    build_changeset,
)
from skillsgen.domain.models import Risk, SkillType
from skillsgen.domain.schemas import ChunkExtraction, ExtractedElement
from skillsgen.extraction import GoldenExtractor, LLMExtractor, extract_document
from skillsgen.ingestion import chunk_markdown, identify_document
from skillsgen.skills import activity_similarity, compose_skills, mapping_meta_writer
from skillsgen.taxonomy import ExistingProcess, ExistingTaxonomy, propose_taxonomy
from tests.conftest import GOLDEN, SAMPLES


def _sup(methodology):
    text = (SAMPLES / "SOP-SUP-001_rev1.2.md").read_text()
    ident = identify_document(text, methodology)
    golden = GoldenExtractor(GOLDEN / "SOP-SUP-001_rev1.2.yaml")
    extracted = extract_document(ident, chunk_markdown(text, methodology), golden)
    return ident, compose_skills(ident, extracted, methodology, mapping_meta_writer(golden.metadata))


def test_activity_similarity_requires_same_verb():
    assert activity_similarity("Creare richiesta di acquisto", "Approvare richiesta di acquisto") == 0
    assert activity_similarity("Creare richiesta di acquisto", "Creare una richiesta di acquisto") >= 88
    assert activity_similarity("Registrare entrata merci", "Registrare entrata servizi") < 88


def test_composition_groups_by_activity_and_builds_composite(methodology):
    _, comp = _sup(methodology)
    titles = {s.title: s for s in comp.skills}
    assert set(titles) == {"Qualificare nuovo fornitore", "Supplier Onboarding and Qualification"}
    activity = titles["Qualificare nuovo fornitore"]
    assert activity.type is SkillType.PROCEDURAL
    assert [e.key for e in activity.elements if e.section.value == "procedure"][:2] == ["S1", "S2"]
    assert all(e.sources and e.sources[0].document_code == "SOP-SUP-001" for e in activity.elements)
    composite = comp.composite
    assert composite is not None and composite.invokes == [activity.ref]
    assert composite.trigger_description.startswith("Usa questa skill per una visione d'insieme")
    # process-level elements (scope, roles) live in the composite
    assert any(e.section.value == "glossary" for e in composite.elements)


def test_initial_changeset_creates_nodes_skills_elements(methodology):
    _, comp = _sup(methodology)
    comp, taxonomy = propose_taxonomy(comp, methodology)
    cs = build_changeset(comp, taxonomy, methodology)
    assert cs.count(OpType.CREATE_NODE) == 1  # the process; its activity skills hang from it directly
    assert cs.count(OpType.CREATE_SKILL) == 2
    assert cs.count(OpType.ADD_ELEMENT) == sum(len(s.elements) for s in comp.skills)
    rules = [o for o in cs.operations if o.op_type is OpType.ADD_ELEMENT and o.payload["kind"] == "threshold"]
    assert rules
    # thresholds are high risk only when the extraction is unsure; nodes for processes always are
    assert all((o.risk is Risk.HIGH) == (o.confidence < 0.75) for o in rules)
    new_skills = [o for o in cs.operations if o.op_type is OpType.CREATE_SKILL]
    assert all((o.risk is Risk.HIGH) == (o.rationale != "Nuova attività estratta") for o in new_skills)
    assert [o.risk for o in cs.operations if o.op_type is OpType.CREATE_NODE] == [Risk.HIGH]
    assert [o.seq for o in cs.operations] == list(range(1, len(cs.operations) + 1))


def test_changeset_enriches_existing_skill_instead_of_duplicating(methodology):
    _, comp = _sup(methodology)
    node_id, skill_id, el_id = uuid4(), uuid4(), uuid4()
    existing = ExistingSkill(
        id=skill_id,
        code="SK-0010",
        title="Qualificare nuovo fornitore",
        primary_node_id=node_id,
        elements=[
            ExistingElement(
                id=el_id,
                section="procedure",
                text="Compilare il modulo New Supplier Request in Coupa e inviarlo al Vendor Master team.",
            )
        ],
    )
    process = ExistingProcess(id=uuid4(), code="P-01", name=comp.process_title)
    comp, taxonomy = propose_taxonomy(comp, methodology, ExistingTaxonomy(processes=[process]))
    cs = build_changeset(comp, taxonomy, methodology, existing_skills=[existing])
    assert cs.count(OpType.CREATE_NODE) == 0  # the process exists already
    assert cs.count(OpType.CREATE_SKILL) == 1  # only the new composite
    source_updates = [o for o in cs.operations if o.op_type is OpType.UPDATE_ELEMENT_SOURCE]
    assert [o.target_id for o in source_updates] == [el_id]
    added = [o for o in cs.operations if o.op_type is OpType.ADD_ELEMENT and o.payload.get("skill_id")]
    assert added and all(o.payload["skill_id"] == str(skill_id) for o in added)
    activity_ref = next(s.ref for s in comp.skills if s.title == "Qualificare nuovo fornitore")
    assert cs.existing_refs[activity_ref] == skill_id


class RecordingLLM:
    def __init__(self) -> None:
        self.prompts: list[str] = []

    def structured(self, prompt, schema, **kw):
        self.prompts.append(prompt)
        return ChunkExtraction(
            elements=[
                ExtractedElement(
                    section="procedure", kind="step", text="Fare X", activity=f"Fare X {len(self.prompts)}"
                )
            ]
        )


def test_llm_extractor_fills_prompt_and_propagates_activities(methodology):
    text = (SAMPLES / "SOP-SUP-001_rev1.2.md").read_text()
    ident = identify_document(text, methodology)
    llm = RecordingLLM()
    extract_document(ident, chunk_markdown(text, methodology), LLMExtractor(llm, methodology))
    assert len(llm.prompts) == 10  # operational chunks only
    first, second = llm.prompts[0], llm.prompts[1]
    assert "SOP-SUP-001" in first and "§2.1" in first and "{{" not in first
    assert "(nessuna)" in first
    assert "Fare X 1" in second  # activities found so far are fed to later chunks


def test_scope_only_activity_is_folded_into_process_skill(methodology):
    """A general section (scope, definitions) labelled with a catch-all activity must not become a skill
    without a procedure: its elements go to the composite."""
    from skillsgen.ingestion import Chunk

    text = "# KYC-001 Customer Due Diligence\n\n## 2 Scope\n\nScope.\n\n## 3 Identify\n\nSteps.\n"
    ident = identify_document(text, methodology)
    chunks = [c for c in chunk_markdown(text, methodology) if not c.skipped]

    def el(section: str, kind: str, activity: str, text: str) -> ExtractedElement:
        return ExtractedElement(section=section, kind=kind, activity=activity, text=text)

    general, specific = "Eseguire adeguata verifica", "Identificare il cliente"
    by_chunk = {
        chunks[0].locator: [
            el("scope", "item", general, "Si applica alle persone fisiche."),
            el("rules", "rule", general, "È titolare effettivo chi possiede almeno il 25%."),
        ],
        chunks[-1].locator: [el("procedure", "step", specific, "Raccogliere un documento d'identità.")],
    }

    class Fake:
        def extract(self, chunk: Chunk, ctx: object) -> ChunkExtraction:
            return ChunkExtraction(elements=by_chunk.get(chunk.locator, []))

    comp = compose_skills(ident, extract_document(ident, chunks, Fake()), methodology)
    assert [s.title for s in comp.skills if s.type is not SkillType.COMPOSITE] == [specific]
    composite = comp.composite
    assert composite is not None
    assert {e.section.value for e in composite.elements} >= {"scope", "rules", "procedure"}


def test_composites_never_match_by_content_and_activities_never_join_a_composite(methodology):
    """The steps of a composite are all "Eseguire la skill «…»": another process's composite looks alike
    but must not be enriched (it happened with P2P and the complaints process)."""
    _, comp = _sup(methodology)
    composite = comp.composite
    other = ExistingSkill(
        id=uuid4(),
        code="SK-0020",
        title="Rispondere e chiudere il reclamo cliente",
        primary_node_id=uuid4(),
        type=SkillType.COMPOSITE,
        elements=[
            ExistingElement(id=uuid4(), section=e.section.value, text=e.text) for e in composite.elements
        ],
    )
    comp, taxonomy = propose_taxonomy(comp, methodology)
    cs = build_changeset(comp, taxonomy, methodology, existing_skills=[other])
    assert cs.count(OpType.CREATE_SKILL) == 2 and not cs.existing_refs


def test_best_practice_checks(methodology):
    from skillsgen.domain.models import Section
    from skillsgen.skills.lint import best_practice_issues

    good = best_practice_issues(
        title="Registrare il reclamo",
        name="registrare-il-reclamo",
        description="Guida la registrazione di un reclamo in Salesforce. Da usare quando arriva un reclamo.",
        trigger_tests=["a", "b", "c"],
        elements=[(Section.PROCEDURE, "Aprire il caso entro 1 giorno lavorativo")],
        methodology=methodology,
    )
    assert good == []
    bad = best_practice_issues(
        title="Claude helper",
        name="claude-helper",
        description="Usa questa skill per i reclami.",
        trigger_tests=["a"],
        elements=[
            (Section.RULES, "Obiettivo 2027: rispondere al 95% dei reclami"),
            (Section.SUPERSEDED, "Non più valida: soglia del 2024"),
        ],
        methodology=methodology,
    )
    text = " | ".join(bad)
    assert "riservate: claude" in text and "terza persona" in text and "quando usare" in text
    assert "meno di 3 frasi" in text and "1 elementi con date" in text  # the superseded one is not counted


def test_default_description_is_third_person_with_what_and_when(methodology):
    from skillsgen.skills.composer import PROCESS_ACTIVITY, default_meta_for

    meta = default_meta_for(methodology)("Registrare il reclamo", "Gestione reclami", [])
    assert meta.trigger_description.startswith("Guida l'attività «Registrare il reclamo»")
    assert "Da usare quando si deve registrare il reclamo" in meta.trigger_description
    process = default_meta_for(methodology)(PROCESS_ACTIVITY, "Gestione reclami", [])
    assert process.trigger_description.startswith("Dà la visione d'insieme del processo Gestione reclami")
