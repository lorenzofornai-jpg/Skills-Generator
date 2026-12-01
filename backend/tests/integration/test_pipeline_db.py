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
from skillsgen.domain.models import Changeset, ChangesetStatus, ElementSource, Skill, SkillVersion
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
    assert doc.primary_node.code == "P-01.01"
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
