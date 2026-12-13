"""REST API end-to-end on Postgres: upload → job → review → apply → browse → edit → rename → export."""

import io
import os
import time
import uuid
import zipfile
from collections.abc import Iterator
from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from skillsgen.api.deps import get_session_factory, get_tenant_id
from skillsgen.api.main import app
from tests.conftest import GOLDEN, SAMPLES

DB_URL = os.environ.get("SKILLSGEN_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="SKILLSGEN_TEST_DATABASE_URL not set")


@pytest.fixture
def client():
    engine = create_engine(DB_URL)  # type: ignore[arg-type]
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    tenant = uuid.uuid4()

    @contextmanager
    def open_session() -> Iterator[Session]:
        with factory() as s, s.begin():
            s.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(tenant)})
            yield s

    app.dependency_overrides[get_session_factory] = lambda: open_session
    app.dependency_overrides[get_tenant_id] = lambda: tenant
    with TestClient(app, headers={"X-User": "mario.rossi"}) as c:
        yield c
    app.dependency_overrides.clear()
    engine.dispose()


def _upload(client: TestClient) -> str:
    files = {
        "file": ("SOP-SUP-001_rev1.2.md", (SAMPLES / "SOP-SUP-001_rev1.2.md").read_bytes(), "text/markdown"),
        "golden": ("golden.yaml", (GOLDEN / "SOP-SUP-001_rev1.2.yaml").read_bytes(), "application/yaml"),
    }
    job = client.post("/api/documents", files=files)
    assert job.status_code == 202, job.text
    job_id = job.json()["id"]
    for _ in range(100):
        state = client.get(f"/api/jobs/{job_id}").json()
        if state["status"] not in ("queued", "running"):
            break
        time.sleep(0.05)
    assert state["status"] == "done", state
    assert state["total"] == 10 and state["done"] == 10
    return str(state["changeset_id"])


def test_review_and_edit_flow(client):
    cs_id = _upload(client)

    docs = client.get("/api/documents").json()
    assert docs[0]["code"] == "SOP-SUP-001" and docs[0]["versions"][0]["chunks"] == 13

    listed = client.get("/api/changesets").json()
    assert listed[0]["id"] == cs_id and listed[0]["counts"]["pending"] > 0
    detail = client.get(f"/api/changesets/{cs_id}").json()
    groups = {op["group"] for op in detail["operations"]}
    assert {"Tassonomia", "Qualificare nuovo fornitore"} <= groups
    assert detail["created_by"] == "mario.rossi"

    # reject one element, approve everything else, apply
    reject = next(
        op for op in detail["operations"] if op["label"].startswith("[rules] I documenti di onboarding")
    )
    r = client.post(
        f"/api/changesets/{cs_id}/decisions", json={"decision": "rejected", "operation_ids": [reject["id"]]}
    )
    assert r.json()["changed"] == 1
    r = client.post(f"/api/changesets/{cs_id}/decisions", json={"decision": "approved", "only_risk": "low"})
    assert r.json()["changed"] > 0
    applied = client.post(f"/api/changesets/{cs_id}/apply", json={"approve_all": True}).json()
    assert applied["status"] == "applied" and applied["created_skills"] == ["SK-0001", "SK-0002"]

    skills = client.get("/api/skills").json()
    assert [s["code"] for s in skills] == ["SK-0001", "SK-0002"]
    assert client.get("/api/skills", params={"q": "punteggio ESG"}).json()[0]["code"] == "SK-0001"
    assert [s["code"] for s in client.get("/api/skills", params={"node": "P-01"}).json()] == [
        "SK-0001",
        "SK-0002",
    ]

    skill = client.get("/api/skills/SK-0001").json()
    texts = [e["text"] for e in skill["document"]["elements"]]
    assert not any(t.startswith("I documenti di onboarding") for t in texts)  # rejected
    assert skill["markdown"].startswith("---\nname: qualificare-nuovo-fornitore")
    assert skill["versions"][0]["version"] == "0.1.0"

    # human edit of a step: element locked, minor version bump, history
    r = client.patch(
        "/api/skills/SK-0001/elements/S1", json={"text": "Verificare sull'AVL l'assenza di fornitori attivi."}
    )
    assert r.status_code == 200 and r.json()["version"] == "0.2.0"
    skill = client.get("/api/skills/SK-0001").json()
    s1 = next(e for e in skill["document"]["elements"] if e["key"] == "S1")
    assert s1["locked"] and s1["text"].startswith("Verificare sull'AVL")
    assert skill["versions"][0]["created_by"] == "mario.rossi"

    # add and remove elements; metadata edit locks the field
    r = client.post(
        "/api/skills/SK-0001/elements",
        json={"section": "exceptions", "text": "Fornitore già bloccato: contattare Compliance."},
    )
    assert r.status_code == 201
    keys = [e["key"] for e in client.get("/api/skills/SK-0001").json()["document"]["elements"]]
    assert "E1" in keys
    assert client.delete("/api/skills/SK-0001/elements/E1").status_code == 200
    r = client.patch("/api/skills/SK-0001", json={"owner": "Vendor Master Team"})
    assert client.get("/api/skills/SK-0001").json()["locked_fields"] == ["owner"]

    # old versions stay readable
    old = client.get("/api/skills/SK-0001/versions/0.1.0")
    assert "Verificare sull'Approved Vendor List" in old.text

    # taxonomy rename keeps the old name as alias
    before = next(n for n in client.get("/api/taxonomy").json() if n["code"] == "P-01")
    assert before["kind"] == "process"
    node = client.patch("/api/taxonomy/P-01", json={"name": "Onboarding fornitore"}).json()
    assert node["name"] == "Onboarding fornitore" and node["aliases"] == [before["name"]]

    # every edit is a changeset of origin user, already applied
    user_cs = [c for c in client.get("/api/changesets").json() if c["origin"] == "user"]
    assert len(user_cs) == 5 and all(c["status"] == "applied" for c in user_cs)

    data = client.get("/api/skills/export.zip").content
    names = zipfile.ZipFile(io.BytesIO(data)).namelist()
    assert "qualificare-nuovo-fornitore/SKILL.md" in names


def test_duplicate_upload_and_errors(client):
    _upload(client)
    files = {
        "file": ("SOP-SUP-001_rev1.2.md", (SAMPLES / "SOP-SUP-001_rev1.2.md").read_bytes(), "text/markdown"),
        "golden": ("golden.yaml", (GOLDEN / "SOP-SUP-001_rev1.2.yaml").read_bytes(), "application/yaml"),
    }
    job_id = client.post("/api/documents", files=files).json()["id"]
    for _ in range(100):
        state = client.get(f"/api/jobs/{job_id}").json()
        if state["status"] not in ("queued", "running"):
            break
        time.sleep(0.05)
    assert state["status"] == "duplicate"
    assert client.get("/api/skills/SK-9999").status_code == 404
    assert client.patch("/api/skills/SK-9999/elements/S1", json={"text": "x"}).status_code == 404
    bad = client.post("/api/documents", files={"file": ("x.exe", b"MZ", "application/octet-stream")})
    assert bad.status_code == 415
