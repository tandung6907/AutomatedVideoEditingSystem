"""Lazy Celery application configured from REDIS_URL for distributed video rendering workers."""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from config.settings import get_settings


@lru_cache(maxsize=1)
def get_celery_app() -> Any:
    """Create and configure the Celery singleton lazily (never imported on lightweight web boot).

    Cached so the web dispatcher and the worker share one app instance and its task registry.
    """
    from celery import Celery  # type: ignore[import-not-found]

    settings = get_settings()
    broker_url = settings.redis_url.strip() or "redis://localhost:6379/0"
    app = Celery("framemint_worker", broker=broker_url, backend=broker_url)
    app.conf.update(
        task_serializer="json",
        accept_content=["json"],
        result_serializer="json",
        timezone="UTC",
        enable_utc=True,
        task_acks_late=True,
        worker_prefetch_multiplier=1,
        task_soft_time_limit=900,
        task_time_limit=1200,
    )
    return app
