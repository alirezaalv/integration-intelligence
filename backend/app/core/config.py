"""Application settings loaded from environment variables / .env."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(REPO_ROOT / ".env"), extra="ignore")

    analysis_mode: Literal["deterministic", "ai"] = "deterministic"
    llm_provider: Literal["anthropic", "ollama"] = "anthropic"
    llm_model: str = ""
    anthropic_api_key: str = ""
    allow_remote_llm: bool = False
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2"
    embedding_model: str = "nomic-embed-text"
    retrieval_mode: Literal["hybrid", "lexical"] = "hybrid"

    max_agent_iterations: int = Field(5, ge=1, le=10)
    max_tool_calls: int = Field(15, ge=1, le=60)
    max_context_tokens: int = Field(16000, ge=1000)
    tool_timeout_seconds: float = 30.0
    analysis_timeout_seconds: float = 300.0
    max_tool_retries: int = Field(1, ge=0, le=3)
    max_retrieved_documents: int = Field(8, ge=1, le=50)
    max_upload_bytes: int = 5 * 1024 * 1024
    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]

    data_dir: Path = REPO_ROOT / "data"
    knowledge_base_dir: Path = REPO_ROOT / "knowledge_base"
    sample_platform_dir: Path = REPO_ROOT / "sample_platform"
    skills_dir: Path = REPO_ROOT / "skills"
    vendor_examples_dir: Path = REPO_ROOT / "vendor_examples"
    evaluations_dir: Path = REPO_ROOT / "evaluations"

    @property
    def app_db_path(self) -> Path:
        return self.data_dir / "app.db"

    @property
    def index_db_path(self) -> Path:
        return self.data_dir / "index.sqlite"

    @property
    def chroma_dir(self) -> Path:
        return self.data_dir / "chroma"

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def ai_enabled(self) -> bool:
        if self.analysis_mode != "ai":
            return False
        if self.llm_provider == "anthropic":
            return bool(self.anthropic_api_key) and self.allow_remote_llm
        return True

    @property
    def effective_model(self) -> str:
        if self.llm_model:
            return self.llm_model
        return self.ollama_model if self.llm_provider == "ollama" else "claude-sonnet-5-5"


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    s.data_dir.mkdir(parents=True, exist_ok=True)
    return s
