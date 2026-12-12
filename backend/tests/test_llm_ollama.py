"""Ollama client, secret encryption and provider selection, without network or LLM."""

import json

import httpx
import pytest

from skillsgen.core import secrets
from skillsgen.core.config import get_settings
from skillsgen.domain.schemas import ChunkExtraction
from skillsgen.extraction import LLMExtractor
from skillsgen.llm import LLMError, OllamaClient, ollama_models
from skillsgen.llmconfig import LlmConfig
from skillsgen.workers.components import NoExtractorError, build_components

ELEMENTS = {
    "elements": [
        {
            "section": "rules",
            "kind": "threshold",
            "text": "Oltre 5.000 € servono tre offerte.",
            "activity": "Richiedere offerte",
            "structured": {
                "condition": {"field": "tcv_eur", "op": "gt", "value": 5000},
                "outcome": "Tre offerte",
            },
        }
    ]
}


def _chat_transport(replies: list[str], seen: list[dict]) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/chat"
        seen.append(json.loads(request.content))
        return httpx.Response(200, json={"message": {"role": "assistant", "content": replies.pop(0)}})

    return httpx.MockTransport(handler)


def test_structured_output_uses_configured_model_and_schema():
    seen: list[dict] = []
    client = OllamaClient(
        "http://ollama:11434/", "qwen2.5:7b", transport=_chat_transport([json.dumps(ELEMENTS)], seen)
    )
    result = client.structured("Estrai", ChunkExtraction, model="claude-sonnet-5-5", system="Analista")
    assert result.elements[0].structured is not None
    body = seen[0]
    assert body["model"] == "qwen2.5:7b"  # the methodology's Claude id is ignored
    assert body["format"] == ChunkExtraction.model_json_schema()
    assert body["stream"] is False and body["options"]["temperature"] == 0
    assert [m["role"] for m in body["messages"]] == ["system", "user"]
    prompt = body["messages"][-1]["content"]
    assert "$defs" not in prompt and "JSON compatto" in prompt  # digest, not the full schema
    assert "section* (scope|prerequisites|procedure|" in prompt  # enums written inline


def test_invalid_json_is_retried_once_then_fails():
    seen: list[dict] = []
    ok = OllamaClient("http://o", "m", transport=_chat_transport(["{non json", json.dumps(ELEMENTS)], seen))
    assert ok.structured("x", ChunkExtraction, model="-").elements
    assert len(seen) == 2

    bad = OllamaClient("http://o", "m", transport=_chat_transport(["{", "{"], []))
    with pytest.raises(LLMError, match="JSON valido"):
        bad.structured("x", ChunkExtraction, model="-")


def test_missing_model_and_unreachable_server_are_clear_errors():
    missing = OllamaClient("http://o", "llama9", transport=httpx.MockTransport(lambda r: httpx.Response(404)))
    with pytest.raises(LLMError, match="ollama pull llama9"):
        missing.structured("x", ChunkExtraction, model="-")

    def down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    with pytest.raises(LLMError, match="non raggiungibile"):
        ollama_models("http://o", transport=httpx.MockTransport(down))


def test_installed_models_are_listed():
    tags = {"models": [{"name": "qwen2.5:7b"}, {"name": "llama3.1:8b"}]}
    transport = httpx.MockTransport(lambda r: httpx.Response(200, json=tags))
    assert ollama_models("http://o", transport=transport) == ["llama3.1:8b", "qwen2.5:7b"]


def test_build_components_follows_the_provider(methodology):
    comp = build_components(
        methodology, llm=LlmConfig(provider="ollama", ollama_url="http://o", ollama_model="m")
    )
    assert isinstance(comp.extractor, LLMExtractor) and comp.llm_label == "Ollama (m)"

    with pytest.raises(NoExtractorError, match="modello Ollama"):
        build_components(methodology, llm=LlmConfig(provider="ollama", ollama_url="http://o"))
    with pytest.raises(NoExtractorError, match="chiave API di Claude"):
        build_components(methodology, llm=LlmConfig(provider="claude"))


def test_secrets_round_trip_and_survive_only_with_the_same_key(tmp_path, monkeypatch):
    monkeypatch.setenv("SKILLSGEN_SECRET_KEY", "")
    monkeypatch.setenv("SKILLSGEN_DATA_DIR", str(tmp_path))
    get_settings.cache_clear()
    secrets._fernet.cache_clear()
    try:
        token = secrets.encrypt("sk-ant-segreta")
        assert "sk-ant" not in token and secrets.decrypt(token) == "sk-ant-segreta"
        assert (tmp_path / "secret.key").stat().st_mode & 0o077 == 0  # readable by the owner only

        monkeypatch.setenv("SKILLSGEN_SECRET_KEY", "un-altro-segreto")
        get_settings.cache_clear()
        secrets._fernet.cache_clear()
        assert secrets.decrypt(token) is None  # key changed: the value must be entered again
    finally:
        get_settings.cache_clear()
        secrets._fernet.cache_clear()
