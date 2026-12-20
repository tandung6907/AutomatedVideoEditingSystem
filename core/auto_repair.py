"""Safe Auto-Repair Loop (Day 8): Safely retries render on fixable QC issues up to max_attempts."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from core.quality_control import QualityControlEngine
from core.video_editor import FullRenderArtifact, RenderOverrides, VideoEditor
from schemas.analysis import VideoAnalysisResult
from schemas.editing import EditingPlan
from schemas.profile import EditingProfile
from schemas.quality import QualityReport

logger = logging.getLogger(__name__)


@dataclass
class AutoRepairOutcome:
    """Result of executing render + QC with optional Safe Auto-Fix retries."""

    rendered_artifact: FullRenderArtifact
    quality_report: QualityReport
    attempts: int = 1
    applied_fixes: list[str] = field(default_factory=list)
    overrides_used: RenderOverrides = field(default_factory=RenderOverrides)
    stopped_reason: str = "passed"


class AutoRepairRunner:
    """Runs render_full + 8-point QC and applies bounded safe auto-fixes (max 2 retries)."""

    def __init__(
        self,
        video_editor: VideoEditor,
        qc_engine: QualityControlEngine,
        *,
        max_attempts: int = 2,
    ) -> None:
        self.video_editor = video_editor
        self.qc_engine = qc_engine
        self.max_attempts = max(0, int(max_attempts))

    @staticmethod
    def _derive_safe_fixes(
        report: QualityReport,
        overrides: RenderOverrides,
        profile: EditingProfile,
    ) -> tuple[RenderOverrides, list[str]]:
        """Inspect failing QC checks and produce next RenderOverrides without modifying original inputs."""
        failed_map = {c.name: c for c in report.checks if not c.passed}
        next_opts = RenderOverrides(
            font_scale=overrides.font_scale,
            max_words_per_line=overrides.max_words_per_line,
            bgm_gain_adjust_db=overrides.bgm_gain_adjust_db,
            enable_limiter=overrides.enable_limiter,
            subtitle_offset_sec=overrides.subtitle_offset_sec,
            enable_subtitles=overrides.enable_subtitles,
            enable_audio_mix=overrides.enable_audio_mix,
            enable_color_grading=overrides.enable_color_grading,
            enable_transitions=overrides.enable_transitions,
            enable_broll=overrides.enable_broll,
        )
        notes: list[str] = []

        if "subtitle_presence_format" in failed_map:
            next_opts.font_scale = round(max(0.55, overrides.font_scale * 0.90), 3)
            cur_words = overrides.max_words_per_line or profile.subtitle_rules.max_words_per_line
            next_opts.max_words_per_line = max(2, int(cur_words) - 1)
            notes.append(
                f"Giảm font_scale xuống {next_opts.font_scale} và siết max_words_per_line={next_opts.max_words_per_line}"
            )

        if "audio_loudness_clipping" in failed_map:
            next_opts.bgm_gain_adjust_db = round(overrides.bgm_gain_adjust_db - 3.0, 2)
            next_opts.enable_limiter = True
            notes.append(
                f"Giảm bgm_gain_adjust_db={next_opts.bgm_gain_adjust_db} dB và bật alimiter"
            )

        if "voice_subtitle_sync" in failed_map:
            drift_sec = float(report.metrics.get("sync_drift_sec", 0.0) or 0.0)
            if abs(drift_sec) > 0.02:
                next_opts.subtitle_offset_sec = round(overrides.subtitle_offset_sec - drift_sec, 4)
                notes.append(
                    f"Hiệu chỉnh subtitle_offset_sec={next_opts.subtitle_offset_sec:+.3f}s"
                )

        return next_opts, notes

    def run_with_repair(
        self,
        plan: EditingPlan,
        profile: EditingProfile,
        output_path: Path,
        *,
        analysis: VideoAnalysisResult | dict[str, Any] | None = None,
        preview: bool = False,
        initial_overrides: RenderOverrides | None = None,
        bgm_path: Path | None = None,
        keep_subtitle_file: bool = True,
    ) -> AutoRepairOutcome:
        """Render, inspect with QC, and safely retry up to `max_attempts` when fixable issues occur."""
        overrides = initial_overrides or RenderOverrides()
        applied_fixes: list[str] = []
        total_runs = 1 + self.max_attempts

        last_artifact: FullRenderArtifact | None = None
        last_report: QualityReport | None = None
        stopped_reason = "max_attempts_reached"
        runs_executed = 0

        for attempt in range(1, total_runs + 1):
            runs_executed = attempt
            try:
                artifact = self.video_editor.render_full(
                    plan=plan,
                    profile=profile,
                    output_path=output_path,
                    analysis=analysis,
                    preview=preview,
                    overrides=overrides,
                    bgm_path=bgm_path,
                    keep_subtitle_file=keep_subtitle_file,
                )
            except (FileNotFoundError, RuntimeError) as exc:
                msg = str(exc).lower()
                if isinstance(exc, FileNotFoundError) or "ffmpeg" in msg or "not found" in msg:
                    logger.error("Fatal environment error during render: %s", exc)
                    raise
                raise

            report = self.qc_engine.inspect(
                artifact.output_path,
                plan=plan,
                preview=preview,
                subtitle_ass_path=artifact.subtitle_ass_path,
                expected_words=artifact.remapped_words,
                subtitle_rules=profile.subtitle_rules,
                expected_duration_sec=artifact.expected_duration_sec,
                require_subtitles=bool(overrides.enable_subtitles and artifact.remapped_words),
            )
            last_artifact = artifact
            last_report = report

            if report.overall_passed:
                stopped_reason = "passed"
                break

            if attempt >= total_runs:
                stopped_reason = "max_attempts_reached"
                break

            next_overrides, fix_notes = self._derive_safe_fixes(report, overrides, profile)
            if not fix_notes:
                stopped_reason = "no_safe_fix_available"
                break

            logger.info("Safe Auto-Fix attempt %d/%d: %s", attempt, self.max_attempts, "; ".join(fix_notes))
            applied_fixes.extend(fix_notes)
            overrides = next_overrides

        assert last_artifact is not None and last_report is not None
        last_report = last_report.model_copy(update={"auto_fix_applied": applied_fixes})
        return AutoRepairOutcome(
            rendered_artifact=last_artifact,
            quality_report=last_report,
            attempts=runs_executed,
            applied_fixes=applied_fixes,
            overrides_used=overrides,
            stopped_reason=stopped_reason,
        )
