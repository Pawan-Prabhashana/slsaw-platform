"""Settings, read from SLSAW_* environment variables or a .env file."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SLSAW_", env_file=".env", extra="ignore")

    environment: str = "local"
    log_level: str = "INFO"
    log_json: bool = False

    # "memory" keeps everything in one process; "elastic" and "kafka" are the full stack.
    store: Literal["memory", "elastic"] = "memory"
    bus: Literal["memory", "kafka"] = "memory"
    elastic_url: str = "http://localhost:9200"
    elastic_api_key: SecretStr | None = None
    kafka_brokers: str = "localhost:9092"

    models_dir: Path = Path("models")
    encoder_dir: Path = Path("models/encoder")
    encoder_threads: int = 2

    user_agent: str = "slsaw/1.0 (+https://github.com/Pawan-Prabhashana/slsaw-platform)"
    news_interval_seconds: int = 300
    signals_interval_seconds: int = 1800
    risk_interval_seconds: int = 21600
    insights_interval_seconds: int = 300
    backfill_pages: int = 6
    retention_days: int = 60

    cors_origins: list[str] = ["http://localhost:5173", "http://localhost:8080"]
    rate_limit_per_minute: int = 120

    # Optional. Any OpenAI-compatible endpoint works, including a local Ollama.
    llm_base_url: str | None = None
    llm_model: str = "qwen2.5:3b"
    llm_api_key: SecretStr | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()
