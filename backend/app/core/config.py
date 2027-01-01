"""Environment-based application configuration."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Project root: <root>/backend/app/core/config.py -> parents[3]
PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables and optional .env file."""

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "MyMoney"
    app_env: str = "production"
    debug: bool = False

    host: str = "127.0.0.1"
    port: int = 8000

    # Optional cloud database URL (e.g. Supabase PostgreSQL). When unset, uses local SQLite.
    database_url_env: str | None = Field(default=None, validation_alias="DATABASE_URL")
    database_path: str = "data/mymoney.db"
    backup_dir: str = "backups"
    frontend_dist_dir: str = "frontend/dist"

    default_currency: str = "INR"
    default_currency_symbol: str = "₹"
    default_timezone: str = "Asia/Kolkata"

    allowed_origins: str = (
        "http://localhost:8000,http://127.0.0.1:8000,"
        "http://localhost:5173,http://127.0.0.1:5173"
    )
    session_idle_minutes: int = 30
    session_max_hours: int = 12
    remote_session_idle_minutes: int = 15
    cookie_secure: str = "auto"  # "auto" | "true" | "false"
    cookie_samesite: str = "lax"  # "lax" | "strict" | "none"
    trust_proxy_headers: bool = False
    allow_registration: bool = True

    # Optional 100% offline local voice transcription (faster-whisper)
    voice_enabled: bool = True
    whisper_model: str = "base"
    whisper_device: str = "cpu"
    whisper_compute_type: str = "int8"
    whisper_model_dir: str = "data/models"

    @field_validator("port")
    @classmethod
    def validate_port(cls, value: int) -> int:
        if not (1 <= value <= 65535):
            raise ValueError("PORT must be between 1 and 65535")
        return value

    @field_validator("cookie_secure")
    @classmethod
    def validate_cookie_secure(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in {"auto", "true", "false"}:
            raise ValueError("COOKIE_SECURE must be one of: auto, true, false")
        return normalized

    @field_validator("cookie_samesite")
    @classmethod
    def validate_cookie_samesite(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in {"lax", "strict", "none"}:
            raise ValueError("COOKIE_SAMESITE must be one of: lax, strict, none")
        return normalized

    @property
    def resolved_database_path(self) -> Path:
        raw = Path(self.database_path)
        return raw if raw.is_absolute() else (PROJECT_ROOT / raw).resolve()

    @property
    def database_url(self) -> str:
        if self.database_url_env and self.database_url_env.strip():
            raw = self.database_url_env.strip()
            if raw.startswith("postgres://"):
                return "postgresql+psycopg://" + raw.removeprefix("postgres://")
            if raw.startswith("postgresql://"):
                return "postgresql+psycopg://" + raw.removeprefix("postgresql://")
            return raw
        return f"sqlite:///{self.resolved_database_path.as_posix()}"

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def resolved_backup_dir(self) -> Path:
        raw = Path(self.backup_dir)
        return raw if raw.is_absolute() else (PROJECT_ROOT / raw).resolve()

    @property
    def resolved_frontend_dist(self) -> Path:
        raw = Path(self.frontend_dist_dir)
        return raw if raw.is_absolute() else (PROJECT_ROOT / raw).resolve()

    @property
    def resolved_whisper_model_dir(self) -> Path:
        raw = Path(self.whisper_model_dir)
        return raw if raw.is_absolute() else (PROJECT_ROOT / raw).resolve()

    @property
    def cors_origins(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.allowed_origins.split(",")
            if origin.strip() and origin.strip() != "*"
        ]

    @property
    def is_debug(self) -> bool:
        return bool(self.debug)


@lru_cache
def get_settings() -> Settings:
    """Return cached runtime settings."""
    return Settings()
