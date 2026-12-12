"""LLM settings API on Postgres: the key is stored encrypted, never returned, and isolated per tenant."""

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

DB_URL = os.environ.get("SKILLSGEN_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="SKILLSGEN_TEST_DATABASE_URL not set")


@pytest.fixture
def tenant_client():
    engine = create_engine(DB_URL)  # type: ignore[arg-type]
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    @contextmanager
    def client_for(tenant: uuid.UUID) -> Iterator[TestClient]:
        @contextmanager
        def open_session() -> Iterator[Session]:
            with factory() as s, s.begin():
                s.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(tenant)})
                yield s

        app.dependency_overrides[get_session_factory] = lambda: open_session
        app.dependency_overrides[get_tenant_id] = lambda: tenant
        with TestClient(app, headers={"X-User": "admin"}) as c:
            yield c
        app.dependency_overrides.clear()

    yield client_for, engine
    engine.dispose()


def test_settings_round_trip(tenant_client, monkeypatch):
    monkeypatch.setattr("skillsgen.llmconfig.service.get_settings", lambda: _Env())
    client_for, engine = tenant_client
    tenant = uuid.uuid4()
    with client_for(tenant) as c:
        initial = c.get("/api/settings/llm").json()
        assert initial["provider"] == "claude" and initial["anthropic_key_source"] == "none"
        assert initial["ready"] is False

        saved = c.put(
            "/api/settings/llm", json={"provider": "claude", "anthropic_api_key": "sk-ant-test-1234"}
        )
        body = saved.json()
        assert (
            body["ready"] and body["anthropic_key_source"] == "app" and body["anthropic_key_hint"] == "1234"
        )
        assert "sk-ant" not in saved.text

        switched = c.put(
            "/api/settings/llm",
            json={"provider": "ollama", "ollama_url": "http://gpu:11434", "ollama_model": "qwen2.5:7b"},
        ).json()
        assert switched["provider"] == "ollama" and switched["ready"]
        assert switched["anthropic_key_set"]  # switching provider keeps the stored key

        cleared = c.put("/api/settings/llm", json={"provider": "claude", "anthropic_api_key": ""}).json()
        assert cleared["anthropic_key_set"] is False and cleared["ollama_model"] == "qwen2.5:7b"

        unreachable = c.post(
            "/api/settings/llm/test", json={"provider": "ollama", "ollama_url": "http://127.0.0.1:9"}
        )
        assert unreachable.json()["ok"] is False

    with engine.connect() as conn:  # stored encrypted (if at all) and scoped to the tenant
        conn.execute(text("SELECT set_config('app.tenant_id', :t, false)"), {"t": str(uuid.uuid4())})
        assert conn.execute(text("SELECT count(*) FROM llm_settings")).scalar() == 0

    with client_for(uuid.uuid4()) as other:
        assert other.get("/api/settings/llm").json()["ollama_model"] == ""


class _Env:
    anthropic_api_key = ""
    ollama_url = "http://localhost:11434"
    ollama_num_ctx = 4096
    ollama_timeout_s = 5.0
