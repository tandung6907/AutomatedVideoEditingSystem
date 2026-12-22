"""Workspace files, Local Auto-Export config, Video Upload/History, and Media Streaming routes."""

from __future__ import annotations

import mimetypes
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from core.auth import PERMISSION_LABELS, has_permission
from models import UserModel
from routers.deps import AppContext, get_ctx, get_current_user_for_media, require_permission
from schemas.export import ExportConfigRequest, ExportConfigResponse, ExportTestResponse
from schemas.video import EditingVideoCreateRequest, ExportedVideoCreateRequest

router = APIRouter(prefix="/api", tags=["workspace"])


@router.get("/config/export-dir", response_model=ExportConfigResponse)
def get_export_dir_config(
    ctx: AppContext = Depends(get_ctx),
    _current_user: UserModel = Depends(require_permission("dashboard:view")),
) -> ExportConfigResponse:
    return ctx.workspace_service.get_export_dir_config()


@router.post("/config/export-dir", response_model=ExportConfigResponse)
def update_export_dir_config(
    payload: ExportConfigRequest,
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("export:config")),
) -> ExportConfigResponse:
    return ctx.workspace_service.update_export_dir_config(payload, current_user)


@router.post("/config/export-dir/browse")
def browse_export_dir_config(
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("export:config")),
) -> dict[str, Any]:
    return ctx.workspace_service.browse_export_dir(current_user)


@router.post("/export/test", response_model=ExportTestResponse)
def test_local_export(
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("export:test")),
) -> ExportTestResponse:
    return ctx.workspace_service.run_export_test(current_user)


class SaveLocalExportRequest(BaseModel):
    video_path: str = Field(min_length=1, max_length=500)
    target_dir: str | None = Field(default=None, max_length=500)
    filename: str | None = Field(default=None, max_length=255)


@router.post("/export/save-local")
def save_video_to_local_export(
    payload: SaveLocalExportRequest,
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("export:config")),
) -> dict[str, Any]:
    return ctx.workspace_service.save_video_to_local_dir(
        video_path=payload.video_path,
        target_dir=payload.target_dir,
        filename=payload.filename,
        current_user=current_user,
    )


@router.get("/workspace/files")
def get_workspace_files(
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("dashboard:view")),
) -> dict[str, Any]:
    return ctx.workspace_service.get_workspace_files(current_user)


@router.post("/videos/upload", status_code=201)
async def upload_input_video(
    file: UploadFile = File(...),
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("export:test")),
) -> dict[str, Any]:
    try:
        return await ctx.workspace_service.save_uploaded_video_stream(
            filename=file.filename or "upload.mp4",
            upload_file=file,
            current_user=current_user,
        )
    finally:
        await file.close()


@router.delete("/videos/file")
def delete_user_video_file(
    path: str = Query(..., min_length=1, max_length=500),
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("export:test")),
) -> dict[str, Any]:
    return ctx.workspace_service.delete_user_file(path, current_user)


@router.get("/account/quota")
def get_my_quota(
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("dashboard:view")),
) -> dict[str, Any]:
    if ctx.quota_manager is None:
        return {"unlimited": True}
    return ctx.quota_manager.get_user_quota_status(current_user)


@router.delete("/account/data")
def delete_my_account_data(
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("dashboard:view")),
) -> dict[str, Any]:
    return ctx.workspace_service.delete_user_account_data(current_user)


class PresignUploadRequest(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    content_type: str = Field(default="video/mp4", max_length=120)


@router.post("/storage/presign-upload")
def presign_storage_upload(
    payload: PresignUploadRequest,
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("export:test")),
) -> dict[str, Any]:
    return ctx.workspace_service.presign_upload(
        payload.filename, payload.content_type, current_user
    )


@router.get("/storage/presign-download")
def presign_storage_download(
    object_key: str = Query(..., min_length=1, max_length=500),
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("dashboard:view")),
) -> dict[str, Any]:
    return ctx.workspace_service.presign_download(object_key, current_user)


@router.get("/videos/editing")
def list_editing_videos(
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("dashboard:view")),
) -> dict[str, Any]:
    return ctx.video_history_service.list_editing_videos(current_user)


@router.post("/videos/editing", status_code=201)
def create_editing_video(
    payload: EditingVideoCreateRequest,
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("export:test")),
) -> dict[str, Any]:
    return ctx.video_history_service.add_editing_video(payload, current_user)


@router.get("/videos/exported")
def list_exported_videos(
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("dashboard:view")),
) -> dict[str, Any]:
    return ctx.video_history_service.list_exported_videos(current_user)


@router.post("/videos/exported", status_code=201)
def create_exported_video(
    payload: ExportedVideoCreateRequest,
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("export:test")),
) -> dict[str, Any]:
    return ctx.video_history_service.add_exported_video(payload, current_user)


@router.get("/media/stream")
def stream_media_file(
    path: str = Query(..., min_length=1, max_length=500),
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(get_current_user_for_media),
) -> FileResponse:
    if not has_permission(current_user.role, "dashboard:view"):
        raise HTTPException(
            status_code=403,
            detail=f"Không có quyền: {PERMISSION_LABELS.get('dashboard:view', 'dashboard:view')}",
        )
    resolved = ctx.workspace_service.resolve_streamable_media(path, current_user)
    media_type, _ = mimetypes.guess_type(str(resolved))
    return FileResponse(
        path=str(resolved),
        media_type=media_type or "video/mp4",
        filename=resolved.name,
    )


class OpenFolderRequest(BaseModel):
    path: str = Field(default="", max_length=500)


@router.get("/system/diagnostics")
def get_system_diagnostics_endpoint(
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("dashboard:view")),
) -> dict[str, Any]:
    return ctx.workspace_service.get_system_diagnostics(current_user)


@router.post("/system/cache/cleanup")
def cleanup_user_cache_endpoint(
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("export:test")),
) -> dict[str, Any]:
    return ctx.workspace_service.cleanup_user_cache(current_user)


@router.post("/workspace/open-folder")
def open_local_folder_endpoint(
    payload: OpenFolderRequest,
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("dashboard:view")),
) -> dict[str, Any]:
    return ctx.workspace_service.open_local_folder(payload.path, current_user)
