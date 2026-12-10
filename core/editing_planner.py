"""Editing Planner (Phase 5): Generates adaptive Pydantic EditingPlans via Claude API."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Literal

from core.schemas import EditingPlan, EditingProfile

logger = logging.getLogger(__name__)


class EditingPlanner:
    """Creates content-aware EditingPlan objects guided by a saved EditingProfile."""

    def create_plan(
        self,
        job_id: str,
        input_video_path: Path,
        profile: EditingProfile,
        input_analysis: dict[str, Any],
        target_aspect_ratio: Literal["9:16", "16:9", "1:1"] = "9:16",
    ) -> EditingPlan:
        """Build a validated EditingPlan for an input video (Phase 5 implementation)."""
        logger.info(
            "Creating EditingPlan job_id=%s profile=%s ratio=%s",
            job_id,
            profile.profile_name,
            target_aspect_ratio,
        )
        raise NotImplementedError("Phase 5: Connect ClaudeClient to generate adaptive EditingPlan.")
