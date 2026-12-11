"""AI Studio orchestration service: Analysis, EditingPlan creation, and Rough-Cut render."""

from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config.settings import Settings
from core.database import DatabaseManager
from core.editing_planner import EditingPlanner
from core.export_manager import ExportManager, ExportManagerError
from core.style_learner import ProfileNotFoundError, load_profile
from core.video_analyzer import VideoAnalyzer
from core.video_editor import VideoEditor
from memory.memory_store import MemoryStore
from models import UserModel
from schemas.analysis import AnalyzeVideoRequest
from schemas.editing import (
    CreateEditingPlanRequest,
    EditingPlan,
    RoughCutRenderRequest,
    RoughCutRenderResponse,
)
from services.exceptions import ServiceError
from services.workspace_service import WorkspaceService

logger = logging.getLogger(__name__)


class StudioService:
    """Coordinates Video Analysis, Adaptive Planning, and FFmpeg Rough-Cut Rendering."""

    def __init__(
        self,
        settings: Settings,
        db: DatabaseManager,
        export_manager: ExportManager,
        workspace_service: WorkspaceService,
        video_analyzer: VideoAnalyzer,
        editing_planner: EditingPlanner,
        video_editor: VideoEditor,
        memory_store: MemoryStore,
    ) -> None:
        self.settings = settings
        self.db = db
        self.export_manager = export_manager
        self.workspace_service = workspace_service
        self.video_analyzer = video_analyzer
        self.editing_planner = editing_planner
        self.video_editor = video_editor
        self.memory_store = memory_store

    def find_cached_analysis(self, video_file: Path) -> dict[str, Any] | None:
        analyses_dir = self.settings.memory_dir / "analyses"
        if not analyses_dir.is_dir():
            return None
        prefix = f"{video_file.stem}__analysis_"
        matches = sorted(
            [
                p
                for p in analyses_dir.iterdir()
                if p.is_file() and p.name.startswith(prefix) and p.suffix == ".json"
            ],
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        for p in matches:
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                if Path(str(data.get("video_path", ""))).name == video_file.name:
                    return data
            except (OSError, json.JSONDecodeError):
                continue
        return None

    def analyze_video(
        self, payload: AnalyzeVideoRequest, current_user: UserModel
    ) -> dict[str, Any]:
        video_path = self.workspace_service.resolve_video_path(payload.video_path)
        save_dir = (self.settings.memory_dir / "analyses") if payload.save_report else None
        try:
            result = self.video_analyzer.analyze(
                video_path,
                enable_asr=payload.enable_asr,
                save_report_dir=save_dir,
            )
        except Exception as exc:
            raise ServiceError(500, f"Lỗi phân tích video: {exc}") from exc

        with self.db.session_scope() as session:
            self.db.log_activity(
                session,
                current_user.id,
                current_user.username,
                "video_analyze",
                f"Phân tích '{video_path.name}' ({result.editing.total_scenes} cảnh, {result.audio.loudness_lufs} LUFS).",
            )
        return result.model_dump(mode="json")

    def list_analysis_history(self) -> dict[str, Any]:
        analyses_dir = self.settings.memory_dir / "analyses"
        files = self.workspace_service.list_dir_files(analyses_dir, limit=20)
        return {"count": len(files), "analyses": files}

    def create_editing_plan(
        self, payload: CreateEditingPlanRequest, current_user: UserModel
    ) -> dict[str, Any]:
        video_path = self.workspace_service.resolve_video_path(payload.input_video_path)
        try:
            profile = load_profile(self.settings.profiles_dir, payload.profile_name)
        except ProfileNotFoundError as exc:
            raise ServiceError(404, str(exc)) from exc

        cached = self.find_cached_analysis(video_path)
        if cached is not None:
            analysis_obj: Any = cached
        else:
            analysis_obj = self.video_analyzer.analyze(
                video_path,
                enable_asr=payload.enable_asr,
                save_report_dir=self.settings.memory_dir / "analyses",
            )

        job_id = (payload.job_id or "").strip() or f"job_{uuid.uuid4().hex[:8]}"
        prefs = self.memory_store.list_preferences(profile_name=profile.profile_name)
        try:
            plan = self.editing_planner.create_plan(
                job_id=job_id,
                input_video_path=video_path,
                profile=profile,
                input_analysis=analysis_obj,
                target_aspect_ratio=payload.target_aspect_ratio,
                user_preferences=prefs,
                use_claude=payload.use_claude,
            )
        except Exception as exc:
            raise ServiceError(500, f"Lỗi lập EditingPlan: {exc}") from exc

        plans_dir = self.settings.memory_dir / "plans"
        plans_dir.mkdir(parents=True, exist_ok=True)
        plan_file = plans_dir / f"{job_id}.json"
        plan_file.write_text(plan.model_dump_json(indent=2), encoding="utf-8")

        with self.db.session_scope() as session:
            self.db.add_editing_video(
                session,
                user_id=current_user.id,
                username=current_user.username,
                title=f"Plan: {video_path.name}",
                source_path=str(video_path),
                profile_name=profile.profile_name,
                aspect_ratio=payload.target_aspect_ratio,
                status="editing",
                progress_percent=50,
                notes=f"{len(plan.segments)} segments ({plan.planner_mode})",
            )
            self.db.log_activity(
                session,
                current_user.id,
                current_user.username,
                "editing_plan_create",
                f"Lập EditingPlan {job_id} ({payload.target_aspect_ratio}, {len(plan.segments)} cảnh).",
            )

        return {
            "status": "planned",
            "plan_file": str(plan_file),
            "plan": plan.model_dump(mode="json"),
        }

    def render_rough_cut(
        self, payload: RoughCutRenderRequest, current_user: UserModel
    ) -> RoughCutRenderResponse:
        plan: EditingPlan = payload.plan
        try:
            profile = load_profile(self.settings.profiles_dir, plan.profile_name)
        except ProfileNotFoundError as exc:
            raise ServiceError(404, str(exc)) from exc

        input_path = self.workspace_service.resolve_video_path(plan.input_video_path)
        plan = plan.model_copy(update={"input_video_path": str(input_path)})

        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        ratio_slug = plan.target_aspect_ratio.replace(":", "x")
        mode_tag = "preview" if payload.preview else "roughcut"
        default_name = (
            f"{input_path.stem}__{profile.profile_name}__{ratio_slug}__{mode_tag}__{stamp}.mp4"
        )
        safe_name = Path(payload.output_filename or default_name).name
        if not safe_name.lower().endswith(".mp4"):
            safe_name += ".mp4"

        self.settings.output_dir.mkdir(parents=True, exist_ok=True)
        out_path = self.export_manager.resolve_unique_filepath(self.settings.output_dir, safe_name)

        try:
            rendered = self.video_editor.render_rough_cut(
                plan=plan,
                profile=profile,
                output_path=out_path,
                preview=payload.preview,
            )
            out_meta = self.video_analyzer.probe_metadata(rendered)
        except Exception as exc:
            raise ServiceError(500, f"Lỗi render rough-cut: {exc}") from exc

        exported_path: str | None = None
        if payload.auto_export:
            try:
                exported_file = self.export_manager.export_file_atomic(
                    rendered, target_filename=rendered.name
                )
                exported_path = str(exported_file)
            except ExportManagerError as exc:
                logger.warning("Auto-export failed after rough-cut render: %s", exc)

        size_bytes = rendered.stat().st_size
        final_recorded_path = exported_path or str(rendered)
        self.memory_store.record_run(
            run_type="rough_cut",
            profile_name=profile.profile_name,
            input_name=input_path.name,
            output_path=final_recorded_path,
            aspect_ratio=plan.target_aspect_ratio,
            status="completed",
            metrics={
                "width": out_meta.width,
                "height": out_meta.height,
                "duration_sec": out_meta.duration_sec,
                "segments": len(plan.segments),
            },
        )

        with self.db.session_scope() as session:
            self.db.add_exported_video(
                session,
                user_id=current_user.id,
                username=current_user.username,
                title=f"Rough-Cut: {input_path.stem} ({plan.target_aspect_ratio})",
                output_path=final_recorded_path,
                filename=Path(final_recorded_path).name,
                profile_name=profile.profile_name,
                aspect_ratio=plan.target_aspect_ratio,
                size_bytes=size_bytes,
                duration_sec=out_meta.duration_sec,
                qc_passed=True,
                qc_score=100.0,
            )
            self.db.log_activity(
                session,
                current_user.id,
                current_user.username,
                "editor_rough_cut",
                f"Render rough-cut '{Path(final_recorded_path).name}' ({out_meta.width}x{out_meta.height}, {out_meta.duration_sec}s).",
            )

        return RoughCutRenderResponse(
            status="rendered",
            job_id=plan.job_id,
            output_path=str(rendered),
            exported_path=exported_path,
            aspect_ratio=plan.target_aspect_ratio,
            width=out_meta.width,
            height=out_meta.height,
            duration_sec=out_meta.duration_sec,
            size_bytes=size_bytes,
            segments_count=len(plan.segments),
        )
