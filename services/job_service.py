"""Per-user isolated Batch, Async Queue (ThreadPool/Celery), Quota & Email Notify Job Service."""

from __future__ import annotations

import json
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from config.settings import Settings
from core.cost_estimator import estimate_video_processing_cost
from core.database import DatabaseManager
from core.editing_planner import EditingPlanner
from core.email_service import EmailService
from core.export_manager import ExportManager
from core.job_manager import JobManager
from core.quality_control import QualityControlEngine
from core.quota import QuotaManager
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
    """Coordinates isolated per-user jobs with concurrency limits, quotas, Celery/ThreadPool, and emails."""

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
        quota_manager: QuotaManager | None = None,
        email_service: EmailService | None = None,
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
        self.quota_manager = quota_manager or QuotaManager(db=db, settings=settings)
        self.email_service = email_service or EmailService(settings=settings)
        max_workers = max(1, int(getattr(settings, "job_max_workers", 2) or 2))
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="vaie-job")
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

    def _enforce_concurrency_and_quota(self, mgr: JobManager, current_user: UserModel) -> None:
        if current_user.role != "admin":
            active = [
                j
                for j in mgr.list_jobs(limit=100)
                if j.status in ("pending", "running")
            ]
            limit = max(1, int(self.settings.max_concurrent_jobs_per_user))
            if len(active) >= limit:
                raise ServiceError(
                    429,
                    f"Bạn đang có {len(active)}/{limit} tác vụ dựng đang chạy. Vui lòng chờ hoàn tất trước khi tạo thêm.",
                )
        self.quota_manager.enforce_quota(current_user)

    def _record_completed_job_in_db(
        self,
        cp: JobCheckpoint,
        *,
        user_id: int,
        username: str,
        user_email: str,
        full_name: str,
        title_prefix: str = "Job",
        enable_asr: bool = True,
        use_claude: bool = True,
    ) -> None:
        if cp.status != "completed":
            return
        rec_path = cp.exported_path or cp.rendered_path or ""
        if not rec_path:
            return
        p = Path(rec_path)
        size = p.stat().st_size if p.is_file() else 0
        dur_sec = 0.0
        try:
            dur_sec = float(self.video_analyzer.probe_metadata(p).duration_sec) if p.is_file() else 0.0
        except Exception:
            dur_sec = 0.0

        cost_info = estimate_video_processing_cost(
            max(1.0, dur_sec),
            target_aspect_ratio=cp.target_aspect_ratio,
            enable_asr=enable_asr,
            use_claude=use_claude,
            preview=cp.preview,
        )
        with self._db_lock:
            self.quota_manager.record_usage(
                user_id=user_id,
                job_id=cp.job_id,
                action=title_prefix.lower().replace(" ", "_"),
                video_duration_sec=dur_sec,
                estimated_cost_usd=float(cost_info["total_estimated_usd"]),
            )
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
                    duration_sec=dur_sec,
                    qc_passed=bool(cp.qc_passed if cp.qc_passed is not None else True),
                    qc_score=float(cp.qc_score if cp.qc_score is not None else 100.0),
                )

        if user_email and "@" in user_email:
            try:
                self.email_service.send_job_completed_email(
                    to_email=user_email,
                    full_name=full_name,
                    job_id=cp.job_id,
                    filename=p.name,
                    qc_score=cp.qc_score,
                )
            except Exception as exc:
                logger.debug("Job completion email skipped: %s", exc)

    def _dispatch_job_execution(
        self,
        mgr: JobManager,
        cp: JobCheckpoint,
        *,
        user_id: int,
        username: str,
        user_email: str,
        full_name: str,
        enable_asr: bool,
        use_claude: bool,
        auto_repair: bool,
        title_prefix: str,
    ) -> None:
        if (
            self.settings.queue_backend.strip().lower() == "celery"
            and self.settings.redis_url.strip()
        ):
            try:
                from worker.tasks import register_tasks

                run_task, _ = register_tasks()
                run_task.delay(
                    {
                        "job_id": cp.job_id,
                        "jobs_dir": str(mgr.jobs_dir),
                        "output_dir": str(mgr.output_dir),
                        "profiles_dir": str(mgr.profiles_dir),
                        "enable_asr": enable_asr,
                        "use_claude": use_claude,
                        "auto_repair": auto_repair,
                        "user_id": user_id,
                        "username": username,
                        "user_email": user_email,
                        "full_name": full_name,
                        "title_prefix": title_prefix,
                    }
                )
                return
            except Exception as exc:
                logger.warning("Celery dispatch unavailable (%s); using local worker pool.", exc)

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
                    done_cp,
                    user_id=user_id,
                    username=username,
                    user_email=user_email,
                    full_name=full_name,
                    title_prefix=title_prefix,
                    enable_asr=enable_asr,
                    use_claude=use_claude,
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
                logger.exception("Async job %s crashed: %s", cp.job_id, exc)

        self._executor.submit(_worker)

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
                payload["qc_report"] = json.loads(Path(cp.qc_report_path).read_text(encoding="utf-8"))
            except Exception:
                pass
        if cp.plan_path and Path(cp.plan_path).is_file():
            try:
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
        self._enforce_concurrency_and_quota(mgr, current_user)

        allow_auto_export = bool(payload.auto_export and current_user.role == "admin")
        cp = mgr.create_job(
            input_video_path=video_path,
            profile_name=payload.profile_name,
            target_aspect_ratio=payload.target_aspect_ratio,
            preview=payload.preview,
            auto_export=allow_auto_export,
        )

        self._dispatch_job_execution(
            mgr,
            cp,
            user_id=current_user.id,
            username=current_user.username,
            user_email=current_user.email,
            full_name=current_user.full_name,
            enable_asr=payload.enable_asr,
            use_claude=payload.use_claude,
            auto_repair=payload.auto_repair,
            title_prefix="One-Click AI",
        )
        return cp.model_dump(mode="json")

    def start_batch_async(
        self, payload: BatchRunRequest, current_user: UserModel
    ) -> dict[str, Any]:
        """Queue all videos in user's input folder to run sequentially in background worker."""
        self.profile_service.load_profile_for_user(payload.profile_name, current_user)
        mgr = self.manager_for_user(current_user)
        self._enforce_concurrency_and_quota(mgr, current_user)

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
        user_email = current_user.email
        full_name = current_user.full_name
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
                        done_cp,
                        user_id=user_id,
                        username=username,
                        user_email=user_email,
                        full_name=full_name,
                        title_prefix="Batch",
                        enable_asr=enable_asr,
                        use_claude=use_claude,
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
        self._enforce_concurrency_and_quota(mgr, current_user)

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

    def cancel_job(self, job_id: str, current_user: UserModel) -> dict[str, Any]:
        """Cancel a pending or running job belonging to the current user."""
        mgr = self.manager_for_user(current_user)
        try:
            updated = mgr.cancel_job(job_id)
        except FileNotFoundError as exc:
            raise ServiceError(404, str(exc)) from exc
        with self._db_lock:
            with self.db.session_scope() as session:
                self.db.log_activity(
                    session,
                    current_user.id,
                    current_user.username,
                    "job_cancel",
                    f"Hủy job '{job_id}' -> {updated.status}.",
                )
        return updated.model_dump(mode="json")

    def shutdown(self, wait: bool = False) -> None:
        """Gracefully shut down the local background worker pool."""
        self._executor.shutdown(wait=wait, cancel_futures=True)
