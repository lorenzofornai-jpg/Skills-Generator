"""Administration: which language model the app uses (Claude via API or Ollama on premises)."""

from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from skillsgen.api.deps import SessionDep, TenantDep, UserDep
from skillsgen.llm import LLMError, ollama_models
from skillsgen.llmconfig import LlmConfig, LlmSettingsIn, load_llm_config, save_llm_settings, test_connection

router = APIRouter(prefix="/api/settings", tags=["settings"])


class LlmSettingsOut(BaseModel):
    provider: Literal["claude", "ollama"]
    ready: bool
    anthropic_key_set: bool
    anthropic_key_source: Literal[
        "app", "env", "none"
    ]  # app = entered here; env = SKILLSGEN_ANTHROPIC_API_KEY
    anthropic_key_hint: str
    ollama_url: str
    ollama_model: str


class TestResult(BaseModel):
    ok: bool
    message: str


def _out(cfg: LlmConfig) -> LlmSettingsOut:
    return LlmSettingsOut(
        provider=cfg.provider,
        ready=cfg.ready,
        anthropic_key_set=bool(cfg.anthropic_api_key),
        anthropic_key_source=cfg.key_source,
        anthropic_key_hint=cfg.key_hint,
        ollama_url=cfg.ollama_url,
        ollama_model=cfg.ollama_model,
    )


@router.get("/llm", response_model=LlmSettingsOut)
def get_llm(session: SessionDep) -> LlmSettingsOut:
    return _out(load_llm_config(session))


@router.put("/llm", response_model=LlmSettingsOut)
def put_llm(body: LlmSettingsIn, session: SessionDep, tenant: TenantDep, user: UserDep) -> LlmSettingsOut:
    return _out(save_llm_settings(session, tenant, body, user))


@router.post("/llm/test", response_model=TestResult)
def test_llm(body: LlmSettingsIn, session: SessionDep) -> TestResult:
    """Tests the values in the form (not yet saved); a missing key falls back to the stored one."""
    stored = load_llm_config(session)
    new_key = body.anthropic_api_key.strip() if body.anthropic_api_key else ""
    cfg = LlmConfig(
        provider=body.provider,
        anthropic_api_key=new_key or stored.anthropic_api_key,
        ollama_url=(body.ollama_url or "").strip() or stored.ollama_url,
        ollama_model=(body.ollama_model if body.ollama_model is not None else stored.ollama_model).strip(),
    )
    try:
        return TestResult(ok=True, message=test_connection(cfg))
    except LLMError as exc:
        return TestResult(ok=False, message=str(exc))


@router.get("/llm/ollama-models", response_model=list[str])
def list_ollama_models(session: SessionDep, url: str | None = None) -> list[str]:
    try:
        return ollama_models(url or load_llm_config(session).ollama_url)
    except LLMError as exc:
        raise HTTPException(502, str(exc)) from exc
