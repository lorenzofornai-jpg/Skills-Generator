from fastapi.testclient import TestClient

from skillsgen.api.main import app


def test_health_and_methodology():
    with TestClient(app) as client:
        assert client.get("/health").json()["status"] == "ok"
        m = client.get("/api/methodology").json()
        assert m["version"] == "1.0.0"
        assert "find_skills" in m["mcp"]["tools"]
