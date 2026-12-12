"""Ollama implementation of `LLMClient`: an open-weights model served on premises, no external calls.

Structured output uses Ollama's `format` parameter with the JSON schema: the server constrains decoding to
the schema, and the reply is validated again with Pydantic. The methodology's model names (Claude ids) do
not apply here: every task uses the model chosen in the settings.
"""

import json
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from skillsgen.llm.client import LLMError

T = TypeVar("T", bound=BaseModel)

_JSON_HINT = (
    "\n\nRispondi solo con un oggetto JSON conforme a questo schema, senza testo prima o dopo:\n{schema}"
)


class OllamaClient:
    def __init__(
        self,
        base_url: str,
        model: str,
        *,
        num_ctx: int = 16384,
        timeout_s: float = 900.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        if not model:
            raise LLMError("Nessun modello Ollama selezionato nelle impostazioni")
        self.model = model
        self.num_ctx = num_ctx
        self._http = httpx.Client(base_url=base_url.rstrip("/"), timeout=timeout_s, transport=transport)

    def structured(
        self,
        prompt: str,
        schema: type[T],
        *,
        model: str,
        max_tokens: int = 4000,
        system: str | None = None,
    ) -> T:
        json_schema = schema.model_json_schema()
        messages: list[dict[str, str]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append(
            {"role": "user", "content": prompt + _JSON_HINT.format(schema=json.dumps(json_schema))}
        )
        body: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "format": json_schema,
            "stream": False,
            "options": {"temperature": 0, "num_ctx": self.num_ctx, "num_predict": max_tokens},
        }
        last_error: Exception | None = None
        for _ in range(2):  # small models occasionally emit invalid JSON: one retry
            content = self._chat(body)
            try:
                return schema.model_validate_json(content)
            except ValidationError as exc:
                last_error = exc
        raise LLMError(f"Il modello {self.model} non ha prodotto un JSON valido: {last_error}")

    def _chat(self, body: dict[str, Any]) -> str:
        try:
            response = self._http.post("/api/chat", json=body)
        except httpx.HTTPError as exc:
            raise LLMError(f"Ollama non raggiungibile: {exc}") from exc
        if response.status_code == 404:
            raise LLMError(f"Modello {self.model} non installato in Ollama (ollama pull {self.model})")
        if response.status_code >= 400:
            raise LLMError(f"Ollama ha risposto {response.status_code}: {response.text[:300]}")
        content: str = response.json().get("message", {}).get("content", "")
        return content


def ollama_models(
    base_url: str, *, timeout_s: float = 10.0, transport: httpx.BaseTransport | None = None
) -> list[str]:
    """Names of the models installed in an Ollama server (raises LLMError if unreachable)."""
    try:
        with httpx.Client(base_url=base_url.rstrip("/"), timeout=timeout_s, transport=transport) as http:
            response = http.get("/api/tags")
            response.raise_for_status()
    except httpx.HTTPError as exc:
        raise LLMError(f"Ollama non raggiungibile su {base_url}: {exc}") from exc
    return sorted(m["name"] for m in response.json().get("models", []))
