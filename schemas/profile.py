"""Pydantic schemas for reusable 5-file Editing Profiles and Style Learning requests."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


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


class CreateProfileRequest(BaseModel):
    """Request to create a new reusable 5-file Editing Profile."""

    profile_name: str = Field(min_length=2, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    display_name: str = Field(min_length=2, max_length=120)
    default_aspect_ratio: Literal["9:16", "16:9", "1:1"] = "9:16"
    description: str = ""
    base_profile: str = "sample_viral_tiktok"


class LearnStyleRequest(BaseModel):
    """Request to run One-Time Style Learning from a sample video or saved analysis."""

    profile_name: str = Field(min_length=2, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    display_name: str = Field(default="", max_length=120)
    description: str = ""
    sample_video_path: str = Field(min_length=1, max_length=500)
    overwrite: bool = False
    enable_asr: bool = True
    use_claude: bool = True


class ProfileYamlImportRequest(BaseModel):
    """Request to import an Editing Profile from YAML text."""

    yaml_content: str = Field(min_length=10)
    overwrite: bool = False
