"""Per-user AI Studio orchestration service: Analysis, EditingPlan, and Rough-Cut render."""

from __future__ import annotations

import hashlib
import json
import logging
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from claude_integration.local_cli_bridge import LocalClaudeCLIBridge
from config.settings import Settings
from core.auto_repair import AutoRepairRunner
from core.database import DatabaseManager
from core.editing_planner import EditingPlanner
from core.export_manager import ExportManager, ExportManagerError
from core.quality_control import QualityControlEngine
from core.quota import QuotaManager
from core.quick_editor import QuickVideoEditor
from core.video_analyzer import VideoAnalyzer
from core.video_editor import RenderOverrides, VideoEditor
from core.video_generator import PromptVideoGenerator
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
from services.ai_assistant_service import AIAssistantService
from services.exceptions import ServiceError
from services.memory_service import MemoryService
from services.profile_service import ProfileService
from services.workspace_service import WorkspaceService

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
        quota_manager: QuotaManager | None = None,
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
        self.quota_manager = quota_manager or QuotaManager(db=db, settings=settings)
        self.ai_assistant = AIAssistantService(
            settings=settings,
            db=db,
            export_manager=export_manager,
            workspace_service=workspace_service,
            editing_planner=editing_planner,
            quick_editor=self.quick_editor,
            local_cli_bridge=self.local_cli_bridge,
            video_generator=self.video_generator,
            quota_manager=self.quota_manager,
            one_click_callback=self.one_click_edit,
        )

    @staticmethod
    def _compute_file_fingerprint(video_file: Path) -> str:
        """Compute a fast content + metadata fingerprint (size + mtime_ns + SHA-256 of first 64KB)."""
        try:
            st = video_file.stat()
            h = hashlib.sha256()
            with video_file.open("rb") as fh:
                h.update(fh.read(65536))
            return f"{st.st_size}:{st.st_mtime_ns}:{h.hexdigest()[:16]}"
        except OSError:
            return ""

    def find_cached_analysis(self, video_file: Path, current_user: UserModel) -> dict[str, Any] | None:
        analyses_dir = self.workspace_service.user_memory_dir(current_user) / "analyses"
        if not analyses_dir.is_dir():
            return None
        current_fp = self._compute_file_fingerprint(video_file)
        current_size = video_file.stat().st_size if video_file.is_file() else -1
        current_mtime = video_file.stat().st_mtime if video_file.is_file() else 0.0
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
                if Path(str(data.get("video_path", ""))).name != video_file.name:
                    continue
                cached_fp = data.get("file_fingerprint")
                if cached_fp:
                    if cached_fp == current_fp:
                        return data
                    continue
                # Backward compatibility for legacy cached JSON without file_fingerprint:
                # reject if file size changed or video was modified after cache was written.
                meta = data.get("metadata") or {}
                cached_size = meta.get("file_size_bytes")
                if cached_size is not None and current_size >= 0 and int(cached_size) != current_size:
                    continue
                if current_mtime > p.stat().st_mtime + 1.0:
                    continue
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
            if save_dir is not None and save_dir.is_dir():
                fp = self._compute_file_fingerprint(video_path)
                if fp:
                    latest = sorted(
                        save_dir.glob(f"{video_path.stem}__analysis_*.json"),
                        key=lambda p: p.stat().st_mtime,
                        reverse=True,
                    )
                    if latest:
                        try:
                            raw = json.loads(latest[0].read_text(encoding="utf-8"))
                            raw["file_fingerprint"] = fp
                            latest[0].write_text(
                                json.dumps(raw, indent=2, ensure_ascii=False), encoding="utf-8"
                            )
                        except (OSError, json.JSONDecodeError):
                            pass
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
        self.quota_manager.enforce_quota(current_user)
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
        self.quota_manager.enforce_quota(current_user)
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
        self.quota_manager.enforce_quota(current_user)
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

    # --- Delegated AI Assistant / Quick-Edit / Prompt-to-Video methods ---

    def _list_local_assets(self) -> dict[str, list[str]]:
        return self.ai_assistant._list_local_assets()

    def get_ai_status(self) -> dict[str, Any]:
        return self.ai_assistant.get_ai_status()

    def run_quick_edit(
        self,
        *,
        operation: str,
        video_path: str = "",
        input_paths: list[str] | None = None,
        params: dict[str, Any] | None = None,
        current_user: UserModel,
    ) -> dict[str, Any]:
        return self.ai_assistant.run_quick_edit(
            operation=operation,
            video_path=video_path,
            input_paths=input_paths,
            params=params,
            current_user=current_user,
        )

    def run_ai_prompt_edit(
        self,
        *,
        video_path: str = "",
        prompt: str,
        target_aspect_ratio: str = "9:16",
        profile_name: str = "sample_viral_tiktok",
        preview: bool = False,
        auto_export: bool = False,
        dry_run: bool = False,
        current_user: UserModel,
    ) -> dict[str, Any]:
        return self.ai_assistant.run_ai_prompt_edit(
            video_path=video_path,
            prompt=prompt,
            target_aspect_ratio=target_aspect_ratio,
            profile_name=profile_name,
            preview=preview,
            auto_export=auto_export,
            dry_run=dry_run,
            current_user=current_user,
        )
