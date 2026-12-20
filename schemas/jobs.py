"""Pydantic schemas for Batch Processing, Checkpoint/Resume Jobs, and Progress Tracking."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

JobStageName = Literal["analyze", "plan", "render", "qc", "export"]


class JobCheckpoint(BaseModel):
    """Persistent checkpoint state for a resumable single-video editing job."""

    job_id: str
    input_video_path: str
    profile_name: str
    target_aspect_ratio: Literal["9:16", "16:9", "1:1"] = "9:16"
    status: Literal["pending", "running", "completed", "failed", "cancelled"] = "pending"
    progress_percent: int = Field(default=0, ge=0, le=100)
    current_stage: JobStageName | None = None
    completed_stages: list[JobStageName] = Field(default_factory=list)
    failed_stage: JobStageName | None = None
    error_message: str | None = None
    analysis_path: str | None = None
    plan_path: str | None = None
    rendered_path: str | None = None
    subtitle_ass_path: str | None = None
    exported_path: str | None = None
    qc_report_path: str | None = None
    qc_passed: bool | None = None
    qc_score: float | None = None
    preview: bool = False
    auto_export: bool = True
    stage_timings_sec: dict[str, float] = Field(default_factory=dict)
    metrics: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime


class BatchRunRequest(BaseModel):
    """Request to run a resumable batch job across all videos in a user's input folder."""

    profile_name: str = Field(default="sample_viral_tiktok", min_length=1, max_length=64)
    target_aspect_ratio: Literal["9:16", "16:9", "1:1"] = "9:16"
    preview: bool = False
    auto_export: bool = True
    enable_asr: bool = True
    use_claude: bool = True
    auto_repair: bool = True


class BatchRunResponse(BaseModel):
    """Summary of a multi-video batch execution."""

    status: str
    total_videos: int
    succeeded: int
    failed: int
    jobs: list[JobCheckpoint] = Field(default_factory=list)


class JobListResponse(BaseModel):
    """List of saved job checkpoints."""

    count: int
    jobs: list[JobCheckpoint] = Field(default_factory=list)
