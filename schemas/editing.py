"""Pydantic schemas for EditingPlan generation and Rough-Cut Multi-Ratio rendering."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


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
    text_preview: str = ""
    reason: str = ""
    speech_wps: float = 0.0


class EditingPlan(BaseModel):
    """Validated plan linking an EditingProfile to a specific input video."""

    job_id: str
    input_video_path: str
    profile_name: str
    target_aspect_ratio: Literal["9:16", "16:9", "1:1"] = "9:16"
    segments: list[TimelineSegment] = Field(default_factory=list)
    bgm_mood: str = "upbeat"
    notes: str = ""
    estimated_output_duration_sec: float = 0.0
    removed_silence_sec: float = 0.0
    hook_segment_id: int | None = None
    planner_mode: Literal["claude_api", "heuristic_fallback"] = "heuristic_fallback"
    structure_summary: dict[str, Any] = Field(default_factory=dict)


class CreateEditingPlanRequest(BaseModel):
    """Request to generate an adaptive EditingPlan for an input video."""

    input_video_path: str = Field(min_length=1, max_length=500)
    profile_name: str = Field(default="sample_viral_tiktok", min_length=1, max_length=64)
    target_aspect_ratio: Literal["9:16", "16:9", "1:1"] = "9:16"
    job_id: str | None = None
    enable_asr: bool = True
    use_claude: bool = True


class RoughCutRenderRequest(BaseModel):
    """Request to render a rough-cut multi-ratio video from an EditingPlan."""

    plan: EditingPlan
    preview: bool = False
    auto_export: bool = True
    output_filename: str | None = None


class RoughCutRenderResponse(BaseModel):
    """Result of rendering a rough-cut multi-ratio video."""

    status: str
    job_id: str
    output_path: str
    exported_path: str | None = None
    aspect_ratio: str
    width: int
    height: int
    duration_sec: float
    size_bytes: int
    segments_count: int
