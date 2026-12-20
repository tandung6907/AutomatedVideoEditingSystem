"""Per-user Batch Processing, Async Background Jobs, SSE Progress & Resumable Checkpoint routes."""

from __future__ import annotations

import asyncio
import json
import time
from typing import Any, AsyncIterator

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse

from models import UserModel
from routers.deps import AppContext, get_ctx, require_permission
from schemas.editing import OneClickEditRequest
from schemas.jobs import BatchRunRequest

router = APIRouter(prefix="/api/jobs", tags=["jobs"])

_SSE_TERMINAL_STATES = ("completed", "failed", "cancelled")
_SSE_POLL_INTERVAL_SEC = 0.5
_SSE_HEARTBEAT_INTERVAL_SEC = 15.0
_SSE_MAX_DURATION_SEC = 3600.0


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
async def stream_job_progress_sse(
    job_id: str,
    request: Request,
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("dashboard:view")),
) -> StreamingResponse:
    """Stream real-time Server-Sent Events (SSE) asynchronously with heartbeats until completion."""
    # Validate job exists and belongs to current_user upfront
    initial = ctx.job_service.get_job(job_id, current_user)

    async def _event_stream() -> AsyncIterator[str]:
        last_payload = json.dumps(initial, ensure_ascii=False)
        yield f"data: {last_payload}\n\n"
        if initial.get("status") in _SSE_TERMINAL_STATES:
            return

        started = time.monotonic()
        last_emit = started
        while (time.monotonic() - started) < _SSE_MAX_DURATION_SEC:
            if await request.is_disconnected():
                return
            await asyncio.sleep(_SSE_POLL_INTERVAL_SEC)
            state = ctx.job_service.get_job(job_id, current_user)
            encoded = json.dumps(state, ensure_ascii=False)
            now = time.monotonic()
            if encoded != last_payload:
                last_payload = encoded
                last_emit = now
                yield f"data: {encoded}\n\n"
            elif (now - last_emit) >= _SSE_HEARTBEAT_INTERVAL_SEC:
                last_emit = now
                yield ": keep-alive\n\n"
            if state.get("status") in _SSE_TERMINAL_STATES:
                return

    return StreamingResponse(
        _event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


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


@router.post("/{job_id}/cancel")
def cancel_job_endpoint(
    job_id: str,
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("export:test")),
) -> dict[str, Any]:
    return ctx.job_service.cancel_job(job_id, current_user)
