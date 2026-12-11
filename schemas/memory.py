"""Pydantic schemas for Persistent Memory preferences."""

from __future__ import annotations

from pydantic import BaseModel, Field


class MemoryPreferenceRequest(BaseModel):
    """Request to store a persistent user editing preference rule."""

    rule_text: str = Field(min_length=3, max_length=400)
    category: str = Field(default="general", min_length=1, max_length=40)
    profile_name: str | None = Field(default=None, max_length=64)
