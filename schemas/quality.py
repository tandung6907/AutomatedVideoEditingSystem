"""Pydantic schemas for Quality Control (QC) verification and reports."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from schemas.editing import EditingPlan


class QualityCheckItem(BaseModel):
    """Individual QC verification item."""

    name: str
    passed: bool
    detail: str
    metric_value: float | str | None = None
    threshold: str | None = None


class QualityReport(BaseModel):
    """Quality Control assessment for a rendered video."""

    output_path: str
    overall_passed: bool
    score: float = Field(ge=0.0, le=100.0)
    checks: list[QualityCheckItem] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    auto_fix_suggestions: list[str] = Field(default_factory=list)
    metrics: dict[str, Any] = Field(default_factory=dict)
    auto_fix_applied: list[str] = Field(default_factory=list)


class QualityInspectRequest(BaseModel):
    """Request to run 8-point Quality Control inspection on a rendered video."""

    video_path: str = Field(min_length=1, max_length=500)
    plan: EditingPlan | None = None
    preview: bool = False
    subtitle_ass_path: str | None = None
