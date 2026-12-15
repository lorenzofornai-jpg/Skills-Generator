"""Local accounts: first administrator, login, roles enforced on the API, user management."""

import os
import uuid
from collections.abc import Iterator
from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from skillsgen.api.deps import get_session_factory, get_tenant_id
from skillsgen.api.main import app
from skillsgen.core.config import get_settings

DB_URL = os.environ.get("SKILLSGEN_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="SKILLSGEN_TEST_DATABASE_URL not set")


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("SKILLSGEN_AUTH_MODE", "local")
    get_settings.cache_clear()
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
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
    engine.dispose()
    monkeypatch.delenv("SKILLSGEN_AUTH_MODE")
    get_settings.cache_clear()


def test_first_administrator_login_and_roles(client):
    status = client.get("/api/auth/status").json()
    assert status["setup_required"] and status["user"] is None
    assert client.get("/api/skills").status_code == 401

    weak = client.post(
        "/api/auth/setup", json={"username": "anna", "display_name": "Anna", "password": "corta"}
    )
    assert weak.status_code == 422
    admin = client.post(
        "/api/auth/setup",
        json={"username": "Anna.Bianchi", "display_name": "Anna Bianchi", "password": "una-password-lunga"},
    ).json()
    assert admin["username"] == "anna.bianchi" and set(admin["roles"]) == {
        "ai_engineer",
        "ai_approver",
        "admin",
    }
    assert client.get("/api/auth/status").json()["user"]["display_name"] == "Anna Bianchi"  # cookie set
    again = client.post(
        "/api/auth/setup", json={"username": "x1", "display_name": "X", "password": "0123456789"}
    )
    assert again.status_code == 409

    # the administrator creates an approver without the engineer role
    created = client.post(
        "/api/users",
        json={
            "username": "marco",
            "display_name": "Marco",
            "password": "password-di-marco",
            "roles": ["ai_approver"],
        },
    )
    assert created.status_code == 201
    assert (
        client.post(
            "/api/users", json={"username": "marco", "display_name": "M", "password": "0123456789"}
        ).status_code
        == 422
    )

    client.post("/api/auth/logout")
    assert client.get("/api/skills").status_code == 401
    assert (
        client.post("/api/auth/login", json={"username": "marco", "password": "sbagliata"}).status_code == 401
    )
    assert (
        client.post(
            "/api/auth/login", json={"username": "MARCO", "password": "password-di-marco"}
        ).status_code
        == 200
    )

    assert client.get("/api/skills").status_code == 200  # everyone reads
    denied = client.post("/api/taxonomy/domains", json={"code": "C", "name": "Core", "description": ""})
    assert denied.status_code == 403 and "AI Engineer" in denied.json()["detail"]
    assert client.get("/api/settings/llm").status_code == 403  # administrators only
    assert client.get("/api/users").status_code == 403


def test_last_administrator_cannot_be_removed_and_disabled_users_cannot_log_in(client):
    me = client.post(
        "/api/auth/setup", json={"username": "anna", "display_name": "Anna", "password": "una-password-lunga"}
    ).json()
    lost = client.patch(f"/api/users/{me['id']}", json={"roles": ["ai_engineer"]})
    assert lost.status_code == 422 and "amministratore" in lost.json()["detail"]
    assert client.patch(f"/api/users/{me['id']}", json={"active": False}).status_code == 422

    luca = client.post(
        "/api/users",
        json={"username": "luca", "display_name": "Luca", "password": "password-di-luca", "roles": []},
    ).json()
    assert client.patch(f"/api/users/{luca['id']}", json={"active": False}).json()["active"] is False
    client.post("/api/auth/logout")
    assert (
        client.post("/api/auth/login", json={"username": "luca", "password": "password-di-luca"}).status_code
        == 401
    )
    for _ in range(5):
        client.post("/api/auth/login", json={"username": "anna", "password": "sbagliata"})
    blocked = client.post("/api/auth/login", json={"username": "anna", "password": "una-password-lunga"})
    assert blocked.status_code == 429


def test_tampered_or_foreign_cookie_is_ignored(client):
    client.post(
        "/api/auth/setup", json={"username": "anna", "display_name": "Anna", "password": "una-password-lunga"}
    )
    token = client.cookies.get("sg_session")
    client.cookies.set("sg_session", token[:-1] + ("0" if token[-1] != "0" else "1"))
    assert client.get("/api/auth/status").json()["user"] is None
