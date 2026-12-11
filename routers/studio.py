"""Per-user AI Video Studio routes: Analysis, Persistent Memory, EditingPlan & Rough-Cut."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from models import UserModel
from routers.deps import AppContext, get_ctx, require_permission
from schemas.analysis import AnalyzeVideoRequest
from schemas.editing import (
    CreateEditingPlanRequest,
    RoughCutRenderRequest,
    RoughCutRenderResponse,
)
from schemas.memory import MemoryPreferenceRequest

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
