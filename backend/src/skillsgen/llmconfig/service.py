"""Load, save and apply the tenant's language-model settings.

Resolution: the row in `llm_settings` (Impostazioni page) wins; without it, the environment
(SKILLSGEN_ANTHROPIC_API_KEY) keeps working as before. The Claude API key is stored encrypted and never
returned: the API exposes only whether it is set and its last characters.
"""

from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from skillsgen.core.config import get_settings
from skillsgen.core.secrets import decrypt, encrypt
from skillsgen.domain.models import LlmSettings
from skillsgen.llm import LLMClient, LLMError

Provider = Literal["claude", "ollama"]
KeySource = Literal["app", "env", "none"]


@dataclass(frozen=True)
class LlmConfig:
    provider: Provider
    anthropic_api_key: str = ""
    key_source: KeySource = "none"
    key_hint: str = ""
    ollama_url: str = ""
    ollama_model: str = ""

    @property
    def label(self) -> str:
        """Human-readable name shown while a job runs."""
        return f"Ollama ({self.ollama_model})" if self.provider == "ollama" else "Claude"

    @property
    def ready(self) -> bool:
        if self.provider == "ollama":
            return bool(self.ollama_url and self.ollama_model)
        return bool(self.anthropic_api_key)


class LlmSettingsIn(BaseModel):
    provider: Provider
    # None = keep the stored key; "" = remove it; any other value = new key
    anthropic_api_key: str | None = None
    ollama_url: str | None = None
    ollama_model: str | None = None


def _hint(key: str) -> str:
    return key[-4:] if len(key) >= 8 else ""


def env_llm_config() -> LlmConfig:
    s = get_settings()
    key = s.anthropic_api_key
    return LlmConfig(
        provider="claude",
        anthropic_api_key=key,
        key_source="env" if key else "none",
        key_hint=_hint(key),
        ollama_url=s.ollama_url,
    )


def _row(session: Session) -> LlmSettings | None:
    return session.scalars(select(LlmSettings)).one_or_none()  # RLS: the current tenant's row


def load_llm_config(session: Session) -> LlmConfig:
    row = _row(session)
    env = env_llm_config()
    if row is None:
        return env
    stored = decrypt(row.anthropic_api_key_enc) if row.anthropic_api_key_enc else None
    source: KeySource
    if stored:
        key, source, hint = stored, "app", row.anthropic_key_hint or ""
    else:
        key, source, hint = env.anthropic_api_key, env.key_source, env.key_hint
    provider: Provider = "ollama" if row.provider == "ollama" else "claude"
    return LlmConfig(
        provider=provider,
        anthropic_api_key=key,
        key_source=source,
        key_hint=hint,
        ollama_url=row.ollama_url or env.ollama_url,
        ollama_model=row.ollama_model or "",
    )


def save_llm_settings(session: Session, tenant: UUID, data: LlmSettingsIn, user: str) -> LlmConfig:
    row = _row(session)
    if row is None:
        row = LlmSettings(tenant_id=tenant)
        session.add(row)
    row.provider = data.provider
    if data.anthropic_api_key is not None:
        key = data.anthropic_api_key.strip()
        row.anthropic_api_key_enc = encrypt(key) if key else None
        row.anthropic_key_hint = _hint(key) if key else None
    if data.ollama_url is not None:
        row.ollama_url = data.ollama_url.strip() or None
    if data.ollama_model is not None:
        row.ollama_model = data.ollama_model.strip() or None
    row.updated_by = user
    session.flush()
    return load_llm_config(session)


def build_llm_client(cfg: LlmConfig) -> LLMClient | None:
    """The client for the configured provider, or None when it is not configured."""
    if not cfg.ready:
        return None
    if cfg.provider == "ollama":
        from skillsgen.llm import OllamaClient

        s = get_settings()
        return OllamaClient(
            cfg.ollama_url, cfg.ollama_model, num_ctx=s.ollama_num_ctx, timeout_s=s.ollama_timeout_s
        )
    from skillsgen.llm import AnthropicClient

    return AnthropicClient(cfg.anthropic_api_key)


def test_connection(cfg: LlmConfig) -> str:
    """Checks that the provider answers; returns a short message, raises LLMError otherwise."""
    if cfg.provider == "ollama":
        from skillsgen.llm import ollama_models

        models = ollama_models(cfg.ollama_url)
        if not cfg.ollama_model:
            return f"Ollama raggiungibile: {len(models)} modelli installati. Scegline uno."
        if cfg.ollama_model not in models:
            raise LLMError(
                f"Ollama è raggiungibile ma il modello {cfg.ollama_model} non è installato "
                f"(ollama pull {cfg.ollama_model})"
            )
        return f"Ollama raggiungibile, modello {cfg.ollama_model} installato."
    if not cfg.anthropic_api_key:
        raise LLMError("Nessuna chiave API di Claude configurata")
    import anthropic

    try:
        anthropic.Anthropic(api_key=cfg.anthropic_api_key).models.list(limit=1)
    except anthropic.AuthenticationError as exc:
        raise LLMError("La chiave API di Claude non è valida") from exc
    except anthropic.APIError as exc:
        raise LLMError(f"Claude non raggiungibile: {exc}") from exc
    return "Chiave API di Claude valida."
