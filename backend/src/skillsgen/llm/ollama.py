"""Ollama implementation of `LLMClient`: an open-weights model served on premises, no external calls.

Structured output uses Ollama's `format` parameter with the JSON schema: the server constrains decoding to
the schema, and the reply is validated again with Pydantic. The methodology's model names (Claude ids) do
not apply here: every task uses the model chosen in the settings.

On CPU every token counts (a 7B model reads ~30 and writes ~4 tokens per second), so the prompt carries a
compact digest of the schema instead of the full JSON schema, and asks for compact JSON without empty fields.
"""

import re
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from skillsgen.llm.client import LLMError

T = TypeVar("T", bound=BaseModel)

_JSON_HINT = (
    "\n\nRispondi solo con JSON compatto su una riga, senza spazi o a capo superflui e senza testo prima o "
    "dopo. Ometti i campi vuoti, nulli o con il valore predefinito. Struttura (* = obbligatorio):\n{digest}"
)


def _type(spec: dict[str, Any], defs: dict[str, Any]) -> str:
    if "$ref" in spec:
        name = str(spec["$ref"]).rsplit("/", 1)[-1]
        target = defs.get(name, {})
        return _type(target, defs) if "enum" in target else name  # enums are written inline
    if "enum" in spec:
        return "|".join(str(v) for v in spec["enum"])
    if "anyOf" in spec:
        options = [_type(o, defs) for o in spec["anyOf"] if o.get("type") != "null"]
        return " o ".join(dict.fromkeys(options))
    if spec.get("type") == "array":
        return f"lista di {_type(spec.get('items', {}), defs)}"
    return str(spec.get("type", "valore"))


def _first_sentence(text: str, limit: int = 110) -> str:
    sentence = re.split(r"\.\s+(?=[A-Z])", text.strip().split("\n")[0])[0].rstrip(".")
    return sentence if len(sentence) <= limit else sentence[: limit - 1] + "…"


def schema_digest(schema: dict[str, Any]) -> str:
    """One line per object type: `Name: field* (type): description; ...`. Much shorter than the schema."""
    defs = schema.get("$defs", {})
    objects = {schema.get("title", "Risposta"): schema, **defs}
    lines = []
    for name, obj in objects.items():
        if "properties" not in obj:
            continue
        required = set(obj.get("required", []))
        fields = []
        for field, spec in obj.get("properties", {}).items():
            item = f"{field}{'*' if field in required else ''} ({_type(spec, defs)})"
            if spec.get("description"):
                item += f": {_first_sentence(spec['description'])}"
            fields.append(item)
        lines.append(f"- {name}: " + "; ".join(fields))
    return "\n".join(lines)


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
            {"role": "user", "content": prompt + _JSON_HINT.format(digest=schema_digest(json_schema))}
        )
        body: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "format": json_schema,
            "stream": False,
            "keep_alive": "30m",  # loading a 7B model on CPU takes about a minute: keep it between calls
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
