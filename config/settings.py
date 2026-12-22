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
        populate_by_name=True,
    )

    anthropic_api_key: str = Field(default="", alias="ANTHROPIC_API_KEY")
    claude_model: str = Field(default="claude-sonnet-5-5", alias="CLAUDE_MODEL")
    claude_cli_enabled: bool = Field(default=True, alias="CLAUDE_CLI_ENABLED")
    claude_cli_bin: str = Field(default="claude", alias="CLAUDE_CLI_BIN")
    claude_cli_timeout_sec: int = Field(default=120, alias="CLAUDE_CLI_TIMEOUT_SEC")
    # Free & Optional AI Media Generation Providers
    pexels_api_key: str = Field(default="", alias="PEXELS_API_KEY")
    pixabay_api_key: str = Field(default="", alias="PIXABAY_API_KEY")
    gemini_api_key: str = Field(default="", alias="GEMINI_API_KEY")
    gemini_model: str = Field(default="gemini-2.5-flash", alias="GEMINI_MODEL")
    gemini_veo_model: str = Field(default="veo-3.1-generate-preview", alias="GEMINI_VEO_MODEL")
    hf_api_token: str = Field(default="", alias="HF_API_TOKEN")
    hf_image_model: str = Field(default="black-forest-labs/FLUX.1-schnell", alias="HF_IMAGE_MODEL")
    pollinations_enabled: bool = Field(default=True, alias="POLLINATIONS_ENABLED")
    tts_enabled: bool = Field(default=True, alias="TTS_ENABLED")
    tts_voice_vi: str = Field(default="vi-VN-HoaiMyNeural", alias="TTS_VOICE_VI")
    tts_voice_en: str = Field(default="en-US-AriaNeural", alias="TTS_VOICE_EN")
    ai_media_network_enabled: bool = Field(default=True, alias="AI_MEDIA_NETWORK_ENABLED")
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
    max_upload_size_mb: int = Field(default=1024, alias="MAX_UPLOAD_SIZE_MB")
    max_video_duration_sec: int = Field(default=1800, alias="MAX_VIDEO_DURATION_SEC")
    auth_rate_limit_per_minute: int = Field(default=60, alias="AUTH_RATE_LIMIT_PER_MINUTE")
    default_register_role: str = Field(default="viewer", alias="DEFAULT_REGISTER_ROLE")
    local_mode: bool = Field(default=False, alias="LOCAL_MODE")
    protect_web_source: bool = Field(default=True, alias="PROTECT_WEB_SOURCE")

    # Real Email Verification & Notifications
    require_email_verification: bool = Field(default=False, alias="REQUIRE_EMAIL_VERIFICATION")
    email_check_mx: bool = Field(default=False, alias="EMAIL_CHECK_MX")
    email_provider: str = Field(default="log", alias="EMAIL_PROVIDER")
    smtp_host: str = Field(default="", alias="SMTP_HOST")
    smtp_port: int = Field(default=587, alias="SMTP_PORT")
    smtp_username: str = Field(default="", alias="SMTP_USERNAME")
    smtp_password: str = Field(default="", alias="SMTP_PASSWORD")
    smtp_from_email: str = Field(default="no-reply@framemint.app", alias="SMTP_FROM_EMAIL")
    smtp_use_tls: bool = Field(default=True, alias="SMTP_USE_TLS")
    resend_api_key: str = Field(default="", alias="RESEND_API_KEY")
    public_base_url: str = Field(default="http://127.0.0.1:8000", alias="PUBLIC_BASE_URL")

    # Distributed Queue, Object Storage, Quotas & Observability
    queue_backend: str = Field(default="local", alias="QUEUE_BACKEND")
    redis_url: str = Field(default="", alias="REDIS_URL")
    max_concurrent_jobs_per_user: int = Field(default=2, alias="MAX_CONCURRENT_JOBS_PER_USER")
    storage_backend: str = Field(default="local", alias="STORAGE_BACKEND")
    s3_endpoint_url: str = Field(default="", alias="S3_ENDPOINT_URL")
    s3_bucket: str = Field(default="", alias="S3_BUCKET")
    s3_access_key_id: str = Field(default="", alias="S3_ACCESS_KEY_ID")
    s3_secret_access_key: str = Field(default="", alias="S3_SECRET_ACCESS_KEY")
    s3_region: str = Field(default="auto", alias="S3_REGION")
    media_retention_days: int = Field(default=14, alias="MEDIA_RETENTION_DAYS")
    quota_daily_jobs: int = Field(default=20, alias="QUOTA_DAILY_JOBS")
    quota_monthly_minutes: float = Field(default=120.0, alias="QUOTA_MONTHLY_MINUTES")
    cors_origins: str = Field(default="*", alias="CORS_ORIGINS")
    log_format: str = Field(default="text", alias="LOG_FORMAT")
    sentry_dsn: str = Field(default="", alias="SENTRY_DSN")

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
