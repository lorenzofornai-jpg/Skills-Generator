"""Application settings, read from environment variables prefixed with SKILLSGEN_."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # .env in the repository root (also read by docker compose) or in backend/
    model_config = SettingsConfigDict(env_prefix="SKILLSGEN_", env_file=("../.env", ".env"), extra="ignore")

    database_url: str = "postgresql+psycopg://skillsgen:skillsgen@localhost:5432/skillsgen"
    # Who uses the web app: "local" = accounts managed in the app (default), "oidc" = company login,
    # "off" = no login, the user name comes from the X-User header (tests and quick demos only)
    auth_mode: str = "local"
    session_hours: int = 12
    # Single-tenant installs and development; multi-tenant requests carry their own tenant
    default_tenant_id: str = "00000000-0000-0000-0000-000000000001"

    s3_endpoint: str = "http://localhost:9000"
    s3_bucket: str = "skillsgen"
    s3_access_key: str = "minioadmin"
    s3_secret_key: str = "minioadmin"

    oidc_issuer: str = "http://localhost:8080/realms/skillsgen"

    # Default LLM configuration. The provider chosen in the app (Impostazioni page, table llm_settings)
    # takes precedence; the API key here is the fallback when no key was entered in the app.
    anthropic_api_key: str = ""
    ollama_url: str = "http://localhost:11434"
    ollama_num_ctx: int = 16384  # context window requested from Ollama
    ollama_timeout_s: float = 900.0  # a long section on CPU can take minutes
    # Documents processed at the same time; the others wait in queue. Keep 1 with a local model.
    max_parallel_jobs: int = 1

    # Encrypts secrets stored in the database (API keys). Set it in production; when empty a random key
    # is generated once in data_dir/secret.key.
    secret_key: str = ""
    data_dir: Path = Path.home() / ".skillsgen"

    # none | hashing (offline, no meaning) | voyage | openai | local (sentence-transformers)
    embedding_provider: Literal["none", "hashing", "voyage", "openai", "local"] = "none"
    embedding_model: str = "voyage-3.5"
    embedding_dim: int = 1024
    embedding_api_key: str = ""

    # MCP endpoint
    mcp_public_url: str = "http://localhost:8000/mcp"
    oidc_audience: str = "skills-generator"
    oidc_tenant_claim: str = "tenant_id"
    mcp_allow_anonymous: bool = False  # development only: default tenant, full scope, no key

    methodology_dir: Path = Path(__file__).resolve().parents[4] / "methodology"

    improvement_enabled: bool = False
    improvement_monthly_budget_usd: float = 50.0


@lru_cache
def get_settings() -> Settings:
    return Settings()
