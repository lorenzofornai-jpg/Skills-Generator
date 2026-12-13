"""Taxonomy proposal: domain placement, sub-process grouping, validation of the model's answer."""

from uuid import uuid4

from skillsgen.domain.models import SkillType
from skillsgen.extraction import GoldenExtractor, extract_document
from skillsgen.ingestion import chunk_markdown, identify_document
from skillsgen.skills import compose_skills, mapping_meta_writer
from skillsgen.taxonomy import (
    Domain,
    DomainChoice,
    ExistingTaxonomy,
    LLMPlanner,
    SubprocessPlan,
    propose_taxonomy,
)
from skillsgen.taxonomy.planner import PlannedGroup
from tests.conftest import GOLDEN, SAMPLES

DOMAINS = [
    Domain(id=uuid4(), code="C", name="Processi core", description="Il cliente finale è il mercato"),
    Domain(id=uuid4(), code="S", name="Processi di supporto", description="Funzioni interne, acquisti"),
    Domain(id=uuid4(), code="G", name="Processi di governo", description="Stakeholder, audit"),
]


def _policy(methodology):
    text = (SAMPLES / "POL-PROC-001_rev2.0.md").read_text()
    ident = identify_document(text, methodology)
    golden = GoldenExtractor(GOLDEN / "POL-PROC-001_rev2.0.yaml")
    extracted = extract_document(ident, chunk_markdown(text, methodology), golden)
    return compose_skills(ident, extracted, methodology, mapping_meta_writer(golden.metadata))


class FakeLLM:
    def __init__(self, answers):
        self.answers = answers
        self.prompts: list[str] = []

    def structured(self, prompt, schema, **kw):
        self.prompts.append(prompt)
        return self.answers[schema.__name__]


def _with_min(methodology, n):
    return methodology.model_copy(update={"taxonomy": {**methodology.taxonomy, "subprocess_min_skills": n}})


def test_without_domains_the_process_is_a_root_and_a_note_says_why(methodology):
    _, tax = propose_taxonomy(_policy(methodology), methodology)
    assert [(n.kind, n.parent_id) for n in tax.nodes] == [("process", None)]
    assert "Definisci i domini" in tax.notes[0]
    assert set(tax.skill_node.values()) == {"node:0"}  # 3 activities < 7: flat


def test_llm_planner_places_and_groups(methodology):
    m = _with_min(methodology, 2)
    llm = FakeLLM(
        {
            "DomainChoice": DomainChoice(domain_code="S", confidence=0.8, rationale="acquisti indiretti"),
            "SubprocessPlan": SubprocessPlan(
                groups=[
                    PlannedGroup(name="Gestire i fornitori", skills=[2, 3, 3, 99]),  # repeated and unknown
                    PlannedGroup(name="Gruppo di uno", skills=[1]),  # dropped: a group needs 2 skills
                ]
            ),
        }
    )
    comp, tax = propose_taxonomy(_policy(m), m, ExistingTaxonomy(domains=DOMAINS), LLMPlanner(llm, m))
    process, sub = tax.nodes
    assert process.parent_id == DOMAINS[1].id and "acquisti indiretti" in process.rationale
    assert sub.kind == "subprocess" and sub.parent_ref == "node:0"
    assert "Il cliente finale è il mercato" in llm.prompts[0]  # domains with their final customer
    assert "1. Selezionare fornitore" in llm.prompts[1]

    titles = {s.ref: s.title for s in comp.skills}
    grouped = sorted(titles[r] for r, n in tax.skill_node.items() if n == sub.ref)
    assert grouped == [
        "Gestione fornitori" if False else "Gestire Approved Vendor List",
        "Gestire i fornitori",
        "Qualificare nuovo fornitore",
    ]
    composites = [s for s in comp.skills if s.type is SkillType.COMPOSITE]
    assert [c.title for c in composites] == ["Gestire i fornitori", "Procurement Policy"]  # sub-process first
    process_invokes = composites[1].invokes
    assert "skill:sp:1" in process_invokes and len(process_invokes) == 2  # 1 activity + the sub-process


def test_answer_outside_the_domain_list_falls_back(methodology):
    llm = FakeLLM({"DomainChoice": DomainChoice(domain_code="X", confidence=0.9, rationale="?")})
    _, tax = propose_taxonomy(
        _policy(methodology), methodology, ExistingTaxonomy(domains=DOMAINS), LLMPlanner(llm, methodology)
    )
    assert tax.nodes[0].parent_id in {d.id for d in DOMAINS} and tax.nodes[0].confidence == 0.3


def test_process_gets_a_business_name_and_groups_list_their_activities(methodology):
    m = _with_min(methodology, 2)
    llm = FakeLLM(
        {
            "DomainChoice": DomainChoice(
                domain_code="S", confidence=0.8, rationale="interni", process_name="Gestione acquisti"
            ),
            "SubprocessPlan": SubprocessPlan(
                groups=[PlannedGroup(name="Gestire i fornitori", description="Albo fornitori", skills=[2, 3])]
            ),
        }
    )
    comp, tax = propose_taxonomy(_policy(m), m, ExistingTaxonomy(domains=DOMAINS), LLMPlanner(llm, m))
    process, sub = tax.nodes
    assert process.name == "Gestione acquisti"
    assert comp.skills[-1].type is SkillType.COMPOSITE and comp.skills[-1].title == "Gestione acquisti"
    assert (
        sub.rationale.startswith("Albo fornitori. Attività: ")
        and "Qualificare nuovo fornitore" in sub.rationale
    )


def test_clean_process_name_drops_code_version_and_underscores():
    from skillsgen.taxonomy.proposal import clean_process_name

    assert clean_process_name("Nexora_SOP-FIN-001_Procure-to-Pay", "SOP-FIN-001") == "Nexora Procure-to-Pay"
    assert clean_process_name("SOP-HR-002 rev1.0 Rimborso spese", "SOP-HR-002") == "Rimborso spese"
