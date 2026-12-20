"""Celery task definitions for distributed video editing and TTL media cleanup."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

from config.settings import get_settings
from core.job_manager import JobManager
from core.retention import purge_expired_media
from worker.celery_app import get_celery_app


def _execute_video_job(
    *,
    job_id: str,
    jobs_dir: str,
    output_dir: str,
    profiles_dir: str,
    enable_asr: bool = True,
    use_claude: bool = True,
    auto_repair: bool = True,
) -> dict[str, Any]:
    settings = get_settings()
    mgr = JobManager(
        jobs_dir=Path(jobs_dir),
        output_dir=Path(output_dir),
        profiles_dir=Path(profiles_dir),
        settings=settings,
    )
    cp = mgr.run_job(
        job_id,
        enable_asr=enable_asr,
        use_claude=use_claude,
        auto_repair=auto_repair,
        raise_on_error=True,
    )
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
