"""Environment-driven configuration."""
from __future__ import annotations

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="ARXIV_MCP_",
        case_sensitive=False,
        extra="ignore",
    )

    cache_dir: Path = Path("./arxiv_cache")
    library_db: Path = Path("./arxiv_library.db")
    search_cache_ttl: int = 3600
    max_results: int = 50

    request_timeout: float = 30.0
    user_agent: str = Field(
        default="mcp-arxiv-server/0.1 (+https://github.com/Shehabginem/mcp-arxiv-server)"
    )

    pdf_max_chars: int = 120_000
    log_level: str = "INFO"


_settings: Settings | None = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings


def reset_settings_cache() -> None:
    global _settings
    _settings = None
