"""End-to-end on Postgres: ingest → changeset → apply → store/MCP → re-ingest → enrich.

Runs only when SKILLSGEN_TEST_DATABASE_URL points to a migrated database and a NON-superuser role
(Row Level Security does not apply to superusers). Each test uses a fresh tenant, so no cleanup is needed.
"""

import json
import os
import uuid
from collections.abc import Iterator
from contextlib import contextmanager

import pytest
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.orm import Session, sessionmaker

from skillsgen.changesets import apply_changeset
from skillsgen.domain.models import (
    Changeset,
    ChangesetStatus,
    ElementSource,
    Section,
    Skill,
    SkillElement,
    SkillType,
    SkillVersion,
)
from skillsgen.extraction import GoldenExtractor
from skillsgen.mcp.server import build_server
from skillsgen.search import PostgresSkillStore
from skillsgen.skills import mapping_meta_writer
from skillsgen.workers.pipeline import ingest
from tests.conftest import GOLDEN, SAMPLES

DB_URL = os.environ.get("SKILLSGEN_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="SKILLSGEN_TEST_DATABASE_URL not set")


@pytest.fixture
def tenant_session():
    engine = create_engine(DB_URL)  # type: ignore[arg-type]
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    tenant = uuid.uuid4()

    @contextmanager
    def open_session() -> Iterator[Session]:
        with factory() as s, s.begin():
            s.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(tenant)})
            yield s

    yield tenant, open_session
    engine.dispose()


def _ingest_sup(session, tenant, methodology):
    golden = GoldenExtractor(GOLDEN / "SOP-SUP-001_rev1.2.yaml")
    text_ = (SAMPLES / "SOP-SUP-001_rev1.2.md").read_text()
    return ingest(
        session,
        tenant,
        text_,
        "SOP-SUP-001_rev1.2.md",
        golden,
        methodology,
        mapping_meta_writer(golden.metadata),
    )


def test_ingest_apply_and_query(tenant_session, methodology):
    tenant, open_session = tenant_session
    with open_session() as s:
        result = _ingest_sup(s, tenant, methodology)
        assert result.changeset is not None
        assert result.changeset.status is ChangesetStatus.IN_REVIEW
        assert s.scalar(select(func.count()).select_from(Skill)) == 0  # nothing published before approval
        changeset_id = result.changeset.id

    with open_session() as s:
        cs = s.get(Changeset, changeset_id)
        applied = apply_changeset(s, cs, methodology, approve_all=True)
        assert applied.pending == 0 and applied.created_skills == ["SK-0001", "SK-0002"]
        assert cs.status is ChangesetStatus.APPLIED
        assert s.scalar(select(func.count()).select_from(SkillVersion)) == 2
        assert s.scalar(select(func.count()).select_from(ElementSource)) > 0
        again = apply_changeset(s, cs, methodology, approve_all=True)
        assert again.applied == 0  # idempotent

    store = PostgresSkillStore(open_session, methodology=methodology)
    doc = store.get("SK-0001")
    assert doc is not None and doc.title == "Qualificare nuovo fornitore"
    assert doc.primary_node.code == "P-01"  # one activity: it hangs from the process (no sub-processes)
    assert doc.elements[0].sources[0].document_code == "SOP-SUP-001"
    hits = store.search("controllo world-check del nuovo fornitore", top_k=3)
    assert hits[0].code == "SK-0001"
    assert [n.code for n in store.children(None)] == ["P-01"]

    composite = store.get("SK-0002")
    assert composite is not None
    invoke = next(e for e in composite.elements if e.structured and "invoke_skill" in e.structured)
    assert invoke.structured == {"invoke_skill": "SK-0001"}


async def test_mcp_rules_on_db(tenant_session, methodology):
    tenant, open_session = tenant_session
    with open_session() as s:
        res = _ingest_sup(s, tenant, methodology)
        apply_changeset(s, res.changeset, methodology, approve_all=True)
    server = build_server(PostgresSkillStore(open_session, methodology=methodology), methodology)
    out = await server.call_tool(
        "get_applicable_rules", {"skill_code": "SK-0001", "facts": {"esg_score": 45, "screening_hit": False}}
    )
    rules = json.loads(out.content[0].text)["rules"]

    def status(prefix: str) -> str:
        return next(r["status"] for r in rules if r["text"].startswith(prefix))

    assert status("Punteggio ESG tra 40") == "applies"
    assert status("Punteggio ESG sotto 40") == "not_applicable"
    assert status("Ogni potenziale esito positivo") == "not_applicable"


def test_reingest_same_version_is_noop_and_tenants_are_isolated(tenant_session, methodology):
    tenant, open_session = tenant_session
    with open_session() as s:
        first = _ingest_sup(s, tenant, methodology)
        apply_changeset(s, first.changeset, methodology, approve_all=True)
    with open_session() as s:
        second = _ingest_sup(s, tenant, methodology)
        assert second.changeset is None and second.registered.already_ingested

    other_engine = create_engine(DB_URL)  # type: ignore[arg-type]
    with Session(other_engine) as s, s.begin():
        s.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(uuid.uuid4())})
        assert s.scalar(select(func.count()).select_from(Skill)) == 0
    other_engine.dispose()


class GroupingPlanner:
    """Places the process under domain S and groups its first two activities into a sub-process."""

    def __init__(self) -> None:
        self.domains_seen: list[str] = []

    def classify(self, process, document_code, activities, domains):
        from skillsgen.taxonomy import DomainChoice

        self.domains_seen = [d.code for d in domains]
        return DomainChoice(domain_code="S", confidence=0.9, rationale="acquisti indiretti")

    def group(self, process, skills, existing):
        from skillsgen.taxonomy import SubprocessPlan
        from skillsgen.taxonomy.planner import PlannedGroup

        return SubprocessPlan(
            groups=[PlannedGroup(name="Gestire i fornitori", description="Selezione e albo", skills=[1, 2])]
        )


def test_domains_processes_and_subprocesses(tenant_session, methodology):
    from skillsgen.changesets import create_domain
    from skillsgen.domain.models import TaxonomyNode

    tenant, open_session = tenant_session
    m = methodology.model_copy(update={"taxonomy": {**methodology.taxonomy, "subprocess_min_skills": 2}})
    with open_session() as s:
        for d in m.taxonomy["default_domains"]:
            create_domain(s, tenant, d["code"], d["name"], d["description"], m, "admin")
        planner = GroupingPlanner()
        golden = GoldenExtractor(GOLDEN / "POL-PROC-001_rev2.0.yaml")
        result = ingest(
            s,
            tenant,
            (SAMPLES / "POL-PROC-001_rev2.0.md").read_text(),
            "POL-PROC-001_rev2.0.md",
            golden,
            m,
            mapping_meta_writer(golden.metadata),
            planner=planner,
        )
        assert planner.domains_seen == ["C", "S", "G"]
        applied = apply_changeset(s, result.changeset, m, approve_all=True)
        assert applied.pending == 0

    with open_session() as s:
        nodes = {n.code: n for n in s.scalars(select(TaxonomyNode))}
        assert nodes["S"].kind == "domain" and nodes["S"].locked
        assert nodes["S.01"].kind == "process" and nodes["S.01"].name == "Procurement Policy"
        assert nodes["S.01.01"].kind == "subprocess" and nodes["S.01.01"].name == "Gestire i fornitori"

    store = PostgresSkillStore(open_session, methodology=m)
    by_title = {d.title: d for d in (store.get(f"SK-{i:04d}") for i in range(1, 6)) if d}
    assert by_title["Selezionare fornitore"].primary_node.code == "S.01.01"
    assert by_title["Qualificare nuovo fornitore"].primary_node.code == "S.01"  # fits no group
    sub = by_title["Gestire i fornitori"]
    assert sub.type.value == "composite" and sub.primary_node.code == "S.01.01"
    process = by_title["Procurement Policy"]
    invoked = [
        e.structured["invoke_skill"]
        for e in process.elements
        if e.structured and "invoke_skill" in e.structured
    ]
    assert sub.code in invoked and by_title["Selezionare fornitore"].code not in invoked

    ctx = store.process_context(by_title["Selezionare fornitore"].code)
    assert ctx["process"]["code"] == "S.01" and ctx["subprocess"]["code"] == "S.01.01"
    assert ctx["next_phase"] == by_title["Gestire Approved Vendor List"].code


def test_move_process_with_its_branch_under_a_domain(tenant_session, methodology):
    from skillsgen.changesets import create_domain, move_node
    from skillsgen.domain.models import NodeAlias, TaxonomyNode

    tenant, open_session = tenant_session
    m = methodology.model_copy(update={"taxonomy": {**methodology.taxonomy, "subprocess_min_skills": 2}})
    golden = GoldenExtractor(GOLDEN / "POL-PROC-001_rev2.0.yaml")
    with open_session() as s:  # loaded before the domains exist: a root process P-01 with P-01.01
        result = ingest(
            s,
            tenant,
            (SAMPLES / "POL-PROC-001_rev2.0.md").read_text(),
            "POL-PROC-001_rev2.0.md",
            golden,
            m,
            mapping_meta_writer(golden.metadata),
            planner=GroupingPlanner(),
        )
        apply_changeset(s, result.changeset, m, approve_all=True)
        for d in m.taxonomy["default_domains"]:
            create_domain(s, tenant, d["code"], d["name"], d["description"], m, "admin")
        ids = {n.code: n.id for n in s.scalars(select(TaxonomyNode))}
        assert {"P-01", "P-01.01"} <= set(ids)

    with open_session() as s:
        with pytest.raises(ValueError, match="dominio"):
            move_node(s, tenant, "C", "S", m, "admin")
        with pytest.raises(ValueError, match="discendente"):
            move_node(s, tenant, "P-01", "P-01.01", m, "admin")
        _, new_code = move_node(s, tenant, "P-01", "C", m, "admin")
        assert new_code == "C.01"

    with open_session() as s:
        nodes = {n.code: n for n in s.scalars(select(TaxonomyNode))}
        process, sub = nodes["C.01"], nodes["C.01.01"]
        assert (process.id, sub.id) == (ids["P-01"], ids["P-01.01"])  # stable IDs
        assert (
            process.parent_id == nodes["C"].id
            and process.kind == "process"
            and "parent" in process.locked_fields
        )
        assert sub.path == "C.01.01" and sub.depth == 3 and sub.kind == "subprocess"
        former = set(s.scalars(select(NodeAlias.alias).where(NodeAlias.reason == "former_code")))
        assert former == {"P-01", "P-01.01"}

    store = PostgresSkillStore(open_session, methodology=m)
    assert [n.code for n in store.children("P-01")] == ["C.01.01"]  # old codes still resolve
    sk = next(
        d for d in (store.get(f"SK-{i:04d}") for i in range(1, 6)) if d and d.title == "Selezionare fornitore"
    )
    assert sk.primary_node.code == "C.01.01"
    ctx = store.process_context(sk.code)
    assert ctx["process"]["code"] == "C.01" and ctx["subprocess"]["code"] == "C.01.01"


def test_best_practice_check_only_when_asked_and_remembers_the_guide(tenant_session, methodology):
    from skillsgen.improvement import check_best_practices
    from skillsgen.improvement.service import BestPracticeReport, latest_review

    class OneAnswer:
        def __init__(self):
            self.prompts: list[str] = []

        def structured(self, prompt, schema, **kw):
            self.prompts.append(prompt)
            return BestPracticeReport(
                summary="Quasi allineata.",
                proposals=[
                    {
                        "topic": "Descrizione",
                        "guide_says": "terza persona",
                        "app_does": "seconda",
                        "change": "riscrivere",
                        "where": "write_trigger",
                    }
                ],
            )

    tenant, open_session = tenant_session
    guide = {"text": "# Skill authoring best practices\nKeep SKILL.md under 500 lines."}
    llm = OneAnswer()
    with open_session() as s:
        first = check_best_practices(s, tenant, methodology, llm, "admin", fetch=lambda url: guide["text"])
        assert (
            first.first_check
            and first.changed
            and first.analysed
            and first.proposals[0].where == "write_trigger"
        )
        assert "Keep SKILL.md under 500 lines." in llm.prompts[0] and methodology.version in llm.prompts[0]
    with open_session() as s:  # same guide: not changed; without a model only the change is reported
        again = check_best_practices(s, tenant, methodology, None, "admin", fetch=lambda url: guide["text"])
        assert not again.changed and not again.analysed and not again.first_check
    guide["text"] += "\nNew: test with every model."
    with open_session() as s:
        changed = check_best_practices(s, tenant, methodology, None, "admin", fetch=lambda url: guide["text"])
        assert changed.changed
        assert latest_review(s) == changed


def test_delete_skill_and_node_keep_history(tenant_session, methodology):
    from skillsgen.changesets import create_domain, delete_node, delete_skill
    from skillsgen.domain.models import ElementStatus, Skill, SkillElement, SkillStatus, TaxonomyNode
    from skillsgen.workers.pipeline import load_existing

    tenant, open_session = tenant_session
    m = methodology.model_copy(update={"taxonomy": {**methodology.taxonomy, "subprocess_min_skills": 2}})
    golden = GoldenExtractor(GOLDEN / "POL-PROC-001_rev2.0.yaml")
    with open_session() as s:
        for d in m.taxonomy["default_domains"]:
            create_domain(s, tenant, d["code"], d["name"], d["description"], m, "admin")
        result = ingest(
            s,
            tenant,
            (SAMPLES / "POL-PROC-001_rev2.0.md").read_text(),
            "POL-PROC-001_rev2.0.md",
            golden,
            m,
            mapping_meta_writer(golden.metadata),
            planner=GroupingPlanner(),
        )
        apply_changeset(s, result.changeset, m, approve_all=True)
        by_title = {k.title: k for k in s.scalars(select(Skill))}
        selection = by_title["Selezionare fornitore"].code
        group = by_title["Gestire i fornitori"]
        group_version = group.version

    with open_session() as s:  # a skill invoked by a composite: the composite loses that step
        result = delete_skill(s, tenant, selection, m, "admin")
        assert result.updated_skills == [group.code]
        with pytest.raises(ValueError, match="già eliminata"):
            delete_skill(s, tenant, selection, m, "admin")

    with open_session() as s:
        skill = s.scalar(select(Skill).where(Skill.code == selection))
        assert skill.status is SkillStatus.DEPRECATED  # still there: history kept
        group = s.scalar(select(Skill).where(Skill.code == group.code))
        assert group.version != group_version
        steps = s.scalars(select(SkillElement).where(SkillElement.skill_id == group.id)).all()
        invoke = [e for e in steps if (e.structured or {}).get("invoke_skill") == selection]
        assert invoke and all(e.status is ElementStatus.DEPRECATED for e in invoke)
        assert selection not in {k.code for k in load_existing(s).skills}

    store = PostgresSkillStore(open_session, methodology=m)
    assert store.get(selection) is None or store.get(selection).status.value == "deprecated"
    assert selection not in {c.code for c in store.search("selezionare fornitore", top_k=20)}

    with open_session() as s:  # the process with its whole branch
        delete_node(s, tenant, "S.01", m, "admin")
    with open_session() as s:
        nodes = {n.code: n.status.value for n in s.scalars(select(TaxonomyNode))}
        assert nodes["S.01"] == nodes["S.01.01"] == "deprecated" and nodes["S"] == "active"
        assert all(k.status is SkillStatus.DEPRECATED for k in s.scalars(select(Skill)))


def test_create_nodes_and_skill_by_hand(tenant_session, methodology):
    from skillsgen.changesets import add_element, create_domain, create_node, create_skill
    from skillsgen.domain.models import SkillType, TaxonomyNode
    from skillsgen.skills.repository import load_skill_document

    tenant, open_session = tenant_session
    with open_session() as s:
        for d in methodology.taxonomy["default_domains"]:
            create_domain(s, tenant, d["code"], d["name"], d["description"], methodology, "anna")
        _, process = create_node(s, tenant, "C", "Gestione resi", "Resi dai clienti", methodology, "anna")
        _, sub = create_node(s, tenant, process, "Ispezione del reso", "", methodology, "anna")
        assert (process, sub) == ("C.01", "C.01.01")
        with pytest.raises(ValueError, match="dominio"):
            create_skill(s, tenant, "C", "Valutare il reso", SkillType.PROCEDURAL, "", methodology, "anna")
        with pytest.raises(ValueError, match="composta"):
            create_skill(s, tenant, sub, "Valutare il reso", SkillType.COMPOSITE, "", methodology, "anna")
        result = create_skill(
            s, tenant, sub, "Valutare il reso", SkillType.DECISIONAL, "", methodology, "anna"
        )
        code = result.created_skills[0]
        add_element(s, tenant, code, "rules", "Un reso oltre 30 giorni va rifiutato.", methodology, "anna")

    with open_session() as s:
        nodes = {n.code: n for n in s.scalars(select(TaxonomyNode))}
        assert nodes["C.01"].kind == "process" and nodes["C.01.01"].kind == "subprocess"
        assert {"name", "description"} <= set(nodes["C.01"].locked_fields)
        skill = s.scalar(select(Skill).where(Skill.code == code))
        assert skill is not None and skill.type is SkillType.DECISIONAL
        assert {"title", "trigger_description"} <= set(skill.locked_fields)
        # default description from the methodology, naming the process (not the sub-process)
        assert "Da usare quando" in skill.trigger_description and "Gestione resi" in skill.trigger_description
        doc = load_skill_document(s, skill)
        assert [e.text for e in doc.elements] == ["Un reso oltre 30 giorni va rifiutato."]
        assert (
            s.scalar(select(func.count()).select_from(SkillVersion).where(SkillVersion.skill_id == skill.id))
            == 2
        )


def test_usage_decides_what_agents_get_as_instructions(tenant_session, methodology):
    from skillsgen.changesets import edit_skill
    from skillsgen.search import StoreScope

    tenant, open_session = tenant_session
    with open_session() as s:
        res = _ingest_sup(s, tenant, methodology)
        apply_changeset(s, res.changeset, methodology, approve_all=True)
        skill = s.scalar(select(Skill).where(Skill.code == "SK-0001"))
        assert skill is not None and skill.usage_execute and not skill.usage_validate_action
        with pytest.raises(ValueError, match="almeno un uso"):
            edit_skill(s, tenant, "SK-0001", {"usage_execute": False}, methodology, "anna")
        edit_skill(
            s,
            tenant,
            "SK-0001",
            {"usage_execute": False, "usage_validate_action": True},
            methodology,
            "anna",
        )
        assert "usage_execute" not in (skill.locked_fields or [])

    agents = PostgresSkillStore(open_session, methodology=methodology)
    assert agents.get("SK-0001") is None  # validation only: not served as instructions
    assert agents.get("SK-0001", for_validation=True) is not None  # but get_applicable_rules still answers
    assert "SK-0001" not in [
        h.code for h in agents.search("controllo world-check del nuovo fornitore", top_k=5)
    ]
    web = PostgresSkillStore(
        open_session, methodology=methodology, scope=StoreScope(include_drafts=True, instructions_only=False)
    )
    assert web.get("SK-0001") is not None


def test_platform_prompts_for_skills_and_agents(tenant_session, methodology):
    from skillsgen.changesets import edit_skill
    from skillsgen.mcp.profiles import ProfileIn, create_profile
    from skillsgen.platform_prompts import agent_prompt, set_agent_prompt, set_skill_prompt, skill_prompts

    tenant, open_session = tenant_session
    with open_session() as s:
        res = _ingest_sup(s, tenant, methodology)
        apply_changeset(s, res.changeset, methodology, approve_all=True)
        code = s.scalar(
            select(Skill.code)
            .join(SkillElement, SkillElement.skill_id == Skill.id)
            .where(SkillElement.section == Section.RULES, Skill.type != SkillType.COMPOSITE)
            .order_by(Skill.code)
        )
        assert code is not None

        views = skill_prompts(s, code, methodology)
        assert [v.platform for v in views] == ["copilot_studio", "n8n", "claude"]
        assert all(not v.locked and f'get_skill con code="{code}"' in v.text for v in views)
        assert "get_applicable_rules" in views[0].text and "Prima di eseguire l'azione" not in views[0].text
        assert "MCP Client Tool" in views[1].text and "MCP Client Tool" not in views[0].text
        assert "{{" not in views[0].text and "<!--" not in views[0].text

        # declared validation changes the draft; English template on request
        edit_skill(s, tenant, code, {"usage_validate_action": True}, methodology, "anna")
        assert "Prima di eseguire l'azione" in skill_prompts(s, code, methodology)[0].text
        assert "Before carrying out the action" in skill_prompts(s, code, methodology, "en")[0].text

        # the user's text is locked; restoring brings the draft back
        set_skill_prompt(s, tenant, code, "n8n", "Testo mio", methodology, "anna")
        n8n = skill_prompts(s, code, methodology)[1]
        assert n8n.locked and n8n.text == "Testo mio\n" and n8n.updated_by == "anna"
        with pytest.raises(ValueError, match="vuoto"):
            set_skill_prompt(s, tenant, code, "n8n", "  ", methodology, "anna")
        set_skill_prompt(s, tenant, code, "n8n", None, methodology, "anna")
        assert not skill_prompts(s, code, methodology)[1].locked

        profile, _ = create_profile(
            s,
            tenant,
            ProfileIn(name="Agente fornitori", platform="copilot_studio", description="Anagrafica fornitori"),
        )
        view = agent_prompt(s, profile.id, methodology)
        assert view.platform == "copilot_studio" and not view.locked
        assert "skills-agente-fornitori" in view.text and "Anagrafica fornitori" in view.text
        assert f"- {code} · " in view.text and "valida l'azione" in view.text
        set_agent_prompt(s, tenant, profile.id, "Istruzioni mie", methodology, "anna")
        assert agent_prompt(s, profile.id, methodology).text == "Istruzioni mie\n"
