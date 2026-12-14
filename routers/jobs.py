"""Per-user Batch Processing, Async Background Jobs, SSE Progress & Resumable Checkpoint routes."""

from __future__ import annotations

import json
import time
from typing import Any, Iterator

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from models import UserModel
from routers.deps import AppContext, get_ctx, require_permission
from schemas.editing import OneClickEditRequest
from schemas.jobs import BatchRunRequest

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


@router.get("")
def list_jobs_endpoint(
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("dashboard:view")),
) -> dict[str, Any]:
    return ctx.job_service.list_jobs(current_user)


@router.get("/{job_id}")
def get_job_endpoint(
    job_id: str,
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("dashboard:view")),
) -> dict[str, Any]:
    return ctx.job_service.get_job(job_id, current_user)


@router.get("/{job_id}/events")
def stream_job_progress_sse(
    job_id: str,
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("dashboard:view")),
) -> StreamingResponse:
    """Stream real-time Server-Sent Events (SSE) for a job's progress until completion."""
    # Validate job exists and belongs to current_user upfront
    initial = ctx.job_service.get_job(job_id, current_user)

    def _event_stream() -> Iterator[str]:
        yield f"data: {json.dumps(initial, ensure_ascii=False)}\n\n"
        if initial.get("status") in ("completed", "failed"):
            return
        for _ in range(240):
            time.sleep(0.5)
            state = ctx.job_service.get_job(job_id, current_user)
            yield f"data: {json.dumps(state, ensure_ascii=False)}\n\n"
            if state.get("status") in ("completed", "failed"):
                return

    return StreamingResponse(_event_stream(), media_type="text/event-stream")


@router.post("/one-click-async", status_code=202)
def one_click_async_endpoint(
    payload: OneClickEditRequest,
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("export:test")),
) -> dict[str, Any]:
    return ctx.job_service.start_one_click_async(payload, current_user)


@router.post("/batch-async", status_code=202)
def run_batch_async_endpoint(
    payload: BatchRunRequest,
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("export:test")),
) -> dict[str, Any]:
    return ctx.job_service.start_batch_async(payload, current_user)


@router.post("/batch")
def run_batch_endpoint(
    payload: BatchRunRequest,
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("export:test")),
) -> dict[str, Any]:
    return ctx.job_service.run_batch(payload, current_user)


@router.post("/{job_id}/resume")
def resume_job_endpoint(
    job_id: str,
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("export:test")),
) -> dict[str, Any]:
    return ctx.job_service.resume_job(job_id, current_user)
