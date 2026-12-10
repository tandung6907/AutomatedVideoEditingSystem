"""Pydantic v2 data contracts for profiles, editing plans, QC, and API payloads."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, EmailStr, Field


class VisualStyle(BaseModel):
    """Extracted visual characteristics of a video."""

    dominant_colors: list[str] = Field(default_factory=list)
    avg_brightness: float = 0.0
    avg_contrast: float = 1.0
    avg_saturation: float = 1.0
    zoom_events_per_min: float = 0.0
    camera_motion_level: Literal["static", "subtle", "dynamic"] = "subtle"
    aspect_ratio: str = "9:16"


class EditingPacing(BaseModel):
    """Reusable pacing and cut frequency parameters."""

    cuts_per_minute_target: float = 24.0
    avg_shot_duration_sec: float = 2.5
    min_shot_duration_sec: float = 0.8
    max_shot_duration_sec: float = 5.0
    remove_silence: bool = True
    silence_threshold_db: float = -38.0
    silence_min_duration_ms: int = 300
    silence_padding_ms: int = 90


class SubtitleRules(BaseModel):
    """Subtitle styling and timing rules."""

    font_family: str = "Montserrat-Bold"
    font_size_px_1080w: int = 64
    primary_color: str = "#FFFFFF"
    highlight_color: str = "#FFD400"
    outline_color: str = "#111111"
    outline_width_px: int = 4
    background_box: bool = False
    position: str = "lower_center_safe"
    margin_bottom_ratio: float = 0.18
    animation: str = "pop_in_word_highlight"
    max_words_per_line: int = 4
    max_lines: int = 2
    highlight_keywords: bool = True
    reading_speed_wps_target: float = 3.5


class TransitionRules(BaseModel):
    """Transition selection and camera movement rules."""

    primary_cut_style: str = "hard_cut"
    allowed_transitions: list[dict[str, Any]] = Field(default_factory=list)
    camera_movement: dict[str, Any] = Field(default_factory=dict)
    cut_on_beat: bool = True


class ColorGradingRules(BaseModel):
    """Color grading parameters applied during render."""

    style_label: str = "clean_modern"
    brightness: float = 0.0
    contrast: float = 1.0
    saturation: float = 1.0
    gamma: float = 1.0
    temperature_shift: float = 0.0
    sharpen_amount: float = 0.0
    lut_file: str | None = None


class AudioRules(BaseModel):
    """Audio mixing, ducking, and SFX rules."""

    target_voice_lufs: float = -14.0
    bgm_enabled: bool = True
    bgm_mood_tags: list[str] = Field(default_factory=list)
    bgm_base_volume_db: float = -18.0
    ducking: dict[str, Any] = Field(default_factory=dict)
    fade_in_ms: int = 300
    fade_out_ms: int = 500
    sfx_triggers: dict[str, str] = Field(default_factory=dict)
    sync_cuts_to_beat: bool = True


class EditingProfile(BaseModel):
    """Complete 5-part reusable Editing Profile."""

    profile_name: str
    display_name: str
    version: str = "1.0.0"
    description: str = ""
    learned_from_sample_rules_only: bool = True
    default_aspect_ratio: str = "9:16"
    supported_aspect_ratios: list[str] = Field(default_factory=lambda: ["9:16", "16:9", "1:1"])
    pacing: EditingPacing = Field(default_factory=EditingPacing)
    structure: dict[str, Any] = Field(default_factory=dict)
    broll_rules: dict[str, Any] = Field(default_factory=dict)
    retention_rules: list[str] = Field(default_factory=list)
    subtitle_rules: SubtitleRules = Field(default_factory=SubtitleRules)
    transition_rules: TransitionRules = Field(default_factory=TransitionRules)
    color_grading: ColorGradingRules = Field(default_factory=ColorGradingRules)
    audio_rules: AudioRules = Field(default_factory=AudioRules)


class TimelineSegment(BaseModel):
    """Single planned segment in an EditingPlan."""

    segment_id: int
    role: Literal["hook", "main", "broll", "ending"] = "main"
    start_sec: float = Field(ge=0.0)
    end_sec: float = Field(gt=0.0)
    zoom_scale: float = Field(default=1.0, ge=1.0, le=2.5)
    transition_in: str = "hard_cut"
    broll_query: str | None = None
    highlight_words: list[str] = Field(default_factory=list)


class EditingPlan(BaseModel):
    """Validated plan linking an EditingProfile to a specific input video."""

    job_id: str
    input_video_path: str
    profile_name: str
    target_aspect_ratio: Literal["9:16", "16:9", "1:1"] = "9:16"
    segments: list[TimelineSegment] = Field(default_factory=list)
    bgm_mood: str = "upbeat"
    notes: str = ""


class QualityCheckItem(BaseModel):
    """Individual QC verification item."""

    name: str
    passed: bool
    detail: str


class QualityReport(BaseModel):
    """Quality Control assessment for a rendered video."""

    output_path: str
    overall_passed: bool
    score: float = Field(ge=0.0, le=100.0)
    checks: list[QualityCheckItem] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    auto_fix_suggestions: list[str] = Field(default_factory=list)


class PingRequest(BaseModel):
    """Bidirectional FE <-> BE test request."""

    message: str = Field(min_length=1, max_length=500)
    client_time: str | None = None


class PingResponse(BaseModel):
    """Bidirectional FE <-> BE test response."""

    backend_status: str = "connected"
    echo: str
    reply: str
    client_time: str | None = None
    received_at: datetime


class ExportConfigRequest(BaseModel):
    """Request to configure the local computer auto-export directory."""

    export_dir: str = Field(min_length=1)
    create_if_missing: bool = True


class ExportConfigResponse(BaseModel):
    """Status of the configured local auto-export directory."""

    export_dir: str
    exists: bool
    writable: bool
    source: Literal["runtime_config", "env", "default_output"]


class ExportTestResponse(BaseModel):
    """Result of writing a verification artifact to the local export folder."""

    status: str
    saved_path: str
    export_dir: str
    filename: str
    size_bytes: int


class HealthResponse(BaseModel):
    """Backend health check payload for the Web Dashboard."""

    status: str
    service: str
    python_version: str
    platform: str
    server_time: datetime
    workspace_dir: str
    auto_export_dir: str
    profiles_count: int
    database_backend: str = "sqlite"


class CreateProfileRequest(BaseModel):
    """Request to create a new reusable 5-file Editing Profile."""

    profile_name: str = Field(min_length=2, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    display_name: str = Field(min_length=2, max_length=120)
    default_aspect_ratio: Literal["9:16", "16:9", "1:1"] = "9:16"
    description: str = ""
    base_profile: str = "sample_viral_tiktok"


class RegisterRequest(BaseModel):
    """User registration payload (default role is always 'viewer')."""

    username: str = Field(min_length=3, max_length=50, pattern=r"^[a-zA-Z0-9_.-]+$")
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=6, max_length=72)


class LoginRequest(BaseModel):
    """Login payload accepting username or email."""

    identifier: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=1, max_length=72)


class UserPublic(BaseModel):
    """Safe user representation exposed to clients (never contains password_hash)."""

    id: int
    username: str
    email: str
    full_name: str
    role: Literal["viewer", "editor", "admin"]
    is_active: bool
    permissions: list[str] = Field(default_factory=list)
    created_at: datetime
    last_login_at: datetime | None = None


class AuthTokenResponse(BaseModel):
    """JWT access token response paired with the authenticated user."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserPublic


class UpdateUserRoleRequest(BaseModel):
    """Admin request to update a user's RBAC role."""

    role: Literal["viewer", "editor", "admin"]


class UpdateUserStatusRequest(BaseModel):
    """Admin request to activate or deactivate a user account."""

    is_active: bool


class EditingVideoCreateRequest(BaseModel):
    """Request to register a video in the rolling 5-item editing queue."""

    title: str = Field(min_length=1, max_length=160)
    source_path: str = Field(min_length=1, max_length=500)
    profile_name: str = Field(default="sample_viral_tiktok", min_length=1, max_length=64)
    aspect_ratio: Literal["9:16", "16:9", "1:1"] = "9:16"
    status: Literal["queued", "analyzing", "editing", "rendering", "paused", "failed"] = "editing"
    progress_percent: int = Field(default=0, ge=0, le=100)
    notes: str = ""


class ExportedVideoCreateRequest(BaseModel):
    """Request to record a finished video in the rolling 5-item export history."""

    title: str = Field(min_length=1, max_length=160)
    output_path: str = Field(min_length=1, max_length=500)
    filename: str = Field(default="", max_length=255)
    profile_name: str = Field(default="sample_viral_tiktok", min_length=1, max_length=64)
    aspect_ratio: Literal["9:16", "16:9", "1:1"] = "9:16"
    size_bytes: int = Field(default=0, ge=0)
    duration_sec: float = Field(default=0.0, ge=0.0)
    qc_passed: bool = True
    qc_score: float = Field(default=100.0, ge=0.0, le=100.0)
