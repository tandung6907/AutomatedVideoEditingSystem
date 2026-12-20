"""Batch Processor & Checkpoint/Resume Job Manager (Day 7)."""

from __future__ import annotations

import logging
import os
import time
import uuid
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal, TypeVar

from config.settings import Settings, get_settings
from core.auto_repair import AutoRepairRunner
from core.editing_planner import EditingPlanner
from core.export_manager import ExportManager
from core.quality_control import QualityControlEngine
from core.style_learner import load_profile
from core.video_analyzer import VideoAnalyzer
from core.video_editor import RenderOverrides, VideoEditor
from schemas.analysis import VideoAnalysisResult
from schemas.editing import EditingPlan
from schemas.jobs import BatchRunResponse, JobCheckpoint, JobStageName
from schemas.quality import QualityReport

logger = logging.getLogger(__name__)

JOB_STAGES: tuple[JobStageName, ...] = ("analyze", "plan", "render", "qc", "export")
VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm", ".avi"}

_T = TypeVar("_T")


def _retry_on_windows_lock(op: Callable[[], _T], attempts: int = 20, delay_sec: float = 0.05) -> _T:
    """Retry a file operation that races with a concurrent reader/writer.

    On Windows, `os.replace` onto a file another thread has open (and opening a file while it
    is being replaced) raises PermissionError. The window is a few milliseconds, so a short
    retry loop (~1s total) is enough. Other platforms never hit this and run `op` once.
    """
    for attempt in range(attempts):
        try:
            return op()
        except PermissionError:
            if attempt == attempts - 1:
                raise
            time.sleep(delay_sec)
    raise AssertionError("unreachable")


class JobManager:
    """Coordinates resumable single-video and batch editing jobs with disk checkpoints."""

    def __init__(
        self,
        *,
        jobs_dir: Path,
        output_dir: Path,
        profiles_dir: Path,
        settings: Settings | None = None,
        export_manager: ExportManager | None = None,
        video_analyzer: VideoAnalyzer | None = None,
        editing_planner: EditingPlanner | None = None,
        video_editor: VideoEditor | None = None,
        qc_engine: QualityControlEngine | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.jobs_dir = Path(jobs_dir)
        self.output_dir = Path(output_dir)
        self.profiles_dir = Path(profiles_dir)
        self.jobs_dir.mkdir(parents=True, exist_ok=True)
        self.output_dir.mkdir(parents=True, exist_ok=True)

        self.export_manager = export_manager or ExportManager(settings=self.settings)
        self.video_analyzer = video_analyzer or VideoAnalyzer(settings=self.settings)
        self.editing_planner = editing_planner or EditingPlanner(settings=self.settings)
        self.video_editor = video_editor or VideoEditor(settings=self.settings)
        self.qc_engine = qc_engine or QualityControlEngine(settings=self.settings, analyzer=self.video_analyzer)

    def _checkpoint_path(self, job_id: str) -> Path:
        safe_id = Path(job_id).name
        return self.jobs_dir / f"{safe_id}.json"

    def save_checkpoint(self, checkpoint: JobCheckpoint) -> Path:
        updated = checkpoint.model_copy(update={"updated_at": datetime.now(timezone.utc)})
        dest = self._checkpoint_path(updated.job_id)
        dest.parent.mkdir(parents=True, exist_ok=True)
        # Unique temp name so two threads saving the same job never share a temp file.
        tmp = dest.with_name(f".{dest.name}.{uuid.uuid4().hex[:8]}.tmp")
        tmp.write_text(updated.model_dump_json(indent=2), encoding="utf-8")
        try:
            _retry_on_windows_lock(lambda: os.replace(tmp, dest))
        finally:
            tmp.unlink(missing_ok=True)
        return dest

    def load_job(self, job_id: str) -> JobCheckpoint:
        path = self._checkpoint_path(job_id)
        if not path.is_file():
            raise FileNotFoundError(f"Không tìm thấy job checkpoint: {job_id}")
        raw = _retry_on_windows_lock(lambda: path.read_text(encoding="utf-8"))
        return JobCheckpoint.model_validate_json(raw)

    def list_jobs(self, limit: int = 50) -> list[JobCheckpoint]:
        if not self.jobs_dir.is_dir():
            return []
        items: list[JobCheckpoint] = []
        for entry in self.jobs_dir.iterdir():
            if not entry.is_file() or entry.name.startswith(".") or entry.suffix != ".json":
                continue
            try:
                raw = _retry_on_windows_lock(lambda: entry.read_text(encoding="utf-8"))
                items.append(JobCheckpoint.model_validate_json(raw))
            except Exception as exc:
                logger.warning("Skipping corrupt job checkpoint %s: %s", entry.name, exc)
        items.sort(key=lambda j: j.updated_at, reverse=True)
        return items[:limit]

    @staticmethod
    def scan_input_videos(input_dir: Path) -> list[Path]:
        if not input_dir.is_dir():
            return []
        return sorted(
            [
                p
                for p in input_dir.iterdir()
                if p.is_file() and not p.name.startswith(".") and p.suffix.lower() in VIDEO_EXTENSIONS
            ],
            key=lambda p: p.name.lower(),
        )

    def create_job(
        self,
        *,
        input_video_path: Path,
        profile_name: str,
        target_aspect_ratio: Literal["9:16", "16:9", "1:1"] = "9:16",
        preview: bool = False,
        auto_export: bool = True,
        job_id: str | None = None,
    ) -> JobCheckpoint:
        now = datetime.now(timezone.utc)
        jid = (job_id or "").strip() or f"job_{uuid.uuid4().hex[:10]}"
        cp = JobCheckpoint(
            job_id=jid,
            input_video_path=str(Path(input_video_path)),
            profile_name=profile_name,
            target_aspect_ratio=target_aspect_ratio,
            status="pending",
            preview=preview,
            auto_export=auto_export,
            created_at=now,
            updated_at=now,
        )
        self.save_checkpoint(cp)
        return cp

    def _artifact_exists_for_stage(self, cp: JobCheckpoint, stage: JobStageName) -> bool:
        mapping = {
            "analyze": cp.analysis_path,
            "plan": cp.plan_path,
            "render": cp.rendered_path,
            "qc": cp.qc_report_path,
            "export": cp.exported_path,
        }
        target = mapping.get(stage)
        return bool(target and Path(target).is_file())

    def _load_profile(self, profile_name: str):
        if (self.profiles_dir / profile_name / "profile.json").is_file():
            return load_profile(self.profiles_dir, profile_name)
        return load_profile(self.settings.profiles_dir, profile_name)

    def cancel_job(self, job_id: str, reason: str = "Người dùng đã hủy tác vụ.") -> JobCheckpoint:
        """Mark a pending or running job as cancelled so worker stops at the next checkpoint."""
        cp = self.load_job(job_id)
        if cp.status in ("completed", "failed", "cancelled"):
            return cp
        cp = cp.model_copy(
            update={
                "status": "cancelled",
                "current_stage": None,
                "error_message": reason,
            }
        )
        self.save_checkpoint(cp)
        return cp

    def _is_cancelled(self, job_id: str) -> bool:
        try:
            return self.load_job(job_id).status == "cancelled"
        except FileNotFoundError:
            return False

    def run_job(
        self,
        job_id: str,
        *,
        enable_asr: bool = True,
        use_claude: bool = True,
        auto_repair: bool = True,
        stop_after_stage: JobStageName | None = None,
        raise_on_error: bool = True,
    ) -> JobCheckpoint:
        """Run or resume a job stage-by-stage, skipping already-completed stages."""
        import time

        cp = self.load_job(job_id)
        if cp.status == "cancelled":
            return cp
        cp = cp.model_copy(
            update={
                "status": "running",
                "progress_percent": max(5, cp.progress_percent),
                "failed_stage": None,
                "error_message": None,
            }
        )
        self.save_checkpoint(cp)

        artifacts_dir = self.jobs_dir / f"{cp.job_id}_artifacts"
        artifacts_dir.mkdir(parents=True, exist_ok=True)

        input_path = Path(cp.input_video_path)
        profile = self._load_profile(cp.profile_name)

        analysis_obj: VideoAnalysisResult | None = None
        plan_obj: EditingPlan | None = None
        qc_obj: QualityReport | None = None
        remapped_words: list[dict[str, Any]] = []
        expected_dur: float | None = None
        timings: dict[str, float] = dict(cp.stage_timings_sec or {})

        try:
            # Stage 1: Analyze
            if self._is_cancelled(job_id):
                return self.load_job(job_id)
            if "analyze" in cp.completed_stages and self._artifact_exists_for_stage(cp, "analyze"):
                analysis_obj = VideoAnalysisResult.model_validate_json(
                    Path(cp.analysis_path).read_text(encoding="utf-8")
                )
            else:
                cp = cp.model_copy(update={"current_stage": "analyze", "progress_percent": 15})
                self.save_checkpoint(cp)
                t0 = time.perf_counter()
                analysis_obj = self.video_analyzer.analyze(input_path, enable_asr=enable_asr)
                timings["analyze"] = round(time.perf_counter() - t0, 3)
                analysis_file = artifacts_dir / "analysis.json"
                analysis_file.write_text(analysis_obj.model_dump_json(indent=2), encoding="utf-8")
                completed = list(dict.fromkeys([*cp.completed_stages, "analyze"]))
                cp = cp.model_copy(
                    update={
                        "analysis_path": str(analysis_file),
                        "completed_stages": completed,
                        "progress_percent": 25,
                        "stage_timings_sec": dict(timings),
                    }
                )
                self.save_checkpoint(cp)
            if stop_after_stage == "analyze":
                cp = cp.model_copy(update={"status": "pending", "current_stage": None})
                self.save_checkpoint(cp)
                return cp

            # Stage 2: Plan
            if self._is_cancelled(job_id):
                return self.load_job(job_id)
            if "plan" in cp.completed_stages and self._artifact_exists_for_stage(cp, "plan"):
                plan_obj = EditingPlan.model_validate_json(Path(cp.plan_path).read_text(encoding="utf-8"))
            else:
                cp = cp.model_copy(update={"current_stage": "plan", "progress_percent": 35})
                self.save_checkpoint(cp)
                assert analysis_obj is not None
                t0 = time.perf_counter()
                plan_obj = self.editing_planner.create_plan(
                    job_id=cp.job_id,
                    input_video_path=input_path,
                    profile=profile,
                    input_analysis=analysis_obj,
                    target_aspect_ratio=cp.target_aspect_ratio,
                    use_claude=use_claude,
                )
                timings["plan"] = round(time.perf_counter() - t0, 3)
                plan_file = artifacts_dir / "plan.json"
                plan_file.write_text(plan_obj.model_dump_json(indent=2), encoding="utf-8")
                completed = list(dict.fromkeys([*cp.completed_stages, "plan"]))
                cp = cp.model_copy(
                    update={
                        "plan_path": str(plan_file),
                        "completed_stages": completed,
                        "progress_percent": 45,
                        "stage_timings_sec": dict(timings),
                    }
                )
                self.save_checkpoint(cp)
            if stop_after_stage == "plan":
                cp = cp.model_copy(update={"status": "pending", "current_stage": None})
                self.save_checkpoint(cp)
                return cp

            # Stage 3 + Stage 4: Render & QC (with optional Safe Auto-Repair)
            if self._is_cancelled(job_id):
                return self.load_job(job_id)
            assert plan_obj is not None
            render_done = "render" in cp.completed_stages and self._artifact_exists_for_stage(cp, "render")
            qc_done = "qc" in cp.completed_stages and self._artifact_exists_for_stage(cp, "qc")

            if render_done and qc_done:
                qc_obj = QualityReport.model_validate_json(Path(cp.qc_report_path).read_text(encoding="utf-8"))
            elif render_done and not qc_done:
                cp = cp.model_copy(update={"current_stage": "qc", "progress_percent": 85})
                self.save_checkpoint(cp)
                ass_path = Path(cp.subtitle_ass_path) if cp.subtitle_ass_path else None
                qc_obj = self.qc_engine.inspect(
                    Path(cp.rendered_path),
                    plan=plan_obj,
                    preview=cp.preview,
                    subtitle_ass_path=ass_path,
                    subtitle_rules=profile.subtitle_rules,
                )
                qc_file = artifacts_dir / "qc_report.json"
                qc_file.write_text(qc_obj.model_dump_json(indent=2), encoding="utf-8")
                completed = list(dict.fromkeys([*cp.completed_stages, "qc"]))
                cp = cp.model_copy(
                    update={
                        "qc_report_path": str(qc_file),
                        "qc_passed": qc_obj.overall_passed,
                        "qc_score": qc_obj.score,
                        "completed_stages": completed,
                        "progress_percent": 92,
                    }
                )
                self.save_checkpoint(cp)
            else:
                cp = cp.model_copy(update={"current_stage": "render", "progress_percent": 60})
                self.save_checkpoint(cp)
                t_render = time.perf_counter()

                ratio_slug = cp.target_aspect_ratio.replace(":", "x")
                mode_tag = "preview" if cp.preview else "final"
                out_name = f"{input_path.stem}__{cp.profile_name}__{ratio_slug}__{mode_tag}__{cp.job_id}.mp4"
                out_path = self.export_manager.resolve_unique_filepath(self.output_dir, out_name)

                if auto_repair:
                    runner = AutoRepairRunner(self.video_editor, self.qc_engine, max_attempts=2)
                    outcome = runner.run_with_repair(
                        plan_obj,
                        profile,
                        out_path,
                        analysis=analysis_obj,
                        preview=cp.preview,
                        keep_subtitle_file=True,
                    )
                    artifact = outcome.rendered_artifact
                    qc_obj = outcome.quality_report
                    timings["render_and_qc"] = round(time.perf_counter() - t_render, 3)
                else:
                    last_reported = {"pct": 45}

                    def _on_render_progress(render_pct: int) -> None:
                        mapped = 45 + int((max(0, min(100, render_pct)) / 100.0) * 43)
                        if mapped >= last_reported["pct"] + 5:
                            last_reported["pct"] = mapped
                            nonlocal cp
                            cp = cp.model_copy(update={"progress_percent": mapped})
                            self.save_checkpoint(cp)

                    artifact = self.video_editor.render_full(
                        plan_obj,
                        profile,
                        out_path,
                        analysis=analysis_obj,
                        preview=cp.preview,
                        overrides=RenderOverrides(),
                        keep_subtitle_file=True,
                        progress_callback=_on_render_progress,
                    )
                    timings["render"] = round(time.perf_counter() - t_render, 3)
                    remapped_words = artifact.remapped_words
                    expected_dur = artifact.expected_duration_sec
                    completed_render = list(dict.fromkeys([*cp.completed_stages, "render"]))
                    cp = cp.model_copy(
                        update={
                            "rendered_path": str(artifact.output_path),
                            "subtitle_ass_path": str(artifact.subtitle_ass_path)
                            if artifact.subtitle_ass_path
                            else None,
                            "completed_stages": completed_render,
                            "current_stage": "qc",
                            "stage_timings_sec": dict(timings),
                        }
                    )
                    self.save_checkpoint(cp)

                    if stop_after_stage == "render":
                        cp = cp.model_copy(update={"status": "pending", "current_stage": None})
                        self.save_checkpoint(cp)
                        return cp

                    t_qc = time.perf_counter()
                    qc_obj = self.qc_engine.inspect(
                        artifact.output_path,
                        plan=plan_obj,
                        preview=cp.preview,
                        subtitle_ass_path=artifact.subtitle_ass_path,
                        expected_words=remapped_words,
                        subtitle_rules=profile.subtitle_rules,
                        expected_duration_sec=expected_dur,
                    )
                    timings["qc"] = round(time.perf_counter() - t_qc, 3)

                qc_file = artifacts_dir / "qc_report.json"
                qc_file.write_text(qc_obj.model_dump_json(indent=2), encoding="utf-8")
                completed_both = list(dict.fromkeys([*cp.completed_stages, "render", "qc"]))
                cp = cp.model_copy(
                    update={
                        "rendered_path": str(artifact.output_path),
                        "subtitle_ass_path": str(artifact.subtitle_ass_path)
                        if artifact.subtitle_ass_path
                        else None,
                        "qc_report_path": str(qc_file),
                        "qc_passed": qc_obj.overall_passed,
                        "qc_score": qc_obj.score,
                        "completed_stages": completed_both,
                        "progress_percent": 92,
                        "stage_timings_sec": dict(timings),
                        "metrics": {
                            "encoder_used": artifact.encoder_used,
                            "is_gpu": artifact.is_gpu,
                            "width": artifact.width,
                            "height": artifact.height,
                            "broll_count": artifact.broll_count,
                            "bgm_used": artifact.bgm_used,
                        },
                    }
                )
                self.save_checkpoint(cp)

            if stop_after_stage in ("render", "qc"):
                cp = cp.model_copy(update={"status": "pending", "current_stage": None})
                self.save_checkpoint(cp)
                return cp

            # Stage 5: Auto-Export
            if self._is_cancelled(job_id):
                return self.load_job(job_id)
            if cp.auto_export and cp.rendered_path:
                if not ("export" in cp.completed_stages and self._artifact_exists_for_stage(cp, "export")):
                    cp = cp.model_copy(update={"current_stage": "export", "progress_percent": 96})
                    self.save_checkpoint(cp)
                    t_exp = time.perf_counter()
                    exp_video, exp_qc = self.export_manager.export_with_qc_report(
                        Path(cp.rendered_path),
                        qc_report=qc_obj,
                    )
                    timings["export"] = round(time.perf_counter() - t_exp, 3)
                    completed = list(dict.fromkeys([*cp.completed_stages, "export"]))
                    cp = cp.model_copy(
                        update={
                            "stage_timings_sec": dict(timings),
                            "exported_path": str(exp_video),
                            "qc_report_path": str(exp_qc) if exp_qc else cp.qc_report_path,
                            "completed_stages": completed,
                        }
                    )

            cp = cp.model_copy(
                update={"status": "completed", "current_stage": None, "progress_percent": 100}
            )
            self.save_checkpoint(cp)
            return cp

        except Exception as exc:
            failed_stage = cp.current_stage or "analyze"
            cp = cp.model_copy(
                update={
                    "status": "failed",
                    "failed_stage": failed_stage,
                    "error_message": str(exc),
                }
            )
            self.save_checkpoint(cp)
            logger.error("Job %s failed at stage '%s': %s", cp.job_id, failed_stage, exc)
            if raise_on_error:
                raise
            return cp

    def resume_job(
        self,
        job_id: str,
        *,
        enable_asr: bool = True,
        use_claude: bool = True,
        auto_repair: bool = True,
        raise_on_error: bool = True,
    ) -> JobCheckpoint:
        """Resume an interrupted or failed job from its last incomplete checkpoint."""
        return self.run_job(
            job_id,
            enable_asr=enable_asr,
            use_claude=use_claude,
            auto_repair=auto_repair,
            raise_on_error=raise_on_error,
        )

    def run_batch(
        self,
        input_dir: Path,
        profile_name: str,
        *,
        target_aspect_ratio: Literal["9:16", "16:9", "1:1"] = "9:16",
        preview: bool = False,
        auto_export: bool = True,
        enable_asr: bool = True,
        use_claude: bool = True,
        auto_repair: bool = True,
    ) -> BatchRunResponse:
        """Process all video files in `input_dir`, isolating errors per video."""
        videos = self.scan_input_videos(input_dir)
        jobs: list[JobCheckpoint] = []
        succeeded = 0
        failed = 0

        for video_path in videos:
            cp = self.create_job(
                input_video_path=video_path,
                profile_name=profile_name,
                target_aspect_ratio=target_aspect_ratio,
                preview=preview,
                auto_export=auto_export,
            )
            result_cp = self.run_job(
                cp.job_id,
                enable_asr=enable_asr,
                use_claude=use_claude,
                auto_repair=auto_repair,
                raise_on_error=False,
            )
            jobs.append(result_cp)
            if result_cp.status == "completed":
                succeeded += 1
            else:
                failed += 1

        return BatchRunResponse(
            status="completed" if failed == 0 else "partial_failure",
            total_videos=len(videos),
            succeeded=succeeded,
            failed=failed,
            jobs=jobs,
        )
