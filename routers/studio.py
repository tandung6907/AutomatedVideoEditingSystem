"""Per-user AI Video Studio routes: Analysis, Persistent Memory, EditingPlan & Rough-Cut."""

from __future__ import annotations

import asyncio
import json
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

from core.auth import PERMISSION_LABELS, has_permission
from core.cost_estimator import estimate_video_processing_cost
from models import UserModel
from routers.deps import AppContext, get_ctx, get_current_user_for_media, require_permission
from schemas.analysis import AnalyzeVideoRequest
from schemas.editing import (
    CreateEditingPlanRequest,
    FullRenderRequest,
    FullRenderResponse,
    OneClickEditRequest,
    OneClickEditResponse,
    RoughCutRenderRequest,
    RoughCutRenderResponse,
)
from schemas.memory import MemoryPreferenceRequest
from schemas.quality import QualityInspectRequest
from schemas.timeline import (
    TimelineAiSuggestRequest,
    TimelineAutoCaptionsRequest,
    TimelineCoverRequest,
    TimelineProjectSaveRequest,
    TimelineRenderRequest,
    TimelineRenderResponse,
)

router = APIRouter(prefix="/api", tags=["studio"])


@router.post("/analyze")
def analyze_video_endpoint(
    payload: AnalyzeVideoRequest,
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("export:test")),
) -> dict[str, Any]:
    return ctx.studio_service.analyze_video(payload, current_user)


@router.get("/analyze/history")
def list_analysis_history(
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("dashboard:view")),
) -> dict[str, Any]:
    return ctx.studio_service.list_analysis_history(current_user)


@router.get("/memory")
def get_persistent_memory(
    profile_name: str | None = None,
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("dashboard:view")),
) -> dict[str, Any]:
    return ctx.memory_service.get_memory(current_user=current_user, profile_name=profile_name)


@router.post("/memory/preferences", status_code=201)
def add_memory_preference(
    payload: MemoryPreferenceRequest,
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("profile:create")),
) -> dict[str, Any]:
    return ctx.memory_service.add_preference(payload, current_user)


@router.delete("/memory/preferences/{pref_id}")
def delete_memory_preference(
    pref_id: str,
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("profile:create")),
) -> dict[str, Any]:
    return ctx.memory_service.delete_preference(pref_id, current_user)


@router.post("/plan/create")
def create_editing_plan_endpoint(
    payload: CreateEditingPlanRequest,
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("export:test")),
) -> dict[str, Any]:
    return ctx.studio_service.create_editing_plan(payload, current_user)


@router.post("/editor/rough-cut", response_model=RoughCutRenderResponse)
def render_rough_cut_endpoint(
    payload: RoughCutRenderRequest,
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("export:test")),
) -> RoughCutRenderResponse:
    return ctx.studio_service.render_rough_cut(payload, current_user)


@router.post("/editor/render", response_model=FullRenderResponse)
def render_full_video_endpoint(
    payload: FullRenderRequest,
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("export:test")),
) -> FullRenderResponse:
    return ctx.studio_service.render_full_video(payload, current_user)


@router.post("/editor/one-click", response_model=OneClickEditResponse)
def one_click_edit_endpoint(
    payload: OneClickEditRequest,
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("export:test")),
) -> OneClickEditResponse:
    return ctx.studio_service.one_click_edit(payload, current_user)


@router.post("/qc/inspect")
def inspect_quality_endpoint(
    payload: QualityInspectRequest,
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("dashboard:view")),
) -> dict[str, Any]:
    return ctx.studio_service.inspect_quality(payload, current_user)


class CostEstimateRequest(BaseModel):
    video_path: str | None = None
    duration_sec: float = Field(default=30.0, ge=0.5, le=7200.0)
    target_aspect_ratio: str = "9:16"
    enable_asr: bool = True
    use_claude: bool = True
    preview: bool = False


@router.post("/editor/estimate-cost")
def estimate_cost_endpoint(
    payload: CostEstimateRequest,
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("dashboard:view")),
) -> dict[str, Any]:
    dur = float(payload.duration_sec)
    if payload.video_path and payload.video_path.strip():
        try:
            resolved = ctx.workspace_service.resolve_video_path(payload.video_path, current_user)
            meta = ctx.studio_service.video_analyzer.probe_metadata(resolved)
            if meta.duration_sec > 0:
                dur = meta.duration_sec
        except Exception:
            pass
    return estimate_video_processing_cost(
        dur,
        target_aspect_ratio=payload.target_aspect_ratio,
        enable_asr=payload.enable_asr,
        use_claude=payload.use_claude,
        preview=payload.preview,
    )


class QuickEditRequest(BaseModel):
    operation: str = Field(min_length=1, max_length=40)
    video_path: str = Field(default="", max_length=500)
    input_paths: list[str] = Field(default_factory=list)
    params: dict[str, Any] = Field(default_factory=dict)


class AIEditRequest(BaseModel):
    video_path: str = Field(default="", max_length=500)
    prompt: str = Field(min_length=2, max_length=2000)
    target_aspect_ratio: str = Field(default="9:16", max_length=16)
    profile_name: str = Field(default="sample_viral_tiktok", max_length=80)
    visual_mode: str = Field(default="auto", max_length=32)
    enable_voiceover: bool = True
    preview: bool = False
    auto_export: bool = False
    dry_run: bool = False


@router.get("/studio/ai-status")
def get_studio_ai_status(
    ctx: AppContext = Depends(get_ctx),
    _current_user: UserModel = Depends(require_permission("dashboard:view")),
) -> dict[str, Any]:
    return ctx.studio_service.get_ai_status()


@router.post("/studio/quick-edit")
def run_studio_quick_edit(
    payload: QuickEditRequest,
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("export:test")),
) -> dict[str, Any]:
    return ctx.studio_service.run_quick_edit(
        operation=payload.operation,
        video_path=payload.video_path,
        input_paths=payload.input_paths,
        params=payload.params,
        current_user=current_user,
    )


@router.post("/studio/ai-edit")
def run_studio_ai_edit(
    payload: AIEditRequest,
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("export:test")),
) -> dict[str, Any]:
    return ctx.studio_service.run_ai_prompt_edit(
        video_path=payload.video_path,
        prompt=payload.prompt,
        target_aspect_ratio=payload.target_aspect_ratio,
        profile_name=payload.profile_name,
        visual_mode=payload.visual_mode,
        enable_voiceover=payload.enable_voiceover,
        preview=payload.preview,
        auto_export=payload.auto_export,
        dry_run=payload.dry_run,
        current_user=current_user,
    )


@router.post("/studio/timeline/render", response_model=TimelineRenderResponse)
def render_manual_timeline_endpoint(
    payload: TimelineRenderRequest,
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("export:test")),
) -> TimelineRenderResponse:
    return ctx.studio_service.render_manual_timeline(payload, current_user)


@router.post("/studio/timeline/render-async", status_code=202)
def render_manual_timeline_async_endpoint(
    payload: TimelineRenderRequest,
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("export:test")),
) -> dict[str, Any]:
    return ctx.studio_service.start_manual_timeline_render_async(payload, current_user)


@router.get("/studio/timeline/render-jobs/{render_id}")
def get_timeline_render_job_endpoint(
    render_id: str,
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("dashboard:view")),
) -> dict[str, Any]:
    return ctx.studio_service.get_timeline_render_job(render_id, current_user)


@router.get("/studio/timeline/render-jobs/{render_id}/events")
async def stream_timeline_render_events_endpoint(
    render_id: str,
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(get_current_user_for_media),
) -> StreamingResponse:
    if not has_permission(current_user.role, "dashboard:view"):
        raise HTTPException(
            status_code=403,
            detail=f"Không có quyền: {PERMISSION_LABELS.get('dashboard:view', 'dashboard:view')}",
        )
    # Validate job existence & ownership before opening stream
    ctx.studio_service.get_timeline_render_job(render_id, current_user)

    async def _event_gen():
        last_key = None
        for _ in range(900):  # up to ~4.5 minutes
            try:
                job = ctx.studio_service.get_timeline_render_job(render_id, current_user)
            except Exception:
                break
            cur_key = (job.get("status"), job.get("progress_pct"), job.get("message"))
            if cur_key != last_key:
                last_key = cur_key
                yield f"data: {json.dumps(job, ensure_ascii=False)}\n\n"
            if job.get("status") in ("completed", "failed", "cancelled"):
                break
            await asyncio.sleep(0.3)

    return StreamingResponse(
        _event_gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/studio/timeline/render-jobs/{render_id}/cancel")
def cancel_timeline_render_job_endpoint(
    render_id: str,
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("export:test")),
) -> dict[str, Any]:
    return ctx.studio_service.cancel_timeline_render_job(render_id, current_user)


@router.post("/studio/timeline/ai-suggest")
def suggest_timeline_edits_endpoint(
    payload: TimelineAiSuggestRequest,
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("dashboard:view")),
) -> dict[str, Any]:
    return ctx.studio_service.suggest_timeline_edits(payload, current_user)


@router.get("/studio/timeline/thumbnails")
def get_timeline_thumbnails_endpoint(
    path: str = Query(..., min_length=1, max_length=500),
    frames: int = Query(default=10, ge=2, le=20),
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(get_current_user_for_media),
) -> FileResponse:
    if not has_permission(current_user.role, "dashboard:view"):
        raise HTTPException(
            status_code=403,
            detail=f"Không có quyền: {PERMISSION_LABELS.get('dashboard:view', 'dashboard:view')}",
        )
    strip_path = ctx.studio_service.get_timeline_filmstrip(path, current_user, frames=frames)
    return FileResponse(path=str(strip_path), media_type="image/jpeg")


@router.get("/studio/timeline/assets")
def get_timeline_assets_endpoint(
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("dashboard:view")),
) -> dict[str, Any]:
    return ctx.studio_service.get_timeline_assets(current_user)


@router.get("/studio/timeline/waveform")
def get_timeline_waveform_endpoint(
    path: str = Query(..., min_length=1, max_length=500),
    bins: int = Query(default=240, ge=32, le=600),
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(get_current_user_for_media),
) -> dict[str, Any]:
    if not has_permission(current_user.role, "dashboard:view"):
        raise HTTPException(
            status_code=403,
            detail=f"Không có quyền: {PERMISSION_LABELS.get('dashboard:view', 'dashboard:view')}",
        )
    return ctx.studio_service.get_media_waveform(path, current_user, bins=bins)


@router.post("/studio/timeline/auto-captions")
def generate_auto_captions_endpoint(
    payload: TimelineAutoCaptionsRequest,
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("export:test")),
) -> dict[str, Any]:
    return ctx.studio_service.generate_auto_captions(payload, current_user)


@router.post("/studio/timeline/cover")
def extract_cover_endpoint(
    payload: TimelineCoverRequest,
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("export:test")),
) -> dict[str, Any]:
    return ctx.studio_service.extract_cover_image(payload, current_user)


@router.post("/studio/overlay/upload", status_code=201)
async def upload_overlay_image_endpoint(
    file: UploadFile = File(...),
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("export:test")),
) -> dict[str, Any]:
    try:
        content = await file.read()
        return ctx.workspace_service.save_uploaded_overlay(
            file.filename or "overlay.png", content, current_user
        )
    finally:
        await file.close()


@router.post("/studio/audio/upload", status_code=201)
async def upload_voiceover_audio_endpoint(
    file: UploadFile = File(...),
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("export:test")),
) -> dict[str, Any]:
    try:
        content = await file.read()
        return ctx.workspace_service.save_uploaded_audio(
            file.filename or "voiceover.webm", content, current_user
        )
    finally:
        await file.close()


@router.get("/studio/timeline/projects")
def list_timeline_projects_endpoint(
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("dashboard:view")),
) -> dict[str, Any]:
    return ctx.studio_service.list_timeline_projects(current_user)


@router.post("/studio/timeline/projects", status_code=201)
def save_timeline_project_endpoint(
    payload: TimelineProjectSaveRequest,
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("export:test")),
) -> dict[str, Any]:
    return ctx.studio_service.save_timeline_project(payload, current_user)


@router.get("/studio/timeline/projects/{project_id}")
def get_timeline_project_endpoint(
    project_id: str,
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("dashboard:view")),
) -> dict[str, Any]:
    return ctx.studio_service.get_timeline_project(project_id, current_user)


@router.delete("/studio/timeline/projects/{project_id}")
def delete_timeline_project_endpoint(
    project_id: str,
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("export:test")),
) -> dict[str, Any]:
    return ctx.studio_service.delete_timeline_project(project_id, current_user)
