"""Celery task definitions for distributed video editing and TTL media cleanup."""

from __future__ import annotations

import logging
from functools import lru_cache
from pathlib import Path
from typing import Any

from config.settings import get_settings
from core.cost_estimator import estimate_video_processing_cost
from core.database import DatabaseManager
from core.email_service import EmailService
from core.job_manager import JobManager
from core.quota import QuotaManager
from core.retention import purge_expired_media
from core.storage import StorageService
from core.video_analyzer import VideoAnalyzer
from worker.celery_app import get_celery_app

logger = logging.getLogger(__name__)


def _execute_video_job(
    *,
    job_id: str,
    jobs_dir: str,
    output_dir: str,
    profiles_dir: str,
    enable_asr: bool = True,
    use_claude: bool = True,
    auto_repair: bool = True,
    user_id: int | None = None,
    username: str = "",
    user_email: str = "",
    full_name: str = "",
    title_prefix: str = "One-Click AI",
) -> dict[str, Any]:
    settings = get_settings()
    storage = StorageService(settings=settings)
    analyzer = VideoAnalyzer(settings=settings)
    mgr = JobManager(
        jobs_dir=Path(jobs_dir),
        output_dir=Path(output_dir),
        profiles_dir=Path(profiles_dir),
        settings=settings,
        video_analyzer=analyzer,
    )
    cp = mgr.run_job(
        job_id,
        enable_asr=enable_asr,
        use_claude=use_claude,
        auto_repair=auto_repair,
        raise_on_error=True,
    )

    if cp.status == "completed":
        rec_path = cp.exported_path or cp.rendered_path or ""
        p = Path(rec_path) if rec_path else None
        if storage.is_s3_enabled and p and p.is_file():
            try:
                owner_tag = f"user_{user_id}" if user_id is not None else "shared"
                s3_uri = storage.upload_file(p, f"outputs/{owner_tag}/{p.name}")
                logger.info("Uploaded Celery render %s to %s", p.name, s3_uri)
            except Exception as exc:
                logger.warning("Failed to sync render %s to S3: %s", p.name, exc)

        if user_id is not None and p:
            size = p.stat().st_size if p.is_file() else 0
            dur_sec = 0.0
            try:
                dur_sec = float(analyzer.probe_metadata(p).duration_sec) if p.is_file() else 0.0
            except Exception:
                dur_sec = 0.0

            cost_info = estimate_video_processing_cost(
                max(1.0, dur_sec),
                target_aspect_ratio=cp.target_aspect_ratio,
                enable_asr=enable_asr,
                use_claude=use_claude,
                preview=cp.preview,
            )
            try:
                db = DatabaseManager(settings.resolved_database_url)
                quota_manager = QuotaManager(db=db, settings=settings)
                quota_manager.record_usage(
                    user_id=user_id,
                    job_id=cp.job_id,
                    action=title_prefix.lower().replace(" ", "_"),
                    video_duration_sec=dur_sec,
                    estimated_cost_usd=float(cost_info["total_estimated_usd"]),
                )
                with db.session_scope() as session:
                    db.add_exported_video(
                        session,
                        user_id=user_id,
                        username=username or f"user_{user_id}",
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
                    db.log_activity(
                        session,
                        user_id,
                        username or f"user_{user_id}",
                        "one_click_celery",
                        f"Celery job {cp.job_id} ({cp.status}, QC {cp.qc_score}%).",
                    )
            except Exception as exc:
                logger.warning("Failed to record Celery job %s in DB: %s", cp.job_id, exc)

            if user_email and "@" in user_email:
                try:
                    EmailService(settings=settings).send_job_completed_email(
                        to_email=user_email,
                        full_name=full_name or username,
                        job_id=cp.job_id,
                        filename=p.name,
                        qc_score=cp.qc_score,
                    )
                except Exception as exc:
                    logger.debug("Celery job completion email skipped: %s", exc)

    return cp.model_dump(mode="json")


@lru_cache(maxsize=1)
def register_tasks() -> tuple[Any, Any]:
    """Register Celery tasks once on the shared Celery app (web dispatcher + worker boot)."""
    celery_app = get_celery_app()

    @celery_app.task(
        name="framemint.run_video_job",
        bind=True,
        autoretry_for=(RuntimeError, OSError),
        retry_backoff=True,
        max_retries=2,
    )
    def run_video_job_task(_self: Any, payload: dict[str, Any]) -> dict[str, Any]:
        return _execute_video_job(**payload)

    @celery_app.task(name="framemint.cleanup_expired_media")
    def cleanup_expired_media_task() -> dict[str, Any]:
        settings = get_settings()
        return purge_expired_media(
            [settings.input_dir, settings.output_dir],
            max_age_days=settings.media_retention_days,
        )

    return run_video_job_task, cleanup_expired_media_task
