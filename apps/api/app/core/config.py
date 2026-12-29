from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_ENV = Path(__file__).resolve().parents[4] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT_ENV,
        env_file_encoding="utf-8",
        extra="ignore",  # Compose reads the POSTGRES_* entries in the same file.
        hide_input_in_errors=True,
    )

    database_url: SecretStr


class GroqSettings(BaseSettings):
    model_config = Settings.model_config

    groq_api_key: SecretStr | None = None
    groq_free_tier_confirmed: bool = False


class PipelineSettings(BaseSettings):
    """Explicit runtime pipeline selection. Production default stays baseline until approved."""

    model_config = SettingsConfigDict(
        env_file=ROOT_ENV,
        env_file_encoding="utf-8",
        env_prefix="ASK_IIITDM_",
        extra="ignore",
        hide_input_in_errors=True,
    )

    pipeline_mode: Literal["baseline", "advanced"] = "baseline"
    answer_mode: Literal["extractive", "grounded", "sections"] = "extractive"
    reranker_device: Literal["cpu", "cuda", "disabled"] = "disabled"
    reranker_batch_size: int = Field(default=4, ge=1, le=32)
    context_budget_tokens: int = Field(default=6500, ge=1, le=7000)
    bm25_k1: float = Field(default=1.2, gt=0)
    bm25_b: float = Field(default=0.75, ge=0, le=1)
    tokenizer_cache_dir: Path | None = None
    cleaned_pages_path: Path | None = None

