"""Application settings and directory path resolution."""

from __future__ import annotations

import logging
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Central configuration loaded from environment variables and .env."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    anthropic_api_key: str = Field(default="", alias="ANTHROPIC_API_KEY")
    claude_model: str = Field(default="claude-sonnet-4-20250514", alias="CLAUDE_MODEL")
    whisper_model: str = Field(default="base", alias="WHISPER_MODEL")
    whisper_device: str = Field(default="auto", alias="WHISPER_DEVICE")
    use_gpu: str = Field(default="auto", alias="USE_GPU")
    ffmpeg_bin: str = Field(default="ffmpeg", alias="FFMPEG_BIN")
    ffprobe_bin: str = Field(default="ffprobe", alias="FFPROBE_BIN")
    default_aspect_ratio: str = Field(default="9:16", alias="DEFAULT_ASPECT_RATIO")
    auto_export_dir: str = Field(default="", alias="AUTO_EXPORT_DIR")

    api_host: str = Field(default="127.0.0.1", alias="API_HOST")
    api_port: int = Field(default=8000, alias="API_PORT")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    # Database, JWT & RBAC Auth
    database_url: str = Field(default="", alias="DATABASE_URL")
    jwt_secret_key: str = Field(
        default="video-ai-editor-dev-jwt-secret-change-in-production-2026",
        alias="JWT_SECRET_KEY",
    )
    jwt_algorithm: str = Field(default="HS256", alias="JWT_ALGORITHM")
    jwt_expire_minutes: int = Field(default=120, alias="JWT_EXPIRE_MINUTES")
    default_admin_username: str = Field(default="admin", alias="DEFAULT_ADMIN_USERNAME")
    default_admin_email: str = Field(default="admin@local.dev", alias="DEFAULT_ADMIN_EMAIL")
    default_admin_password: str = Field(default="Admin@123", alias="DEFAULT_ADMIN_PASSWORD")

    # Multi-user safety & cloud deployment limits
    max_upload_size_mb: int = Field(default=100, alias="MAX_UPLOAD_SIZE_MB")
    auth_rate_limit_per_minute: int = Field(default=60, alias="AUTH_RATE_LIMIT_PER_MINUTE")
    default_register_role: str = Field(default="viewer", alias="DEFAULT_REGISTER_ROLE")

    @property
    def base_dir(self) -> Path:
        return BASE_DIR

    @property
    def data_dir(self) -> Path:
        return BASE_DIR / "data"

    @property
    def resolved_database_url(self) -> str:
        """Return configured DATABASE_URL or default local SQLite path."""
        if self.database_url.strip():
            return self.database_url.strip()
        return f"sqlite:///{(self.data_dir / 'app.db').as_posix()}"

    @property
    def profiles_dir(self) -> Path:
        return BASE_DIR / "profiles"

    @property
    def input_dir(self) -> Path:
        return BASE_DIR / "input"

    @property
    def output_dir(self) -> Path:
        return BASE_DIR / "output"

    @property
    def assets_dir(self) -> Path:
        return BASE_DIR / "assets"

    @property
    def memory_dir(self) -> Path:
        return BASE_DIR / "memory"

    @property
    def templates_dir(self) -> Path:
        return BASE_DIR / "templates"

    @property
    def frontend_dir(self) -> Path:
        return BASE_DIR / "frontend"

    @property
    def runtime_config_path(self) -> Path:
        return BASE_DIR / "config" / "runtime_config.json"

    def default_export_dir(self) -> Path:
        """Return configured .env AUTO_EXPORT_DIR or fall back to local output/."""
        if self.auto_export_dir.strip():
            return Path(self.auto_export_dir.strip()).expanduser()
        return self.output_dir


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance and configure root logging."""
    settings = Settings()
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    return settings
