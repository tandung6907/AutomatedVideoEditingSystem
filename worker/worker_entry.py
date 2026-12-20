"""Celery worker entry point.

Run with:  celery -A worker.worker_entry worker --loglevel=info --concurrency=2

`celery -A` needs a module exposing a Celery *instance* (it does not call factory
functions), and the tasks must be registered on that same instance, otherwise the
worker rejects `framemint.run_video_job` as an unregistered task.
"""

from __future__ import annotations

from worker.celery_app import get_celery_app
from worker.tasks import register_tasks

register_tasks()
app = get_celery_app()
