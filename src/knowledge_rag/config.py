from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    database_url: str = "postgresql+psycopg://knowledge:knowledge@localhost:5432/knowledge"
    qdrant_url: str = "http://localhost:6333"
    qdrant_api_key: SecretStr = SecretStr("")
    youtube_api_key: SecretStr = SecretStr("")
    config_file: Path = Path("config.yaml")
    export_dir: Path = Path("data/exports")
    import_dir: Path = Path("data/imports")
    embedding_provider: str = "demo"
    embedding_model: str = "text-embedding-3-small"
    embedding_dimensions: int = Field(default=1536, ge=64, le=4096)
    # Embeddings: demo (hash), local (OpenAI-compatible server such as Ollama, never billed),
    # openai-compatible (billed endpoint using PROVIDER_* settings).
    embedding_base_url: str = "http://host.docker.internal:11434/v1"
    embedding_send_dimensions: bool = False
    # LLM: none, anthropic, openai-compatible (e.g. a company Qwen endpoint).
    llm_provider: str = "none"
    llm_model: str = ""
    anthropic_api_key: SecretStr = SecretStr("")
    anthropic_base_url: str = "https://api.anthropic.com"
    # Thinking/effort for Anthropic calls; empty = model default. For JSON extraction with
    # claude-haiku-5-5, "disabled" saves the output tokens spent on reasoning.
    anthropic_thinking: str = Field(default="", pattern="^(|adaptive|disabled)$")
    anthropic_effort: str = Field(default="", pattern="^(|low|medium|high|xhigh|max)$")
    provider_base_url: str = "https://api.openai.com/v1"
    provider_api_key: SecretStr = SecretStr("")
    max_paid_calls_per_day: int = Field(default=0, ge=0)
    # Monthly spending cap in EUR for billed calls; 0 = no euro-based allowance.
    monthly_budget_eur: float = Field(default=0, ge=0)
    # Conservative default: 1 USD counted as 1 EUR, so the cap is never underestimated.
    usd_to_eur: float = Field(default=1.0, gt=0, le=2)
    enrich_batch: int = Field(default=20, ge=1, le=500)
    enrich_interval_seconds: int = Field(default=30, ge=5)
    library_dir: Path = Path("data/libri")
    # Project backlog ("Problematiche e miglioramenti"), versioned with the repository.
    backlog_file: Path = Path("docs/backlog.yaml")
    # Weekly radar output (digests + one folder per event), meant to be committed to git.
    radar_dir: Path = Path("radar")
    # Public base URL of radar_dir, used for links in e-mails, e.g.
    # https://github.com/<owner>/<repo>/blob/main/radar ; empty = no links.
    radar_public_url: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_starttls: bool = True
    smtp_user: str = ""
    smtp_password: SecretStr = SecretStr("")
    mail_from: str = ""
    # Comma-separated recipients of the weekly digest.
    mail_to: str = ""
    startup_sync: bool = True
    sync_interval_minutes: int = Field(default=60, ge=5)
    job_lease_seconds: int = Field(default=600, ge=30)
    max_job_attempts: int = Field(default=5, ge=1)
    chunk_chars: int = Field(default=1400, ge=200, le=10000)

    @property
    def namespace(self) -> str:
        import hashlib

        if self.embedding_provider == "demo":
            name = "demo-hash-v1-256"
        elif self.embedding_provider == "local":
            name = f"local-{self.embedding_base_url}-{self.embedding_model}-{self.embedding_dimensions}"
        else:
            name = (
                f"{self.embedding_provider}-{self.provider_base_url}-"
                f"{self.embedding_model}-{self.embedding_dimensions}"
            )
        return (
            "kr_"
            + hashlib.sha256(f"{name}-segments-v1-{self.chunk_chars}".encode()).hexdigest()[:20]
        )

    @property
    def dimensions(self) -> int:
        return 256 if self.embedding_provider == "demo" else self.embedding_dimensions


@lru_cache
def settings() -> Settings:
    return Settings()
