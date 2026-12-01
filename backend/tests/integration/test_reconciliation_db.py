"""M2 on Postgres: new document version, locked elements, conflicts between sources."""

import os
import uuid
from collections.abc import Iterator
from contextlib import contextmanager

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from skillsgen.changesets import apply_changeset, changeset_detail, decide, edit_element, set_resolution
from skillsgen.domain.models import Decision
from skillsgen.extraction import GoldenExtractor
from skillsgen.search import PostgresSkillStore
from skillsgen.skills import mapping_meta_writer
from skillsgen.workers.pipeline import ingest
from tests.conftest import GOLDEN, SAMPLES

DB_URL = os.environ.get("SKILLSGEN_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="SKILLSGEN_TEST_DATABASE_URL not set")


@pytest.fixture
def tenant():
    engine = create_engine(DB_URL)  # type: ignore[arg-type]
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    tenant_id = uuid.uuid4()

    @contextmanager
    def open_session() -> Iterator[Session]:
        with factory() as s, s.begin():
            s.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(tenant_id)})
            yield s

    yield tenant_id, open_session
    engine.dispose()


def _ingest(open_session, tenant_id, methodology, doc: str, golden: str, approve: bool = False):
    g = GoldenExtractor(GOLDEN / golden)
    with open_session() as s:
        res = ingest(
            s, tenant_id, (SAMPLES / doc).read_text(), doc, g, methodology, mapping_meta_writer(g.metadata)
        )
        assert res.changeset is not None
        detail = changeset_detail(s, res.changeset.id)
        if approve:
            apply_changeset(s, res.changeset, methodology, approve_all=True)
        return res.changeset.id, detail


def _ops(detail, op_type):
    return [o for o in detail.operations if o.op_type == op_type]


def test_new_version_updates_moves_and_deprecates(tenant, methodology):
    tid, open_session = tenant
    _ingest(open_session, tid, methodology, "SOP-SUP-001_rev1.2.md", "SOP-SUP-001_rev1.2.yaml", approve=True)
    cs_id, detail = _ingest(
        open_session, tid, methodology, "SOP-SUP-001_rev1.3.md", "SOP-SUP-001_rev1.3.yaml"
    )

    assert not _ops(detail, "create_skill")  # nothing duplicated
    updates = _ops(detail, "update_element")
    assert sorted(o.payload["text"][:22] for o in updates) == [
        "Le registrazioni incom",
        "Punteggio ESG sotto 45",
        "Punteggio ESG tra 45 e",
    ]
    assert all(o.decision == Decision.PENDING for o in updates)
    added = _ops(detail, "add_element")
    assert [o.payload["text"][:30] for o in added] == ["Per i fornitori di materiali d"]
    deprecated = _ops(detail, "deprecate_element")
    assert len(deprecated) == 1 and deprecated[0].label.startswith("[R9] I documenti di onboarding")
    moved = [o for o in _ops(detail, "update_element_source") if o.decision == Decision.AUTO_APPROVED]
    assert len(moved) >= 10

    with open_session() as s:
        from skillsgen.domain.models import Changeset

        result = apply_changeset(s, s.get(Changeset, cs_id), methodology, approve_all=True)
        assert result.updated_skills and "SK-0001" in result.updated_skills

    doc = PostgresSkillStore(open_session, methodology=methodology).get("SK-0001")
    assert doc is not None and doc.version == "1.0.0"  # rules changed → major
    versions = {s.version for e in doc.elements for s in e.sources if s.document_code == "SOP-SUP-001"}
    assert versions == {"1.3"}  # every source moved to the new version, none left on 1.2
    texts = [e.text for e in doc.elements]
    assert any("kick-off" in t for t in texts)
    assert not any(t.startswith("I documenti di onboarding") for t in texts)
    assert any(t.startswith("Punteggio ESG sotto 45") for t in texts)


def test_locked_element_gets_suggestion_only(tenant, methodology):
    tid, open_session = tenant
    _ingest(open_session, tid, methodology, "SOP-SUP-001_rev1.2.md", "SOP-SUP-001_rev1.2.yaml", approve=True)
    with open_session() as s:
        doc = PostgresSkillStore(lambda: open_session(), methodology=methodology)
        esg = next(e for e in doc.get("SK-0001").elements if e.text.startswith("Punteggio ESG sotto 40"))
        edit_element(
            s,
            tid,
            "SK-0001",
            esg.key,
            {"text": "Punteggio ESG sotto 40 (decisione del comitato)."},
            methodology,
            "qa",
        )

    cs_id, detail = _ingest(
        open_session, tid, methodology, "SOP-SUP-001_rev1.3.md", "SOP-SUP-001_rev1.3.yaml"
    )
    suggestion = [o for o in _ops(detail, "suggest_element_change") if o.label.startswith(f"[{esg.key}]")]
    assert len(suggestion) == 1 and suggestion[0].decision == Decision.PENDING
    assert not [o for o in _ops(detail, "update_element") if o.label.startswith(f"[{esg.key}]")]

    with open_session() as s:
        from skillsgen.domain.models import Changeset

        decide(s, cs_id, Decision.REJECTED, operation_ids=[suggestion[0].id])
        apply_changeset(s, s.get(Changeset, cs_id), methodology, approve_all=True)
    kept = next(
        e
        for e in PostgresSkillStore(open_session, methodology=methodology).get("SK-0001").elements
        if e.key == esg.key
    )
    assert kept.text == "Punteggio ESG sotto 40 (decisione del comitato)." and kept.locked


def test_conflict_between_sources_follows_authority(tenant, methodology):
    tid, open_session = tenant
    _ingest(open_session, tid, methodology, "SOP-SUP-001_rev1.2.md", "SOP-SUP-001_rev1.2.yaml", approve=True)
    cs_id, detail = _ingest(
        open_session, tid, methodology, "POL-PROC-001_rev2.0.md", "POL-PROC-001_rev2.0.yaml"
    )
    conflicts = _ops(detail, "flag_conflict")
    assert len(conflicts) == 1
    c = conflicts[0]
    assert c.payload["candidate_rank"] == 100 and c.payload["existing_rank"] == 80
    assert c.payload["recommendation"] == "candidate" and c.payload["changed_fields"] == ["esg_score"]

    with open_session() as s:
        from skillsgen.domain.models import Changeset

        set_resolution(s, cs_id, c.id, "candidate")
        apply_changeset(s, s.get(Changeset, cs_id), methodology, approve_all=True)
    el = next(
        e
        for e in PostgresSkillStore(open_session, methodology=methodology).get("SK-0001").elements
        if e.text.startswith("Punteggio ESG sotto 50")
    )
    assert [s.document_code for s in el.sources] == ["POL-PROC-001"]
    assert [s.document_code for s in el.contradicted_by] == ["SOP-SUP-001"]
