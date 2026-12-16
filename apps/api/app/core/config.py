from pathlib import Path

from pydantic import SecretStr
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
