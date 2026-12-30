"""Application settings and persona configuration loader."""

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Environment-backed runtime settings."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Gemini / Google ADK
    google_api_key: str = ""
    gemini_model_fast: str = "gemini-helium"
    gemini_model_pro: str = "gemini-4-hydrogen"
    gemini_model_fallbacks: str = (
        "gemini-helium,gemini-4-hydrogen,gemini-3.8-flash,gemini-3.5-flash,gemini-3.5-flash-lite"
    )

    @property
    def fallback_models(self) -> list[str]:
        """Return ordered list of fallback Gemini model IDs."""
        return [m.strip() for m in self.gemini_model_fallbacks.split(",") if m.strip()]

    # Runtime & Safety
    dry_run: bool = True
    require_human_review: bool = True
    posts_per_day: int = 2
    timezone: str = "Asia/Kolkata"
    eval_min_score: float = 7.5
    max_revisions: int = 2

    # Database
    database_url: str = "sqlite+aiosqlite:///./social_agent.db"

    # Temporal
    temporal_address: str = "localhost:7233"
    temporal_namespace: str = "default"
    temporal_task_queue: str = "social-media-agent-queue"

    # A2A Service URLs
    topic_agent_url: str = "http://localhost:8001"
    creator_agent_url: str = "http://localhost:8002"
    eval_agent_url: str = "http://localhost:8003"
    social_agent_url: str = "http://localhost:8004"
    orchestrator_agent_url: str = "http://localhost:8000"

    # X / Twitter API v2
    x_api_key: str = ""
    x_api_secret: str = ""
    x_access_token: str = ""
    x_access_token_secret: str = ""
    x_bearer_token: str = ""

    # Hermes Agent / Telegram
    hermes_webhook_url: str = ""
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""

    # Config paths
    persona_path: Path = Path("config/persona.yaml")
    persona_example_path: Path = Path("config/persona.example.yaml")


class PlatformRules(BaseModel):
    """Per-platform formatting constraints."""

    max_chars: int = 280
    allow_threads: bool = True
    max_thread_tweets: int = 4
    preferred_formats: list[str] = Field(default_factory=lambda: ["single_insight"])


class PersonaConfig(BaseModel):
    """User voice, topics, and source configuration loaded from YAML."""

    name: str = "Tech Builder"
    handle: str = "@your_handle"
    topics: list[str] = Field(default_factory=list)
    tone: dict[str, Any] = Field(default_factory=dict)
    platforms: dict[str, PlatformRules] = Field(default_factory=dict)
    sources: dict[str, Any] = Field(default_factory=dict)


@lru_cache
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()


def load_persona(settings: Settings | None = None) -> PersonaConfig:
    """Load persona.yaml, falling back to persona.example.yaml."""
    cfg = settings or get_settings()
    path = cfg.persona_path if cfg.persona_path.exists() else cfg.persona_example_path
    if not path.exists():
        return PersonaConfig()
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return PersonaConfig.model_validate(data)
