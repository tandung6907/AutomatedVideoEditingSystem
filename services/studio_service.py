"""Per-user AI Studio orchestration service: Analysis, EditingPlan, and Rough-Cut render."""

from __future__ import annotations

import json
import logging
import re
import shutil
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from claude_integration.claude_client import ClaudeClientError
from claude_integration.local_cli_bridge import (
    ALLOWED_WEB_AI_OPERATIONS,
    LocalClaudeCLIBridge,
    LocalClaudeCLIError,
)
from config.settings import Settings
from core.ai_media_providers import get_media_providers_status
from core.auto_repair import AutoRepairRunner
from core.database import DatabaseManager
from core.editing_planner import EditingPlanner
from core.export_manager import ExportManager, ExportManagerError
from core.prompt_parser import parse_prompt_locally
from core.quality_control import QualityControlEngine
from core.quick_editor import SUPPORTED_OPERATIONS, QuickEditError, QuickVideoEditor
from core.timeline_editor import (
    TimelineEditor,
    TimelineEditorError,
    TimelineRenderCancelledError,
    _safe_filename_stem,
)
from core.video_analyzer import VideoAnalyzer
from core.video_editor import RenderOverrides, VideoEditor
from core.video_generator import (
    PromptVideoGenerator,
    VideoGeneratorError,
    _slugify,
    build_storyboard_from_prompt,
    is_create_new_video_prompt,
)
from models import UserModel
from schemas.analysis import AnalyzeVideoRequest
from schemas.editing import (
    CreateEditingPlanRequest,
    EditingPlan,
    FullRenderRequest,
    FullRenderResponse,
    OneClickEditRequest,
    OneClickEditResponse,
    RoughCutRenderRequest,
    RoughCutRenderResponse,
)
from schemas.quality import QualityInspectRequest
from schemas.timeline import (
    TimelineAiSuggestRequest,
    TimelineAutoCaptionsRequest,
    TimelineCoverRequest,
    TimelineProjectSaveRequest,
    TimelineRenderRequest,
    TimelineRenderResponse,
)
from services.exceptions import ServiceError
from services.memory_service import MemoryService
from services.profile_service import ProfileService
from services.workspace_service import ALLOWED_VIDEO_EXTENSIONS, WorkspaceService

logger = logging.getLogger(__name__)


class StudioService:
    """Coordinates user-isolated Video Analysis, Planning, and FFmpeg Rough-Cut Rendering."""

    def __init__(
        self,
        settings: Settings,
        db: DatabaseManager,
        export_manager: ExportManager,
        workspace_service: WorkspaceService,
        profile_service: ProfileService,
        memory_service: MemoryService,
        video_analyzer: VideoAnalyzer,
        editing_planner: EditingPlanner,
        video_editor: VideoEditor,
        quality_control: QualityControlEngine | None = None,
        quick_editor: QuickVideoEditor | None = None,
        local_cli_bridge: LocalClaudeCLIBridge | None = None,
        video_generator: PromptVideoGenerator | None = None,
        timeline_editor: TimelineEditor | None = None,
    ) -> None:
        self.settings = settings
        self.db = db
        self.export_manager = export_manager
        self.workspace_service = workspace_service
        self.profile_service = profile_service
        self.memory_service = memory_service
        self.video_analyzer = video_analyzer
        self.editing_planner = editing_planner
        self.video_editor = video_editor
        self.quality_control = quality_control or QualityControlEngine(
            settings=settings, analyzer=video_analyzer
        )
        self.quick_editor = quick_editor or QuickVideoEditor(settings=settings)
        self.local_cli_bridge = local_cli_bridge or LocalClaudeCLIBridge(settings=settings)
        self.video_generator = video_generator or PromptVideoGenerator(settings=settings)
        self.timeline_editor = timeline_editor or TimelineEditor(
            settings=settings, quick_editor=self.quick_editor
        )
        self._timeline_jobs: dict[str, dict[str, Any]] = {}
        self._timeline_cancel_events: dict[str, threading.Event] = {}
        self._timeline_jobs_lock = threading.Lock()

    def find_cached_analysis(self, video_file: Path, current_user: UserModel) -> dict[str, Any] | None:
        analyses_dir = self.workspace_service.user_memory_dir(current_user) / "analyses"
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
        video_path = self.workspace_service.resolve_video_path(payload.video_path, current_user)
        save_dir = (
            (self.workspace_service.user_memory_dir(current_user) / "analyses")
            if payload.save_report
            else None
        )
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

    def list_analysis_history(self, current_user: UserModel) -> dict[str, Any]:
        analyses_dir = self.workspace_service.user_memory_dir(current_user) / "analyses"
        files = self.workspace_service.list_dir_files(analyses_dir, limit=20)
        return {"count": len(files), "analyses": files}

    def create_editing_plan(
        self, payload: CreateEditingPlanRequest, current_user: UserModel
    ) -> dict[str, Any]:
        video_path = self.workspace_service.resolve_video_path(
            payload.input_video_path, current_user
        )
        profile = self.profile_service.load_profile_for_user(payload.profile_name, current_user)

        cached = self.find_cached_analysis(video_path, current_user)
        if cached is not None:
            analysis_obj: Any = cached
        else:
            analysis_obj = self.video_analyzer.analyze(
                video_path,
                enable_asr=payload.enable_asr,
                save_report_dir=self.workspace_service.user_memory_dir(current_user) / "analyses",
            )

        job_id = (payload.job_id or "").strip() or f"job_{uuid.uuid4().hex[:8]}"
        user_mem = self.memory_service.store_for_user(current_user)
        prefs = user_mem.list_preferences(profile_name=profile.profile_name)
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

        plans_dir = self.workspace_service.user_memory_dir(current_user) / "plans"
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
        profile = self.profile_service.load_profile_for_user(plan.profile_name, current_user)
        input_path = self.workspace_service.resolve_video_path(plan.input_video_path, current_user)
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

        u_out = self.workspace_service.user_output_dir(current_user)
        u_out.mkdir(parents=True, exist_ok=True)
        out_path = self.export_manager.resolve_unique_filepath(u_out, safe_name)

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
        if payload.auto_export and current_user.role == "admin":
            try:
                exported_file = self.export_manager.export_file_atomic(
                    rendered, target_filename=rendered.name
                )
                exported_path = str(exported_file)
            except ExportManagerError as exc:
                logger.warning("Auto-export failed after rough-cut render: %s", exc)

        size_bytes = rendered.stat().st_size
        final_recorded_path = exported_path or str(rendered)
        user_mem = self.memory_service.store_for_user(current_user)
        user_mem.record_run(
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

    def render_full_video(
        self, payload: FullRenderRequest, current_user: UserModel
    ) -> FullRenderResponse:
        plan: EditingPlan = payload.plan
        profile = self.profile_service.load_profile_for_user(plan.profile_name, current_user)
        input_path = self.workspace_service.resolve_video_path(plan.input_video_path, current_user)
        plan = plan.model_copy(update={"input_video_path": str(input_path)})

        cached_analysis = self.find_cached_analysis(input_path, current_user)
        overrides = RenderOverrides(
            enable_subtitles=payload.enable_subtitles,
            enable_audio_mix=payload.enable_audio_mix,
            enable_color_grading=payload.enable_color_grading,
            enable_transitions=payload.enable_transitions,
            enable_broll=payload.enable_broll,
        )

        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        ratio_slug = plan.target_aspect_ratio.replace(":", "x")
        mode_tag = "preview" if payload.preview else "final"
        default_name = (
            f"{input_path.stem}__{profile.profile_name}__{ratio_slug}__{mode_tag}__{stamp}.mp4"
        )
        safe_name = Path(payload.output_filename or default_name).name
        if not safe_name.lower().endswith(".mp4"):
            safe_name += ".mp4"

        u_out = self.workspace_service.user_output_dir(current_user)
        u_out.mkdir(parents=True, exist_ok=True)
        out_path = self.export_manager.resolve_unique_filepath(u_out, safe_name)

        try:
            if payload.auto_repair:
                runner = AutoRepairRunner(self.video_editor, self.quality_control, max_attempts=2)
                outcome = runner.run_with_repair(
                    plan=plan,
                    profile=profile,
                    output_path=out_path,
                    analysis=cached_analysis,
                    preview=payload.preview,
                    initial_overrides=overrides,
                    keep_subtitle_file=True,
                )
                artifact = outcome.rendered_artifact
                qc_report = outcome.quality_report
            else:
                artifact = self.video_editor.render_full(
                    plan=plan,
                    profile=profile,
                    output_path=out_path,
                    analysis=cached_analysis,
                    preview=payload.preview,
                    overrides=overrides,
                    keep_subtitle_file=True,
                )
                qc_report = self.quality_control.inspect(
                    artifact.output_path,
                    plan=plan,
                    preview=payload.preview,
                    subtitle_ass_path=artifact.subtitle_ass_path,
                    expected_words=artifact.remapped_words,
                    subtitle_rules=profile.subtitle_rules,
                    expected_duration_sec=artifact.expected_duration_sec,
                    require_subtitles=bool(overrides.enable_subtitles and artifact.remapped_words),
                )
            out_meta = self.video_analyzer.probe_metadata(artifact.output_path)
        except ServiceError:
            raise
        except Exception as exc:
            raise ServiceError(500, f"Lỗi render full pipeline: {exc}") from exc

        local_qc_path = artifact.output_path.with_name(f"{artifact.output_path.stem}.qc_report.json")
        local_qc_path.write_text(qc_report.model_dump_json(indent=2), encoding="utf-8")

        exported_path: str | None = None
        qc_report_path: str = str(local_qc_path)
        if payload.auto_export and current_user.role == "admin":
            try:
                exp_v, exp_qc = self.export_manager.export_with_qc_report(
                    artifact.output_path,
                    qc_report=qc_report,
                    target_filename=artifact.output_path.name,
                )
                exported_path = str(exp_v)
                if exp_qc is not None:
                    qc_report_path = str(exp_qc)
            except ExportManagerError as exc:
                logger.warning("Auto-export failed after full render: %s", exc)

        size_bytes = artifact.output_path.stat().st_size
        final_recorded_path = exported_path or str(artifact.output_path)
        user_mem = self.memory_service.store_for_user(current_user)
        user_mem.record_run(
            run_type="full_render",
            profile_name=profile.profile_name,
            input_name=input_path.name,
            output_path=final_recorded_path,
            aspect_ratio=plan.target_aspect_ratio,
            status="completed",
            metrics={
                "width": out_meta.width,
                "height": out_meta.height,
                "duration_sec": out_meta.duration_sec,
                "qc_passed": qc_report.overall_passed,
                "qc_score": qc_report.score,
                "encoder_used": artifact.encoder_used,
            },
        )

        with self.db.session_scope() as session:
            self.db.add_exported_video(
                session,
                user_id=current_user.id,
                username=current_user.username,
                title=f"Full AI: {input_path.stem} ({plan.target_aspect_ratio})",
                output_path=final_recorded_path,
                filename=Path(final_recorded_path).name,
                profile_name=profile.profile_name,
                aspect_ratio=plan.target_aspect_ratio,
                size_bytes=size_bytes,
                duration_sec=out_meta.duration_sec,
                qc_passed=qc_report.overall_passed,
                qc_score=qc_report.score,
            )
            self.db.log_activity(
                session,
                current_user.id,
                current_user.username,
                "editor_full_render",
                f"Full render '{Path(final_recorded_path).name}' (QC {qc_report.score}%, encoder={artifact.encoder_used}).",
            )

        return FullRenderResponse(
            status="rendered",
            job_id=plan.job_id,
            output_path=str(artifact.output_path),
            exported_path=exported_path,
            qc_report_path=qc_report_path,
            subtitle_ass_path=str(artifact.subtitle_ass_path) if artifact.subtitle_ass_path else None,
            aspect_ratio=plan.target_aspect_ratio,
            width=out_meta.width,
            height=out_meta.height,
            fps=out_meta.fps,
            duration_sec=out_meta.duration_sec,
            size_bytes=size_bytes,
            segments_count=len(plan.segments),
            encoder_used=artifact.encoder_used,
            is_gpu=artifact.is_gpu,
            broll_count=artifact.broll_count,
            bgm_used=artifact.bgm_used,
            qc_passed=qc_report.overall_passed,
            qc_score=qc_report.score,
            qc_report=qc_report.model_dump(mode="json"),
            auto_fix_applied=qc_report.auto_fix_applied,
        )

    def one_click_edit(
        self, payload: OneClickEditRequest, current_user: UserModel
    ) -> OneClickEditResponse:
        plan_res = self.create_editing_plan(
            CreateEditingPlanRequest(
                input_video_path=payload.input_video_path,
                profile_name=payload.profile_name,
                target_aspect_ratio=payload.target_aspect_ratio,
                enable_asr=payload.enable_asr,
                use_claude=payload.use_claude,
            ),
            current_user,
        )
        plan = EditingPlan.model_validate(plan_res["plan"])
        render_res = self.render_full_video(
            FullRenderRequest(
                plan=plan,
                preview=payload.preview,
                auto_export=payload.auto_export,
                auto_repair=payload.auto_repair,
            ),
            current_user,
        )
        return OneClickEditResponse(
            status="completed",
            job_id=plan.job_id,
            plan=plan,
            render=render_res,
        )

    def inspect_quality(
        self, payload: QualityInspectRequest, current_user: UserModel
    ) -> dict[str, Any]:
        video_path = self.workspace_service.resolve_video_path(payload.video_path, current_user)
        ass_path: Path | None = None
        if payload.subtitle_ass_path and payload.subtitle_ass_path.strip():
            candidate = Path(payload.subtitle_ass_path.strip())
            if candidate.is_file() and candidate.resolve().is_relative_to(
                self.workspace_service.user_output_dir(current_user).resolve()
            ):
                ass_path = candidate.resolve()
        try:
            report = self.quality_control.inspect(
                video_path,
                plan=payload.plan,
                preview=payload.preview,
                subtitle_ass_path=ass_path,
            )
        except Exception as exc:
            raise ServiceError(500, f"Lỗi kiểm tra Quality Control: {exc}") from exc
        return report.model_dump(mode="json")

    def _list_local_assets(self) -> dict[str, list[str]]:
        bgm_dir = self.settings.assets_dir / "bgm"
        sfx_dir = self.settings.assets_dir / "sfx"
        fonts_dir = self.settings.assets_dir / "fonts"
        luts_dir = self.settings.assets_dir / "luts"
        broll_dir = self.settings.assets_dir / "broll"

        def _list_names(folder: Path, exts: tuple[str, ...] | None = None) -> list[str]:
            if not folder.is_dir():
                return []
            return sorted(
                p.name
                for p in folder.iterdir()
                if p.is_file()
                and not p.name.startswith(".")
                and (exts is None or p.suffix.lower() in exts)
            )

        return {
            "bgm": _list_names(bgm_dir),
            "sfx": _list_names(sfx_dir),
            "fonts": _list_names(fonts_dir, (".ttf", ".otf")),
            "luts": _list_names(luts_dir, (".cube", ".3dl")),
            "broll": _list_names(broll_dir, (".mp4", ".mov", ".webm", ".mkv")),
        }

    def get_timeline_assets(self, current_user: UserModel) -> dict[str, Any]:
        """Return system assets + user's uploaded overlays and voiceovers."""
        base = self._list_local_assets()
        u_in = self.workspace_service.user_input_dir(current_user)
        overlays_dir = u_in / "overlays"
        voice_dir = u_in / "voiceovers"
        base["overlays"] = (
            sorted(
                f"input/user_{current_user.id}/overlays/{p.name}"
                for p in overlays_dir.iterdir()
                if p.is_file() and not p.name.startswith(".")
            )
            if overlays_dir.is_dir()
            else []
        )
        base["voiceovers"] = (
            sorted(
                f"input/user_{current_user.id}/voiceovers/{p.name}"
                for p in voice_dir.iterdir()
                if p.is_file() and not p.name.startswith(".")
            )
            if voice_dir.is_dir()
            else []
        )
        return base

    def get_ai_status(self) -> dict[str, Any]:
        cli_status = self.local_cli_bridge.get_status()
        api_key = (self.settings.anthropic_api_key or "").strip()
        api_configured = bool(api_key) and api_key != "your_anthropic_api_key_here"
        active_engine = (
            "claude_cli"
            if cli_status.get("ready")
            else ("claude_api" if api_configured else "local_parser")
        )
        return {
            "claude_cli": cli_status,
            "claude_api_configured": api_configured,
            "local_parser_ready": True,
            "active_engine": active_engine,
            "supported_operations": ["info", *SUPPORTED_OPERATIONS, "frames"],
            "media_providers": get_media_providers_status(self.settings),
            "assets": self._list_local_assets(),
        }

    def _resolve_quick_params(
        self,
        raw_params: dict[str, Any] | None,
        current_user: UserModel,
        *,
        last_srt: Path | None = None,
    ) -> dict[str, Any]:
        """Resolve asset/media paths inside quick-edit params safely within user/assets scope."""
        params = dict(raw_params or {})
        for key in ("audio", "audio_path"):
            if params.get(key):
                params[key] = str(
                    self.workspace_service.resolve_asset_or_user_file(str(params[key]), current_user)
                )
        for key in ("image", "image_path"):
            if params.get(key):
                params[key] = str(
                    self.workspace_service.resolve_asset_or_user_file(str(params[key]), current_user)
                )
        if params.get("font"):
            params["font"] = str(
                self.workspace_service.resolve_asset_or_user_file(str(params["font"]), current_user)
            )
        srt_val = params.get("srt") or params.get("srt_path")
        if srt_val == "__PREV_SRT__" or (not srt_val and last_srt is not None):
            if last_srt is None:
                raise ServiceError(400, "Chưa có file phụ đề .srt từ bước chép lời trước đó.")
            params["srt"] = str(last_srt)
        elif srt_val:
            params["srt"] = str(
                self.workspace_service.resolve_asset_or_user_file(str(srt_val), current_user)
            )
        return params

    def run_quick_edit(
        self,
        *,
        operation: str,
        video_path: str = "",
        input_paths: list[str] | None = None,
        params: dict[str, Any] | None = None,
        current_user: UserModel,
    ) -> dict[str, Any]:
        op = (operation or "").strip().lower()
        user_out = self.workspace_service.user_output_dir(current_user)
        user_out.mkdir(parents=True, exist_ok=True)

        if op == "info":
            resolved = self.workspace_service.resolve_video_path(video_path, current_user)
            try:
                return self.quick_editor.info(resolved)
            except QuickEditError as exc:
                raise ServiceError(400, str(exc)) from exc

        if op == "frames":
            resolved = self.workspace_service.resolve_video_path(video_path, current_user)
            fps = float((params or {}).get("fps", 1.0))
            frames_dir = user_out / "frames" / resolved.stem
            try:
                res = self.quick_editor.frames(resolved, frames_dir, fps=fps)
            except QuickEditError as exc:
                raise ServiceError(400, str(exc)) from exc
            return {
                "status": "ok",
                "operation": "frames",
                "output_path": str(frames_dir),
                "is_video": False,
                "result": res,
            }

        if op not in SUPPORTED_OPERATIONS:
            raise ServiceError(400, f"Thao tác '{operation}' không được hỗ trợ.")

        resolved_inputs: list[Path] = []
        resolved_primary: Path | None = None
        if op == "concat":
            raw_list = list(input_paths or [])
            if not raw_list:
                raise ServiceError(400, "Thao tác 'concat' cần chọn ít nhất 1 video.")
            resolved_inputs = [
                self.workspace_service.resolve_video_path(item, current_user) for item in raw_list
            ]
            stem = resolved_inputs[0].stem
        else:
            resolved_primary = self.workspace_service.resolve_video_path(video_path, current_user)
            stem = resolved_primary.stem

        safe_params = self._resolve_quick_params(params, current_user)
        ext_map = {"audio": ".mp3", "transcribe": ".srt"}
        ext = ext_map.get(op, (resolved_primary.suffix if resolved_primary else ".mp4") or ".mp4")
        out_path = self.export_manager.resolve_unique_filepath(
            user_out, f"{stem}__{op.replace('-', '_')}{ext}"
        )

        try:
            res = self.quick_editor.execute(
                op,
                input_path=str(resolved_primary) if resolved_primary else "",
                output_path=str(out_path),
                inputs=[str(p) for p in resolved_inputs] if resolved_inputs else None,
                params=safe_params,
                overwrite=False,
            )
        except QuickEditError as exc:
            raise ServiceError(400, str(exc)) from exc

        with self.db.session_scope() as session:
            self.db.log_activity(
                session,
                current_user.id,
                current_user.username,
                f"quick_edit_{op.replace('-', '_')}",
                f"Quick-edit '{op}' -> '{out_path.name}'.",
            )

        return {
            "status": "ok",
            "operation": op,
            "output_path": str(out_path),
            "is_video": ext.lower() in ALLOWED_VIDEO_EXTENSIONS,
            "result": res,
        }

    def _plan_ai_prompt_with_api(
        self,
        *,
        prompt: str,
        video_info: dict[str, Any],
        available_bgm: list[str],
        available_fonts: list[str],
        target_aspect_ratio: str,
    ) -> dict[str, Any] | None:
        """Use configured Anthropic Claude API to plan quick-edit steps if available."""
        claude_client = getattr(self.editing_planner, "claude_client", None) or getattr(
            self.workspace_service, "claude_client", None
        )
        if claude_client is None or not claude_client.is_configured():
            return None

        system_prompt = self.local_cli_bridge._build_system_prompt(
            video_info=video_info,
            available_bgm=available_bgm,
            available_fonts=available_fonts,
            target_aspect_ratio=target_aspect_ratio,
        )
        parsed = claude_client.request_structured_json(system_prompt, prompt, max_tokens=2048, max_retries=2)
        mode = str(parsed.get("mode") or "execute").strip().lower()
        if mode not in ("execute", "clarify"):
            mode = "execute"

        raw_steps = parsed.get("steps") or []
        if not isinstance(raw_steps, list):
            return None

        normalized_steps: list[dict[str, Any]] = []
        for item in raw_steps:
            if not isinstance(item, dict):
                continue
            op = str(item.get("operation") or "").strip().lower()
            if op not in ALLOWED_WEB_AI_OPERATIONS:
                continue
            params = item.get("params") if isinstance(item.get("params"), dict) else {}
            normalized_steps.append({"operation": op, "params": params})

        assumptions = parsed.get("assumptions") or []
        if not isinstance(assumptions, list):
            assumptions = [str(assumptions)]

        return {
            "mode": mode,
            "reply": str(parsed.get("reply") or "").strip() or "Đã lập kế hoạch chỉnh sửa video.",
            "assumptions": [str(a) for a in assumptions if str(a).strip()],
            "steps": normalized_steps,
        }

    def _generate_video_from_prompt(
        self,
        *,
        prompt: str,
        target_aspect_ratio: str,
        profile_name: str,
        visual_mode: str = "auto",
        enable_voiceover: bool = True,
        preview: bool,
        dry_run: bool,
        current_user: UserModel,
    ) -> dict[str, Any]:
        storyboard = build_storyboard_from_prompt(
            prompt,
            target_aspect_ratio=target_aspect_ratio,
            default_profile=profile_name,
        )
        scenes = storyboard.get("scenes") or []
        planned_steps = [
            {
                "operation": f"scene_{sc['scene_index']}_{sc['role']}",
                "params": {
                    "headline": sc["headline"],
                    "duration_sec": sc["duration_sec"],
                },
            }
            for sc in scenes
        ]

        if dry_run:
            return {
                "status": "planned",
                "mode": "generate_video",
                "planner_engine": "local_generator",
                "reply": (
                    f"Kế hoạch tự tạo video mới '{storyboard['title']}' "
                    f"({len(scenes)} cảnh, {storyboard['total_duration_sec']}s, {storyboard['target_aspect_ratio']})."
                ),
                "assumptions": storyboard.get("assumptions", []),
                "steps": planned_steps,
                "storyboard": storyboard,
            }

        u_in = self.workspace_service.user_input_dir(current_user)
        u_in.mkdir(parents=True, exist_ok=True)
        slug = _slugify(storyboard["title"])
        out_path = self.export_manager.resolve_unique_filepath(u_in, f"ai_video__{slug}.mp4")

        try:
            gen = self.video_generator.generate(
                prompt,
                out_path,
                target_aspect_ratio=target_aspect_ratio,
                profile_name=profile_name,
                preview=preview,
                storyboard_override=None if (self.settings.gemini_api_key or "").strip() else storyboard,
                visual_mode=visual_mode,
                enable_voiceover=enable_voiceover,
            )
        except VideoGeneratorError as exc:
            raise ServiceError(500, str(exc)) from exc

        storyboard = gen.get("storyboard") or storyboard
        scenes = storyboard.get("scenes") or scenes
        sources_used: list[str] = list(gen.get("visual_sources_used") or [])
        voiceover_used = bool(gen.get("voiceover_used", False))
        script_engine = str(gen.get("script_engine") or "local_storyboard")
        source_labels = {
            "pexels_stock": "Video Stock Pexels",
            "pixabay_stock": "Video Stock Pixabay",
            "huggingface_flux": "Ảnh AI FLUX (HF)",
            "pollinations_ai": "Ảnh AI miễn phí (Pollinations)",
            "gemini_veo": "Video AI (Veo)",
            "motion_graphics": "Slide đồ họa offline",
        }
        readable_sources = ", ".join(dict.fromkeys(source_labels.get(s, s) for s in sources_used)) or "Slide đồ họa"
        vo_note = " + giọng đọc AI" if voiceover_used else ""

        source_relative_path = f"input/user_{current_user.id}/{out_path.name}"
        plan_obj: EditingPlan = gen["plan"]
        plan_obj = plan_obj.model_copy(update={"input_video_path": source_relative_path})

        final_info: dict[str, Any] | None = None
        try:
            final_info = self.quick_editor.info(out_path)
        except QuickEditError:
            final_info = None

        with self.db.session_scope() as session:
            self.db.add_editing_video(
                session,
                user_id=current_user.id,
                username=current_user.username,
                title=f"AI Tạo mới: {storyboard['title']}",
                source_path=str(out_path),
                profile_name=str(storyboard.get("profile_name") or profile_name),
                aspect_ratio=str(plan_obj.target_aspect_ratio),
                status="editing",
                progress_percent=100,
                notes=f"Generated from prompt ({len(scenes)} scenes, {gen['duration_sec']}s)",
            )
            self.db.log_activity(
                session,
                current_user.id,
                current_user.username,
                "ai_video_generate",
                f"Tạo video mới từ prompt -> '{out_path.name}' ({gen['width']}x{gen['height']}, {gen['duration_sec']}s).",
            )

        executed_steps = [
            {
                "step": idx,
                "operation": f"scene_{sc['scene_index']}_{sc['role']}",
                "result": {
                    "headline": sc["headline"],
                    "duration_sec": sc["duration_sec"],
                },
            }
            for idx, sc in enumerate(scenes, 1)
        ]

        return {
            "status": "completed",
            "mode": "generate_video",
            "planner_engine": script_engine,
            "visual_mode": visual_mode,
            "visual_sources_used": sources_used,
            "voiceover_used": voiceover_used,
            "script_engine": script_engine,
            "reply": (
                f"Đã tự tạo video '{storyboard['title']}' ({len(scenes)} cảnh, "
                f"{gen['duration_sec']}s, {gen['width']}×{gen['height']}, nguồn: {readable_sources}{vo_note}) "
                "và nạp sẵn vào khung chỉnh sửa!"
            ),
            "assumptions": storyboard.get("assumptions", []),
            "steps_executed": executed_steps,
            "output_path": str(out_path),
            "source_relative_path": source_relative_path,
            "filename": out_path.name,
            "is_video": True,
            "final_info": final_info,
            "srt_path": None,
            "plan": plan_obj.model_dump(mode="json"),
            "storyboard": storyboard,
        }

    def run_ai_prompt_edit(
        self,
        *,
        video_path: str = "",
        prompt: str,
        target_aspect_ratio: str = "9:16",
        profile_name: str = "sample_viral_tiktok",
        visual_mode: str = "auto",
        enable_voiceover: bool = True,
        preview: bool = False,
        auto_export: bool = False,
        dry_run: bool = False,
        current_user: UserModel,
    ) -> dict[str, Any]:
        cleaned_video = (video_path or "").strip()
        if not cleaned_video or is_create_new_video_prompt(prompt):
            return self._generate_video_from_prompt(
                prompt=prompt,
                target_aspect_ratio=target_aspect_ratio,
                profile_name=profile_name,
                visual_mode=visual_mode,
                enable_voiceover=enable_voiceover,
                preview=preview,
                dry_run=dry_run,
                current_user=current_user,
            )

        resolved_video = self.workspace_service.resolve_video_path(cleaned_video, current_user)
        try:
            video_info = self.quick_editor.info(resolved_video)
        except QuickEditError as exc:
            raise ServiceError(400, str(exc)) from exc

        assets = self._list_local_assets()
        plan: dict[str, Any] | None = None
        planner_engine = "local_parser"

        # Tier 1: Local Claude Pro CLI (`claude -p`)
        cli_status = self.local_cli_bridge.get_status()
        if cli_status.get("ready"):
            try:
                plan = self.local_cli_bridge.plan_quick_edit(
                    prompt,
                    video_info,
                    available_bgm=assets["bgm"],
                    available_fonts=assets["fonts"],
                    target_aspect_ratio=target_aspect_ratio,
                )
                planner_engine = "claude_cli"
            except LocalClaudeCLIError as exc:
                logger.warning("Claude CLI planning failed, falling back to next engine: %s", exc)

        # Tier 2: Anthropic API (if configured)
        if plan is None:
            try:
                api_plan = self._plan_ai_prompt_with_api(
                    prompt=prompt,
                    video_info=video_info,
                    available_bgm=assets["bgm"],
                    available_fonts=assets["fonts"],
                    target_aspect_ratio=target_aspect_ratio,
                )
                if api_plan is not None:
                    plan = api_plan
                    planner_engine = "claude_api"
            except ClaudeClientError as exc:
                logger.warning("Claude API quick-edit planning failed, falling back locally: %s", exc)

        # Tier 3: Built-in local Vietnamese/English prompt parser (always ready, 0đ cost)
        if plan is None or (not dry_run and (plan.get("mode") == "clarify" or not plan.get("steps"))):
            plan = parse_prompt_locally(
                prompt,
                video_info,
                available_bgm=assets["bgm"],
                target_aspect_ratio=target_aspect_ratio,
                default_profile=profile_name,
            )
            planner_engine = "local_parser"

        if dry_run or plan["mode"] == "clarify":
            return {
                "status": "clarify" if plan["mode"] == "clarify" else "planned",
                "mode": plan["mode"],
                "planner_engine": planner_engine,
                "reply": plan["reply"],
                "assumptions": plan.get("assumptions", []),
                "steps": plan.get("steps", []),
                "style_config": plan.get("style_config"),
                "video_info": video_info,
            }

        # Mode A: Full AI Style Pipeline (Hook-Main-Ending + Subtitles + BGM + Color + QC)
        if plan["mode"] == "style_pipeline":
            sc = plan.get("style_config") or {}
            chosen_profile = str(sc.get("profile_name") or profile_name or "sample_viral_tiktok")
            chosen_ratio = str(sc.get("target_aspect_ratio") or target_aspect_ratio or "9:16")
            oc = self.one_click_edit(
                OneClickEditRequest(
                    input_video_path=str(resolved_video),
                    profile_name=chosen_profile,
                    target_aspect_ratio=chosen_ratio,
                    preview=bool(preview or sc.get("preview", False)),
                    auto_export=auto_export,
                    enable_asr=True,
                    use_claude=True,
                    auto_repair=True,
                ),
                current_user,
            )
            rendered_file = Path(oc.render.exported_path or oc.render.output_path)
            final_info: dict[str, Any] | None = None
            try:
                final_info = self.quick_editor.info(rendered_file)
            except QuickEditError:
                final_info = None
            return {
                "status": "completed",
                "mode": "style_pipeline",
                "planner_engine": planner_engine,
                "reply": plan["reply"],
                "assumptions": plan.get("assumptions", []),
                "steps_executed": [
                    {
                        "step": 1,
                        "operation": "style_pipeline",
                        "result": {
                            "profile_name": chosen_profile,
                            "target_aspect_ratio": chosen_ratio,
                            "qc_score": oc.render.qc_score,
                            "qc_passed": oc.render.qc_passed,
                            "duration_sec": oc.render.duration_sec,
                        },
                    }
                ],
                "output_path": str(rendered_file),
                "exported_path": oc.render.exported_path,
                "is_video": True,
                "final_info": final_info,
                "srt_path": None,
                "plan": oc.plan.model_dump(mode="json"),
                "qc_report": oc.render.qc_report,
                "qc_score": oc.render.qc_score,
            }

        user_out = self.workspace_service.user_output_dir(current_user)
        user_out.mkdir(parents=True, exist_ok=True)
        work_dir = user_out / f".tmp_ai_edit_{uuid.uuid4().hex[:8]}"
        work_dir.mkdir(parents=True, exist_ok=True)

        current_media: Path = resolved_video
        last_srt: Path | None = None
        executed_steps: list[dict[str, Any]] = []
        steps = plan["steps"]
        total_steps = len(steps)

        try:
            for idx, step in enumerate(steps, 1):
                op = step["operation"]
                safe_params = self._resolve_quick_params(
                    step.get("params"), current_user, last_srt=last_srt
                )
                is_last = idx == total_steps

                if op == "transcribe":
                    srt_out = self.export_manager.resolve_unique_filepath(
                        user_out, f"{resolved_video.stem}__ai_sub.srt"
                    )
                    step_res = self.quick_editor.execute(
                        "transcribe",
                        input_path=str(current_media),
                        output_path=str(srt_out),
                        params=safe_params,
                    )
                    last_srt = srt_out
                    if is_last:
                        current_media = srt_out
                    executed_steps.append({"step": idx, "operation": op, "result": step_res})
                    continue

                ext = ".mp3" if op == "audio" else (current_media.suffix or ".mp4")
                if is_last:
                    step_out = self.export_manager.resolve_unique_filepath(
                        user_out, f"{resolved_video.stem}__ai_edit{ext}"
                    )
                else:
                    step_out = work_dir / f"step_{idx}_{op.replace('-', '_')}{ext}"

                step_res = self.quick_editor.execute(
                    op,
                    input_path=str(current_media),
                    output_path=str(step_out),
                    params=safe_params,
                )
                current_media = step_out
                executed_steps.append({"step": idx, "operation": op, "result": step_res})
        except QuickEditError as exc:
            raise ServiceError(400, f"Lỗi khi thực thi lệnh AI: {exc}") from exc
        finally:
            shutil.rmtree(work_dir, ignore_errors=True)

        is_video = current_media.suffix.lower() in ALLOWED_VIDEO_EXTENSIONS
        final_info = None
        if current_media.suffix.lower() != ".srt":
            try:
                final_info = self.quick_editor.info(current_media)
            except QuickEditError:
                final_info = None

        exported_path: str | None = None
        if auto_export and is_video and current_user.role == "admin":
            try:
                exported_file = self.export_manager.export_file_atomic(
                    current_media, target_filename=current_media.name
                )
                exported_path = str(exported_file)
            except ExportManagerError as exc:
                logger.warning("Auto-export failed after AI quick-edit: %s", exc)

        with self.db.session_scope() as session:
            if is_video and current_media.is_file():
                dur_val = float((final_info or {}).get("duration_sec") or 0.0)
                ratio_val = target_aspect_ratio or "9:16"
                for st in steps:
                    if st.get("operation") == "resize" and st.get("params", {}).get("preset"):
                        ratio_val = str(st["params"]["preset"])
                self.db.add_exported_video(
                    session,
                    user_id=current_user.id,
                    username=current_user.username,
                    title=f"AI Edit: {resolved_video.stem}",
                    output_path=exported_path or str(current_media),
                    filename=current_media.name,
                    profile_name="ai_prompt",
                    aspect_ratio=ratio_val,
                    size_bytes=current_media.stat().st_size,
                    duration_sec=dur_val,
                    qc_passed=True,
                    qc_score=100.0,
                )
            self.db.log_activity(
                session,
                current_user.id,
                current_user.username,
                "ai_prompt_edit",
                f"AI prompt edit ({planner_engine}, {len(executed_steps)} bước) -> '{current_media.name}'.",
            )

        return {
            "status": "completed",
            "mode": "quick_edit",
            "planner_engine": planner_engine,
            "reply": plan["reply"],
            "assumptions": plan.get("assumptions", []),
            "steps_executed": executed_steps,
            "output_path": str(current_media),
            "exported_path": exported_path,
            "is_video": is_video,
            "final_info": final_info,
            "srt_path": str(last_srt) if last_srt else None,
        }

    def _prepare_timeline_render_inputs(
        self, payload: TimelineRenderRequest, current_user: UserModel
    ) -> tuple[dict[str, Path], dict[str, Path], dict[str, Path], dict[str, Path], Path, str]:
        resolved_clips: dict[str, Path] = {}
        resolved_luts: dict[str, Path] = {}
        first_stem = "timeline_edit"
        for idx, clip in enumerate(payload.clips):
            clip_path = self.workspace_service.resolve_video_path(clip.source_path, current_user)
            resolved_clips[clip.id] = clip_path
            if idx == 0:
                first_stem = clip_path.stem
            if clip.lut_path and clip.lut_path.strip():
                resolved_luts[clip.id] = self.workspace_service.resolve_asset_or_user_file(
                    clip.lut_path, current_user
                )

        resolved_overlays: dict[str, Path] = {}
        for ov in payload.overlays:
            if ov.kind in ("image", "video") and ov.source_path.strip():
                resolved_overlays[ov.id] = self.workspace_service.resolve_asset_or_user_file(
                    ov.source_path, current_user
                )

        resolved_audio: dict[str, Path] = {}
        for track in payload.audio_tracks:
            resolved_audio[track.id] = self.workspace_service.resolve_asset_or_user_file(
                track.source_path, current_user
            )

        user_out = self.workspace_service.user_output_dir(current_user)
        user_out.mkdir(parents=True, exist_ok=True)
        fmt = payload.output_format or "mp4"
        ext = f".{fmt}"
        stem = _safe_filename_stem(payload.output_name, f"{first_stem}__edited")
        out_path = self.export_manager.resolve_unique_filepath(user_out, f"{stem}{ext}")
        return resolved_clips, resolved_luts, resolved_overlays, resolved_audio, out_path, stem

    def _finalize_timeline_render_record(
        self,
        payload: TimelineRenderRequest,
        rendered: dict[str, Any],
        out_path: Path,
        stem: str,
        current_user: UserModel,
    ) -> TimelineRenderResponse:
        fmt = payload.output_format or "mp4"
        exported_path: str | None = None
        if payload.auto_export and current_user.role == "admin":
            try:
                exported_file = self.export_manager.export_file_atomic(
                    out_path, target_filename=out_path.name
                )
                exported_path = str(exported_file)
            except ExportManagerError as exc:
                logger.warning("Auto-export failed after manual timeline render: %s", exc)

        final_path_str = exported_path or str(out_path)
        with self.db.session_scope() as session:
            if fmt == "mp4":
                self.db.add_exported_video(
                    session,
                    user_id=current_user.id,
                    username=current_user.username,
                    title=f"Chỉnh tay: {stem}",
                    output_path=final_path_str,
                    filename=Path(final_path_str).name,
                    profile_name="manual_timeline",
                    aspect_ratio=payload.target_aspect_ratio,
                    size_bytes=int(rendered["size_bytes"]),
                    duration_sec=float(rendered["duration_sec"]),
                    qc_passed=True,
                    qc_score=100.0,
                )
            self.db.log_activity(
                session,
                current_user.id,
                current_user.username,
                "manual_timeline_render",
                (
                    f"Render timeline chỉnh tay [{fmt.upper()}] ({rendered['clip_count']} clip, "
                    f"{rendered['overlay_count']} overlay, {rendered['text_count']} text, "
                    f"{rendered['audio_track_count']} audio, {rendered['width']}x{rendered['height']}, "
                    f"{rendered['duration_sec']}s) -> '{out_path.name}'."
                ),
            )

        return TimelineRenderResponse(
            status="completed",
            output_path=str(out_path),
            exported_path=exported_path,
            filename=out_path.name,
            width=int(rendered["width"]),
            height=int(rendered["height"]),
            duration_sec=float(rendered["duration_sec"]),
            clip_count=int(rendered["clip_count"]),
            overlay_count=int(rendered["overlay_count"]),
            text_count=int(rendered["text_count"]),
            audio_track_count=int(rendered["audio_track_count"]),
            output_format=fmt,
            size_bytes=int(rendered["size_bytes"]),
        )

    def render_manual_timeline(
        self, payload: TimelineRenderRequest, current_user: UserModel
    ) -> TimelineRenderResponse:
        """Render a CapCut-style manual multi-track timeline scoped strictly to `current_user`."""
        resolved_clips, resolved_luts, resolved_overlays, resolved_audio, out_path, stem = (
            self._prepare_timeline_render_inputs(payload, current_user)
        )
        try:
            rendered = self.timeline_editor.render_timeline(
                payload,
                resolved_clips,
                resolved_audio,
                out_path,
                resolved_overlay_paths=resolved_overlays,
                resolved_lut_paths=resolved_luts,
            )
        except TimelineEditorError as exc:
            raise ServiceError(400, str(exc)) from exc

        return self._finalize_timeline_render_record(payload, rendered, out_path, stem, current_user)

    def start_manual_timeline_render_async(
        self, payload: TimelineRenderRequest, current_user: UserModel
    ) -> dict[str, Any]:
        """Queue an async manual timeline render with real-time progress and cancellation support."""
        resolved_clips, resolved_luts, resolved_overlays, resolved_audio, out_path, stem = (
            self._prepare_timeline_render_inputs(payload, current_user)
        )
        render_id = f"tl_{uuid.uuid4().hex[:10]}"
        cancel_event = threading.Event()
        now_iso = datetime.now(timezone.utc).isoformat()
        job_state: dict[str, Any] = {
            "render_id": render_id,
            "user_id": current_user.id,
            "status": "queued",
            "progress_pct": 0.0,
            "message": "Đang khởi tạo tác vụ render...",
            "error": None,
            "error_detail": None,
            "result": None,
            "output_path": str(out_path),
            "created_at": now_iso,
            "updated_at": now_iso,
        }
        with self._timeline_jobs_lock:
            self._timeline_jobs[render_id] = job_state
            self._timeline_cancel_events[render_id] = cancel_event
            # Keep registry bounded to latest 100 jobs
            if len(self._timeline_jobs) > 100:
                oldest_key = next(iter(self._timeline_jobs))
                if self._timeline_jobs[oldest_key]["status"] in ("completed", "failed", "cancelled"):
                    self._timeline_jobs.pop(oldest_key, None)
                    self._timeline_cancel_events.pop(oldest_key, None)

        user_snapshot = UserModel(
            id=current_user.id,
            username=current_user.username,
            email=current_user.email,
            full_name=current_user.full_name,
            role=current_user.role,
            is_active=current_user.is_active,
        )

        def _update(status: str | None = None, pct: float | None = None, msg: str | None = None, **extra: Any) -> None:
            with self._timeline_jobs_lock:
                st = self._timeline_jobs.get(render_id)
                if not st:
                    return
                if status is not None:
                    st["status"] = status
                if pct is not None:
                    st["progress_pct"] = round(max(0.0, min(100.0, pct)), 1)
                if msg is not None:
                    st["message"] = msg
                st.update(extra)
                st["updated_at"] = datetime.now(timezone.utc).isoformat()

        def _worker() -> None:
            _update(status="running", pct=3.0, msg="Bắt đầu xử lý timeline...")
            try:
                rendered = self.timeline_editor.render_timeline(
                    payload,
                    resolved_clips,
                    resolved_audio,
                    out_path,
                    resolved_overlay_paths=resolved_overlays,
                    resolved_lut_paths=resolved_luts,
                    cancel_event=cancel_event,
                    progress_cb=lambda p, m: _update(status="running", pct=p, msg=m),
                )
                if cancel_event.is_set():
                    out_path.unlink(missing_ok=True)
                    _update(status="cancelled", msg="Đã hủy render theo yêu cầu người dùng.")
                    return
                resp = self._finalize_timeline_render_record(
                    payload, rendered, out_path, stem, user_snapshot
                )
                _update(
                    status="completed",
                    pct=100.0,
                    msg="Hoàn tất xuất video!",
                    result=resp.model_dump(mode="json"),
                )
            except TimelineRenderCancelledError as exc:
                out_path.unlink(missing_ok=True)
                _update(status="cancelled", msg=str(exc) or "Đã hủy render.")
            except TimelineEditorError as exc:
                out_path.unlink(missing_ok=True)
                msg = str(exc)
                _update(
                    status="failed",
                    msg=msg.split(":", 1)[0] if len(msg) > 160 else msg,
                    error=msg[:240],
                    error_detail=msg,
                )
            except Exception as exc:
                out_path.unlink(missing_ok=True)
                logger.exception("Async timeline render failed (%s)", render_id)
                _update(
                    status="failed",
                    msg="Lỗi hệ thống khi render timeline.",
                    error=str(exc)[:240],
                    error_detail=str(exc),
                )

        threading.Thread(target=_worker, name=f"tl-render-{render_id}", daemon=True).start()
        return {
            "render_id": render_id,
            "status": "queued",
            "progress_pct": 0.0,
            "message": job_state["message"],
        }

    def get_timeline_render_job(self, render_id: str, current_user: UserModel) -> dict[str, Any]:
        with self._timeline_jobs_lock:
            st = self._timeline_jobs.get(render_id)
            if not st:
                raise ServiceError(404, f"Không tìm thấy tác vụ render: {render_id}")
            if st["user_id"] != current_user.id and current_user.role != "admin":
                raise ServiceError(403, "Bạn không có quyền xem tác vụ render của người dùng khác.")
            return dict(st)

    def cancel_timeline_render_job(self, render_id: str, current_user: UserModel) -> dict[str, Any]:
        with self._timeline_jobs_lock:
            st = self._timeline_jobs.get(render_id)
            if not st:
                raise ServiceError(404, f"Không tìm thấy tác vụ render: {render_id}")
            if st["user_id"] != current_user.id and current_user.role != "admin":
                raise ServiceError(403, "Bạn không có quyền hủy tác vụ render của người dùng khác.")
            if st["status"] in ("completed", "failed", "cancelled"):
                return dict(st)
            ev = self._timeline_cancel_events.get(render_id)
            if ev is not None:
                ev.set()
            st["status"] = "cancelled"
            st["message"] = "Đang hủy render..."
            st["updated_at"] = datetime.now(timezone.utc).isoformat()
            out_p = st.get("output_path")
            if out_p:
                try:
                    Path(str(out_p)).unlink(missing_ok=True)
                except OSError:
                    pass
            return dict(st)

    def suggest_timeline_edits(
        self, payload: TimelineAiSuggestRequest, current_user: UserModel
    ) -> dict[str, Any]:
        """Convert user prompt & timeline clips into ticked, user-confirmable edit actions."""
        prompt_raw = (payload.prompt or "").strip()
        p_low = prompt_raw.lower()
        total_dur = sum(
            max(0.05, (c.end_sec - c.start_sec) / max(0.25, c.speed))
            for c in payload.clips
        )
        assets = self._list_local_assets()
        suggestions: list[dict[str, Any]] = []

        # 1. Aspect ratio
        ratio_target = None
        if any(k in p_low for k in ("tiktok", "reels", "shorts", "9:16", "dọc")):
            ratio_target = "9:16"
        elif any(k in p_low for k in ("youtube", "16:9", "ngang")):
            ratio_target = "16:9"
        elif any(k in p_low for k in ("vuông", "1:1", "square")):
            ratio_target = "1:1"
        elif "4:5" in p_low:
            ratio_target = "4:5"
        if ratio_target and ratio_target != payload.target_aspect_ratio:
            suggestions.append({
                "id": "sug_ratio",
                "action": "set_ratio",
                "label": f"Đổi khung hình sang {ratio_target}",
                "detail": f"Khớp nền tảng yêu cầu (hiện tại {payload.target_aspect_ratio}).",
                "params": {"ratio": ratio_target},
                "default_checked": True,
            })

        # 2. Trim end
        trim_match = re.search(r"cắt\s*(?:bớt\s*)?(?:đoạn\s*)?cuối\s*(\d+(?:\.\d+)?)\s*(?:s|giây)?", p_low)
        if trim_match:
            sec = max(0.5, min(float(trim_match.group(1)), max(0.5, total_dur - 0.5)))
            suggestions.append({
                "id": "sug_trim_end",
                "action": "trim_end",
                "label": f"Cắt bớt {sec:g}s cuối clip cuối cùng",
                "detail": "Loại bỏ phần thừa cuối video trên timeline.",
                "params": {"seconds": round(sec, 2)},
                "default_checked": True,
            })

        # 3. Remove silence / fast pace
        if any(k in p_low for k in ("im lặng", "khoảng lặng", "nhịp nhanh", "silence", "gọn")):
            suggestions.append({
                "id": "sug_silence",
                "action": "remove_silence",
                "label": "Gợi ý cắt gọn khoảng lặng / tăng nhịp",
                "detail": "Đặt tốc độ 1.1x để video gọn hơn (có thể Undo 1 bước).",
                "params": {"speed": 1.1},
                "default_checked": True,
            })

        # 4. Speed
        speed_match = re.search(r"(\d+(?:\.\d+)?)\s*x\b", p_low)
        if speed_match:
            spd = max(0.25, min(4.0, float(speed_match.group(1))))
            suggestions.append({
                "id": "sug_speed",
                "action": "set_speed",
                "label": f"Đặt tốc độ phát {spd:g}x cho toàn bộ clip",
                "detail": "Thay đổi trực tiếp thông số speed trên timeline.",
                "params": {"speed": spd},
                "default_checked": True,
            })
        elif any(k in p_low for k in ("chậm", "slow", "slowmo")):
            suggestions.append({
                "id": "sug_speed_slow",
                "action": "set_speed",
                "label": "Làm chậm video (0.75x)",
                "detail": "Hiệu ứng slow-motion nhẹ nhàng cho các clip.",
                "params": {"speed": 0.75},
                "default_checked": True,
            })

        # 5. Filter preset
        filter_target = None
        if any(k in p_low for k in ("ấm", "warm", "nắng")):
            filter_target = ("warm", "Tone ấm (Warm)")
        elif any(k in p_low for k in ("lạnh", "cool", "xanh")):
            filter_target = ("cool", "Tone lạnh (Cool)")
        elif any(k in p_low for k in ("rực", "vivid", "tươi")):
            filter_target = ("vivid", "Màu tươi rực (Vivid)")
        elif any(k in p_low for k in ("điện ảnh", "cinematic", "phim")):
            filter_target = ("cinematic", "Điện ảnh (Cinematic)")
        elif any(k in p_low for k in ("đen trắng", "bw", "black and white")):
            filter_target = ("bw", "Đen trắng (B&W)")
        elif any(k in p_low for k in ("cổ điển", "vintage", "retro")):
            filter_target = ("vintage", "Cổ điển (Vintage)")
        if filter_target:
            suggestions.append({
                "id": "sug_filter",
                "action": "set_filter",
                "label": f"Áp bộ lọc màu {filter_target[1]}",
                "detail": "Áp dụng màu sắc đồng nhất cho mọi clip trên timeline.",
                "params": {"filter_preset": filter_target[0]},
                "default_checked": True,
            })

        # 6. Auto captions
        if any(k in p_low for k in ("phụ đề", "sub", "caption", "chữ chạy", "lời thoại")):
            suggestions.append({
                "id": "sug_captions",
                "action": "auto_captions",
                "label": "Tạo phụ đề AI tự động lên timeline",
                "detail": "Chép lời bằng Whisper và thêm vào lớp Chữ/Phụ đề.",
                "params": {"language": "vi"},
                "default_checked": True,
            })

        # 7. Background music
        if any(k in p_low for k in ("nhạc", "bgm", "music", "nền", "âm thanh")):
            bgm_name = assets["bgm"][0] if assets["bgm"] else ""
            if bgm_name:
                suggestions.append({
                    "id": "sug_bgm",
                    "action": "add_bgm",
                    "label": f"Thêm nhạc nền '{bgm_name}' (tự hạ âm khi có giọng)",
                    "detail": "Chèn vào track Âm thanh ở mức 25% và bật Ducking.",
                    "params": {
                        "source_path": f"assets/bgm/{bgm_name}",
                        "volume": 0.25,
                        "ducking": True,
                    },
                    "default_checked": True,
                })
            else:
                suggestions.append({
                    "id": "sug_bgm_missing",
                    "action": "add_bgm",
                    "label": "Chưa có file nhạc nền trong assets/bgm/",
                    "detail": "Hãy chép file .mp3 vào thư mục assets/bgm/ hoặc bấm '+ Nhạc'.",
                    "params": {"source_path": ""},
                    "default_checked": False,
                })

        # Always offer smart defaults if prompt was broad/empty
        if not suggestions:
            suggestions = [
                {
                    "id": "sug_default_ratio",
                    "action": "set_ratio",
                    "label": "Tối ưu khung dọc 9:16 (TikTok / Reels / Shorts)",
                    "detail": "Chuyển tỷ lệ khung hình sang dạng video ngắn.",
                    "params": {"ratio": "9:16"},
                    "default_checked": payload.target_aspect_ratio != "9:16",
                },
                {
                    "id": "sug_default_filter",
                    "action": "set_filter",
                    "label": "Chỉnh màu Điện ảnh (Cinematic) nhẹ",
                    "detail": "Tăng tương phản vừa phải giúp khung hình nổi bật.",
                    "params": {"filter_preset": "cinematic"},
                    "default_checked": True,
                },
                {
                    "id": "sug_default_captions",
                    "action": "auto_captions",
                    "label": "Tạo phụ đề AI tự động (Tiếng Việt)",
                    "detail": "Thêm phụ đề dễ đọc để tăng tỷ lệ giữ chân người xem.",
                    "params": {"language": "vi"},
                    "default_checked": False,
                },
            ]

        return {
            "prompt": prompt_raw,
            "summary": f"AI đã đề xuất {len(suggestions)} thao tác áp trực tiếp lên timeline ({len(payload.clips)} clip, ~{total_dur:.1f}s).",
            "suggestions": suggestions,
        }

    def get_timeline_filmstrip(
        self, video_path: str, current_user: UserModel, *, frames: int = 10
    ) -> Path:
        """Generate or return a cached JPEG filmstrip for a user-accessible video."""
        resolved = self.workspace_service.resolve_video_path(video_path, current_user)
        cache_dir = self.workspace_service.user_output_dir(current_user) / ".thumbs"
        try:
            return self.timeline_editor.generate_filmstrip(resolved, cache_dir, frames=frames)
        except TimelineEditorError as exc:
            raise ServiceError(400, str(exc)) from exc

    def get_media_waveform(
        self, media_path: str, current_user: UserModel, *, bins: int = 240
    ) -> dict[str, Any]:
        """Extract cached audio peak waveform JSON for any user-accessible media or asset."""
        resolved = self.workspace_service.resolve_streamable_media(media_path, current_user)
        cache_dir = self.workspace_service.user_output_dir(current_user) / ".waveforms"
        try:
            return self.timeline_editor.extract_waveform(resolved, cache_dir, bins=bins)
        except TimelineEditorError as exc:
            raise ServiceError(400, str(exc)) from exc

    def extract_cover_image(
        self, payload: TimelineCoverRequest, current_user: UserModel
    ) -> dict[str, Any]:
        """Extract a high-quality JPEG cover image from a user's video at `time_sec`."""
        resolved = self.workspace_service.resolve_video_path(payload.video_path, current_user)
        user_out = self.workspace_service.user_output_dir(current_user)
        user_out.mkdir(parents=True, exist_ok=True)
        stem = _safe_filename_stem(payload.filename, f"{resolved.stem}__cover")
        out_jpg = self.export_manager.resolve_unique_filepath(user_out, f"{stem}.jpg")
        try:
            info = self.timeline_editor.extract_cover_frame(
                resolved, out_jpg, time_sec=payload.time_sec
            )
        except TimelineEditorError as exc:
            raise ServiceError(400, str(exc)) from exc
        with self.db.session_scope() as session:
            self.db.log_activity(
                session,
                current_user.id,
                current_user.username,
                "extract_cover",
                f"Trích ảnh bìa '{out_jpg.name}' tại {info['time_sec']}s.",
            )
        return info

    def generate_auto_captions(
        self, payload: TimelineAutoCaptionsRequest, current_user: UserModel
    ) -> dict[str, Any]:
        """Transcribe clip sources and map editable caption blocks onto the manual timeline."""
        source_cache: dict[Path, tuple[list[dict[str, Any]], str]] = {}
        captions: list[dict[str, Any]] = []
        used_backend = "none"
        cursor = 0.0
        max_words = max(2, int(payload.max_words_per_caption))

        for clip in payload.clips:
            clip_path = self.workspace_service.resolve_video_path(clip.source_path, current_user)
            clip_dur = max(0.05, (clip.end_sec - clip.start_sec) / max(0.25, clip.speed))
            if clip_path not in source_cache:
                segs: list[dict[str, Any]] = []
                backend = "none"
                try:
                    analysis = self.video_analyzer.analyze(clip_path, enable_asr=True)
                    backend = str(analysis.audio.asr_backend or "energy_vad")
                    if analysis.subtitle.transcript_segments:
                        for seg in analysis.subtitle.transcript_segments:
                            txt = (seg.text or "").strip()
                            if txt:
                                segs.append({"start": seg.start_sec, "end": seg.end_sec, "text": txt})
                    elif analysis.subtitle.word_timestamps:
                        chunk_words: list[str] = []
                        chunk_start = 0.0
                        chunk_end = 0.0
                        for wt in analysis.subtitle.word_timestamps:
                            w = (wt.word or "").strip()
                            if not w:
                                continue
                            if not chunk_words:
                                chunk_start = wt.start_sec
                            chunk_words.append(w)
                            chunk_end = wt.end_sec
                            if len(chunk_words) >= max_words:
                                segs.append({"start": chunk_start, "end": chunk_end, "text": " ".join(chunk_words)})
                                chunk_words = []
                        if chunk_words:
                            segs.append({"start": chunk_start, "end": chunk_end, "text": " ".join(chunk_words)})
                except Exception as exc:
                    logger.warning("Auto-caption analysis failed for %s: %s", clip_path.name, exc)
                    backend = "fallback_empty"
                source_cache[clip_path] = (segs, backend)

            segs, backend = source_cache[clip_path]
            used_backend = backend
            for seg in segs:
                ov_s = max(clip.start_sec, float(seg["start"]))
                ov_e = min(clip.end_sec, float(seg["end"]))
                if ov_e - ov_s < 0.15:
                    continue
                tl_s = cursor + (ov_s - clip.start_sec) / max(0.25, clip.speed)
                tl_e = cursor + (ov_e - clip.start_sec) / max(0.25, clip.speed)
                if clip.reverse:
                    tl_s_rev = (2.0 * cursor + clip_dur) - tl_e
                    tl_e_rev = (2.0 * cursor + clip_dur) - tl_s
                    tl_s, tl_e = max(cursor, tl_s_rev), min(cursor + clip_dur, tl_e_rev)
                captions.append({
                    "id": f"cap_{uuid.uuid4().hex[:8]}",
                    "text": seg["text"][:200],
                    "startSec": round(tl_s, 2),
                    "endSec": round(max(tl_s + 0.4, tl_e), 2),
                    "xPct": 50,
                    "yPct": 82,
                    "fontSize": 42,
                    "fontName": "",
                    "color": "#FFFFFF",
                    "bgColor": "#000000",
                    "bgOpacity": 0.55,
                    "strokeColor": "#000000",
                    "strokeWidth": 2,
                    "shadow": True,
                    "align": "center",
                    "animation": "pop",
                    "bold": True,
                })
            cursor += clip_dur

        return {"captions": captions, "count": len(captions), "backend": used_backend}

    def _projects_dir(self, current_user: UserModel) -> Path:
        return self.workspace_service.user_memory_dir(current_user) / "projects"

    def _safe_project_file(self, project_id: str, current_user: UserModel) -> Path:
        safe_id = "".join(ch for ch in (project_id or "") if ch.isalnum() or ch in ("_", "-"))[:64]
        if not safe_id:
            raise ServiceError(400, "Mã dự án không hợp lệ.")
        return self._projects_dir(current_user) / f"{safe_id}.json"

    def list_timeline_projects(self, current_user: UserModel) -> dict[str, Any]:
        pdir = self._projects_dir(current_user)
        if not pdir.is_dir():
            return {"count": 0, "projects": []}
        items: list[dict[str, Any]] = []
        for entry in pdir.iterdir():
            if not entry.is_file() or entry.suffix != ".json":
                continue
            try:
                data = json.loads(entry.read_text(encoding="utf-8"))
                st = data.get("state") or {}
                items.append({
                    "project_id": data.get("project_id") or entry.stem,
                    "name": data.get("name") or entry.stem,
                    "updated_at": data.get("updated_at") or "",
                    "clip_count": len(st.get("clips") or []),
                    "text_count": len(st.get("textOverlays") or []),
                    "overlay_count": len(st.get("overlays") or []),
                    "audio_count": len(st.get("audioTracks") or []),
                })
            except Exception:
                continue
        items.sort(key=lambda x: x.get("updated_at", ""), reverse=True)
        return {"count": len(items), "projects": items}

    def save_timeline_project(
        self, payload: TimelineProjectSaveRequest, current_user: UserModel
    ) -> dict[str, Any]:
        pdir = self._projects_dir(current_user)
        pdir.mkdir(parents=True, exist_ok=True)
        pid = (
            "".join(ch for ch in payload.project_id if ch.isalnum() or ch in ("_", "-"))[:64]
            if payload.project_id
            else f"proj_{uuid.uuid4().hex[:10]}"
        )
        now_iso = datetime.now(timezone.utc).isoformat()
        doc = {
            "project_id": pid,
            "name": payload.name.strip()[:120],
            "updated_at": now_iso,
            "user_id": current_user.id,
            "state": payload.state,
        }
        target = self._safe_project_file(pid, current_user)
        target.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
        return {"project_id": pid, "name": doc["name"], "updated_at": now_iso}

    def get_timeline_project(self, project_id: str, current_user: UserModel) -> dict[str, Any]:
        target = self._safe_project_file(project_id, current_user)
        if not target.is_file():
            raise ServiceError(404, f"Không tìm thấy dự án nháp: {project_id}")
        try:
            return json.loads(target.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ServiceError(500, "Dữ liệu dự án nháp bị lỗi định dạng.") from exc

    def delete_timeline_project(self, project_id: str, current_user: UserModel) -> dict[str, Any]:
        target = self._safe_project_file(project_id, current_user)
        if not target.is_file():
            raise ServiceError(404, f"Không tìm thấy dự án nháp: {project_id}")
        target.unlink(missing_ok=True)
        return {"deleted": True, "project_id": project_id}
