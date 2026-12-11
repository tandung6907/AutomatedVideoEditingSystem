"""Pydantic schemas for rolling 5-item Video Queue & Export History records."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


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
