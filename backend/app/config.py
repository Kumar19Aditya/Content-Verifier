"""Application settings, read from the project-root `.env` file and the environment."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class ModelLimits(BaseModel):
    """Groq free-plan limits for one model. Kept in settings because they can change."""

    requests_per_minute: int = 10
    requests_per_day: int = 100
    tokens_per_minute: int = 8_000
    tokens_per_day: int = 200_000


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        env_nested_delimiter="__",
        extra="ignore",
    )

    # Secrets and connections
    groq_api_key: SecretStr | None = None
    mongodb_uri: str = "mongodb://127.0.0.1:27018/?replicaSet=rs0"
    mongodb_db: str = "ha_copilot"
    qdrant_url: str = "http://127.0.0.1:6343"
    qdrant_api_key: SecretStr | None = None
    qdrant_prefix: str = "ha_copilot_"

    # Private local mongod started by scripts/dev.py
    mongod_path: str = ""
    mongod_port: int = 27018
    mongod_replset: str = "rs0"
    mongod_data_dir: Path = PROJECT_ROOT / "data" / "mongo"

    # Server
    api_host: str = "127.0.0.1"
    api_port: int = 8000
    frontend_origin: str = "http://localhost:5173"
    # Origins allowed to send state-changing requests (checked against the Origin header).
    allowed_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:8000",
            "http://127.0.0.1:8000",
        ]
    )
    cookie_secure: bool = False
    login_max_failures: int = 5
    login_window_minutes: int = 15
    session_idle_minutes: int = 30
    session_absolute_hours: int = 8
    demo_credentials_file: Path = PROJECT_ROOT / "data" / "demo_users.txt"
    log_level: str = "INFO"

    # Groq. LLM_MODE=fake swaps in an offline rule-based stand-in (end-to-end tests, demos).
    llm_mode: str = "groq"
    llm_model_small: str = "openai/gpt-oss-20b"
    llm_model_large: str = "openai/gpt-oss-120b"
    llm_max_call_tokens: int = 6_000
    groq_limits_small: ModelLimits = Field(default_factory=ModelLimits)
    groq_limits_large: ModelLimits = Field(default_factory=ModelLimits)

    # Embeddings ("fastembed" runs the real local models; "fake" is a deterministic
    # stand-in used only by automated tests)
    embedder: str = "fastembed"
    dense_model: str = "BAAI/bge-small-en-v1.5"
    dense_dim: int = 384
    sparse_model: str = "Qdrant/bm25"
    model_cache_dir: Path = PROJECT_ROOT / ".fastembed_cache"
    reranker_model: str = "Xenova/ms-marco-MiniLM-L-12-v2"

    # Search
    search_candidates: int = 30  # per retriever, before fusion and reranking
    evidence_keep: int = 6
    rrf_k: int = 60
    precedents_keep: int = 3
    # Below this best reranker score, evidence is "weak" and drafting must refuse.
    evidence_min_score: float = 0.0

    # Documents
    upload_dir: Path = PROJECT_ROOT / "data" / "uploads"
    max_upload_mb: int = 25
    max_docx_uncompressed_mb: int = 200
    chunk_target_tokens: int = 350
    chunk_overlap_tokens: int = 40
    chunk_max_table_tokens: int = 700

    # Jobs
    job_lease_seconds: int = 60
    job_max_attempts: int = 3
    job_poll_seconds: float = 1.0
    job_retry_base_seconds: float = 5.0

    @field_validator("api_host")
    @classmethod
    def _loopback_only(cls, value: str) -> str:
        """The app runs only on this computer: never listen on a network interface."""
        if value not in ("127.0.0.1", "localhost", "::1"):
            raise ValueError("API_HOST must be a loopback address (127.0.0.1).")
        return value

    @property
    def qdrant_chunks_collection(self) -> str:
        return f"{self.qdrant_prefix}dossier_chunks"

    @property
    def qdrant_precedents_collection(self) -> str:
        return f"{self.qdrant_prefix}precedent_answers"


@lru_cache
def get_settings() -> Settings:
    return Settings()
