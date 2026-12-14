"""Per-user isolated Batch Processing & Checkpoint/Resume Job Service (Days 7, 9 & Async)."""

from __future__ import annotations

import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from config.settings import Settings
from core.database import DatabaseManager
from core.editing_planner import EditingPlanner
from core.export_manager import ExportManager
from core.job_manager import JobManager
from core.quality_control import QualityControlEngine
from core.video_analyzer import VideoAnalyzer
from core.video_editor import VideoEditor
from models import UserModel
from schemas.editing import OneClickEditRequest
from schemas.jobs import BatchRunRequest, JobCheckpoint
from services.exceptions import ServiceError
from services.profile_service import ProfileService
from services.workspace_service import WorkspaceService

logger = logging.getLogger(__name__)


class JobService:
    """Wraps JobManager strictly scoped to each user's isolated folders with async worker pool."""

    def __init__(
        self,
        settings: Settings,
        db: DatabaseManager,
        export_manager: ExportManager,
        workspace_service: WorkspaceService,
        profile_service: ProfileService,
        video_analyzer: VideoAnalyzer,
        editing_planner: EditingPlanner,
        video_editor: VideoEditor,
        quality_control: QualityControlEngine,
    ) -> None:
        self.settings = settings
        self.db = db
        self.export_manager = export_manager
        self.workspace_service = workspace_service
        self.profile_service = profile_service
        self.video_analyzer = video_analyzer
        self.editing_planner = editing_planner
        self.video_editor = video_editor
        self.quality_control = quality_control
        self._executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="vaie-job")
        self._db_lock = threading.Lock()

    def manager_for_user(self, current_user: UserModel) -> JobManager:
        jobs_dir = self.workspace_service.user_memory_dir(current_user) / "jobs"
        output_dir = self.workspace_service.user_output_dir(current_user)
        profiles_dir = self.workspace_service.user_profiles_dir(current_user)
        return JobManager(
            jobs_dir=jobs_dir,
            output_dir=output_dir,
            profiles_dir=profiles_dir,
            settings=self.settings,
            export_manager=self.export_manager,
            video_analyzer=self.video_analyzer,
            editing_planner=self.editing_planner,
            video_editor=self.video_editor,
            qc_engine=self.quality_control,
        )

    def _record_completed_job_in_db(
        self,
        cp: JobCheckpoint,
        *,
        user_id: int,
        username: str,
        title_prefix: str = "Job",
    ) -> None:
        if cp.status != "completed":
            return
        rec_path = cp.exported_path or cp.rendered_path or ""
        if not rec_path:
            return
        p = Path(rec_path)
        size = p.stat().st_size if p.is_file() else 0
        with self._db_lock:
            with self.db.session_scope() as session:
                self.db.add_exported_video(
                    session,
                    user_id=user_id,
                    username=username,
                    title=f"{title_prefix}: {Path(cp.input_video_path).stem}",
                    output_path=rec_path,
                    filename=p.name,
                    profile_name=cp.profile_name,
                    aspect_ratio=cp.target_aspect_ratio,
                    size_bytes=size,
                    duration_sec=0.0,
                    qc_passed=bool(cp.qc_passed if cp.qc_passed is not None else True),
                    qc_score=float(cp.qc_score if cp.qc_score is not None else 100.0),
                )

    def list_jobs(self, current_user: UserModel) -> dict[str, Any]:
        mgr = self.manager_for_user(current_user)
        jobs = mgr.list_jobs()
        return {"count": len(jobs), "jobs": [j.model_dump(mode="json") for j in jobs]}

    def get_job(self, job_id: str, current_user: UserModel) -> dict[str, Any]:
        mgr = self.manager_for_user(current_user)
        try:
            cp = mgr.load_job(job_id)
        except FileNotFoundError as exc:
            raise ServiceError(404, str(exc)) from exc
        payload = cp.model_dump(mode="json")
        if cp.qc_report_path and Path(cp.qc_report_path).is_file():
            try:
                import json

                payload["qc_report"] = json.loads(Path(cp.qc_report_path).read_text(encoding="utf-8"))
            except Exception:
                pass
        if cp.plan_path and Path(cp.plan_path).is_file():
            try:
                import json

                payload["plan"] = json.loads(Path(cp.plan_path).read_text(encoding="utf-8"))
            except Exception:
                pass
        return payload

    def start_one_click_async(
        self, payload: OneClickEditRequest, current_user: UserModel
    ) -> dict[str, Any]:
        """Queue a single-video One-Click job in background worker and return its checkpoint immediately."""
        video_path = self.workspace_service.resolve_video_path(
            payload.input_video_path, current_user
        )
        self.profile_service.load_profile_for_user(payload.profile_name, current_user)
        mgr = self.manager_for_user(current_user)
        allow_auto_export = bool(payload.auto_export and current_user.role == "admin")
        cp = mgr.create_job(
            input_video_path=video_path,
            profile_name=payload.profile_name,
            target_aspect_ratio=payload.target_aspect_ratio,
            preview=payload.preview,
            auto_export=allow_auto_export,
        )

        user_id = current_user.id
        username = current_user.username
        enable_asr = payload.enable_asr
        use_claude = payload.use_claude
        auto_repair = payload.auto_repair

        def _worker() -> None:
            try:
                done_cp = mgr.run_job(
                    cp.job_id,
                    enable_asr=enable_asr,
                    use_claude=use_claude,
                    auto_repair=auto_repair,
                    raise_on_error=False,
                )
                self._record_completed_job_in_db(
                    done_cp, user_id=user_id, username=username, title_prefix="One-Click AI"
                )
                with self._db_lock:
                    with self.db.session_scope() as session:
                        self.db.log_activity(
                            session,
                            user_id,
                            username,
                            "one_click_async",
                            f"Job {done_cp.job_id} ({done_cp.status}, QC {done_cp.qc_score}%).",
                        )
            except Exception as exc:
                logger.exception("Async One-Click job %s crashed: %s", cp.job_id, exc)

        self._executor.submit(_worker)
        return cp.model_dump(mode="json")

    def start_batch_async(
        self, payload: BatchRunRequest, current_user: UserModel
    ) -> dict[str, Any]:
        """Queue all videos in user's input folder to run sequentially in background worker."""
        self.profile_service.load_profile_for_user(payload.profile_name, current_user)
        mgr = self.manager_for_user(current_user)
        user_input = self.workspace_service.user_input_dir(current_user)
        videos = mgr.scan_input_videos(user_input)
        allow_auto_export = bool(payload.auto_export and current_user.role == "admin")

        checkpoints = [
            mgr.create_job(
                input_video_path=v,
                profile_name=payload.profile_name,
                target_aspect_ratio=payload.target_aspect_ratio,
                preview=payload.preview,
                auto_export=allow_auto_export,
            )
            for v in videos
        ]
        job_ids = [c.job_id for c in checkpoints]

        user_id = current_user.id
        username = current_user.username
        enable_asr = payload.enable_asr
        use_claude = payload.use_claude
        auto_repair = payload.auto_repair

        def _worker() -> None:
            succeeded = 0
            for jid in job_ids:
                try:
                    done_cp = mgr.run_job(
                        jid,
                        enable_asr=enable_asr,
                        use_claude=use_claude,
                        auto_repair=auto_repair,
                        raise_on_error=False,
                    )
                    if done_cp.status == "completed":
                        succeeded += 1
                    self._record_completed_job_in_db(
                        done_cp, user_id=user_id, username=username, title_prefix="Batch"
                    )
                except Exception as exc:
                    logger.exception("Async batch job %s crashed: %s", jid, exc)
            with self._db_lock:
                with self.db.session_scope() as session:
                    self.db.log_activity(
                        session,
                        user_id,
                        username,
                        "batch_async",
                        f"Batch nền '{payload.profile_name}': {succeeded}/{len(job_ids)} video hoàn tất.",
                    )

        if job_ids:
            self._executor.submit(_worker)

        return {
            "status": "queued" if job_ids else "empty",
            "total_videos": len(checkpoints),
            "jobs": [c.model_dump(mode="json") for c in checkpoints],
        }

    def run_batch(self, payload: BatchRunRequest, current_user: UserModel) -> dict[str, Any]:
        self.profile_service.load_profile_for_user(payload.profile_name, current_user)
        mgr = self.manager_for_user(current_user)
        user_input = self.workspace_service.user_input_dir(current_user)
        allow_auto_export = bool(payload.auto_export and current_user.role == "admin")

        result = mgr.run_batch(
            input_dir=user_input,
            profile_name=payload.profile_name,
            target_aspect_ratio=payload.target_aspect_ratio,
            preview=payload.preview,
            auto_export=allow_auto_export,
            enable_asr=payload.enable_asr,
            use_claude=payload.use_claude,
            auto_repair=payload.auto_repair,
        )

        with self._db_lock:
            with self.db.session_scope() as session:
                for j in result.jobs:
                    if j.status == "completed" and (j.exported_path or j.rendered_path):
                        rec_path = j.exported_path or j.rendered_path or ""
                        p = Path(rec_path)
                        size = p.stat().st_size if p.is_file() else 0
                        self.db.add_exported_video(
                            session,
                            user_id=current_user.id,
                            username=current_user.username,
                            title=f"Batch: {Path(j.input_video_path).stem}",
                            output_path=rec_path,
                            filename=p.name,
                            profile_name=j.profile_name,
                            aspect_ratio=j.target_aspect_ratio,
                            size_bytes=size,
                            duration_sec=0.0,
                            qc_passed=bool(j.qc_passed if j.qc_passed is not None else True),
                            qc_score=float(j.qc_score if j.qc_score is not None else 100.0),
                        )
                self.db.log_activity(
                    session,
                    current_user.id,
                    current_user.username,
                    "batch_run",
                    f"Batch '{payload.profile_name}': {result.succeeded}/{result.total_videos} video thành công.",
                )
        return result.model_dump(mode="json")

    def resume_job(self, job_id: str, current_user: UserModel) -> dict[str, Any]:
        mgr = self.manager_for_user(current_user)
        try:
            cp = mgr.load_job(job_id)
        except FileNotFoundError as exc:
            raise ServiceError(404, str(exc)) from exc

        if current_user.role != "admin" and cp.auto_export:
            cp = cp.model_copy(update={"auto_export": False})
            mgr.save_checkpoint(cp)

        updated = mgr.resume_job(job_id, raise_on_error=False)
        with self._db_lock:
            with self.db.session_scope() as session:
                self.db.log_activity(
                    session,
                    current_user.id,
                    current_user.username,
                    "job_resume",
                    f"Resume job '{job_id}' -> {updated.status}.",
                )
        return updated.model_dump(mode="json")
