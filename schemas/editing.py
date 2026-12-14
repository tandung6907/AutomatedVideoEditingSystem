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


class FullRenderRequest(BaseModel):
    """Request to run the full multi-layer FFmpeg render pipeline + QC + Auto-Export."""

    plan: EditingPlan
    preview: bool = False
    auto_export: bool = True
    output_filename: str | None = None
    enable_subtitles: bool = True
    enable_audio_mix: bool = True
    enable_color_grading: bool = True
    enable_transitions: bool = True
    enable_broll: bool = True
    auto_repair: bool = True


class FullRenderResponse(BaseModel):
    """Result of full multi-layer video render + Quality Control + optional Auto-Export."""

    status: str
    job_id: str
    output_path: str
    exported_path: str | None = None
    qc_report_path: str | None = None
    subtitle_ass_path: str | None = None
    aspect_ratio: str
    width: int
    height: int
    fps: float
    duration_sec: float
    size_bytes: int
    segments_count: int
    encoder_used: str
    is_gpu: bool = False
    broll_count: int = 0
    bgm_used: str | None = None
    qc_passed: bool = True
    qc_score: float = 100.0
    qc_report: dict[str, Any] = Field(default_factory=dict)
    auto_fix_applied: list[str] = Field(default_factory=list)


class OneClickEditRequest(BaseModel):
    """Request to execute Analyze -> Plan -> Full Render -> QC -> Auto-Export in one step."""

    input_video_path: str = Field(min_length=1, max_length=500)
    profile_name: str = Field(default="sample_viral_tiktok", min_length=1, max_length=64)
    target_aspect_ratio: Literal["9:16", "16:9", "1:1"] = "9:16"
    preview: bool = False
    auto_export: bool = True
    enable_asr: bool = True
    use_claude: bool = True
    auto_repair: bool = True


class OneClickEditResponse(BaseModel):
    """Complete result of a One-Click Edit workflow."""

    status: str
    job_id: str
    plan: EditingPlan
    render: FullRenderResponse
