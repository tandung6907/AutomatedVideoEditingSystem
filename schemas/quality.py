"""Pydantic schemas for Quality Control (QC) verification and reports."""

from __future__ import annotations

from pydantic import BaseModel, Field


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
