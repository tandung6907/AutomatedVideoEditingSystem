"""Shared FastAPI router dependencies, AppContext, and JWT/RBAC guards."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from fastapi import Depends, HTTPException, Query, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from claude_integration.claude_client import ClaudeClient
from config.settings import Settings
from core.auth import AuthError, PERMISSION_LABELS, decode_access_token, has_permission
from core.database import DatabaseManager
from core.email_service import EmailService
from core.export_manager import ExportManager
from core.quota import QuotaManager
from core.rate_limiter import RateLimiter
from core.storage import StorageService
from memory.memory_store import MemoryStore
from models import UserModel
from services import (
    AuthService,
    JobService,
    MemoryService,
    ProfileService,
    StudioService,
    VideoHistoryService,
    WorkspaceService,
)

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass
class AppContext:
    """Application-scoped dependency container stored on app.state.ctx."""

    settings: Settings
    db: DatabaseManager
    claude_client: ClaudeClient
    export_manager: ExportManager
    memory_store: MemoryStore
    rate_limiter: RateLimiter
    auth_service: AuthService
    workspace_service: WorkspaceService
    video_history_service: VideoHistoryService
    profile_service: ProfileService
    memory_service: MemoryService
    studio_service: StudioService
    job_service: JobService | None = None
    email_service: EmailService | None = None
    quota_manager: QuotaManager | None = None
    storage_service: StorageService | None = None


def get_ctx(request: Request) -> AppContext:
    """Retrieve the AppContext attached to FastAPI app.state."""
    return request.app.state.ctx


def _authenticate_token(token_str: str, ctx: AppContext) -> UserModel:
    try:
        payload = decode_access_token(token_str, ctx.settings)
    except AuthError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc

    sub = payload.get("sub")
    try:
        user_id = int(sub)
    except (TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=401, detail="Token không chứa thông tin người dùng hợp lệ."
        ) from exc

    user = ctx.auth_service.get_user_by_id(user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="Tài khoản không còn tồn tại.")
    if not user.is_active:
        raise HTTPException(
            status_code=403,
            detail="Tài khoản của bạn đã bị khóa bởi Quản trị viên.",
        )
    token_ver = payload.get("ver")
    current_ver = int(getattr(user, "token_version", 1) or 1)
    if token_ver is not None and int(token_ver) != current_ver:
        raise HTTPException(
            status_code=401,
            detail="Phiên đăng nhập đã bị thu hồi. Vui lòng đăng nhập lại.",
        )
    return user


def get_current_user(
    ctx: AppContext = Depends(get_ctx),
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> UserModel:
    """Validate Bearer JWT token and return active UserModel."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=401,
            detail="Yêu cầu đăng nhập (thiếu Bearer JWT token).",
        )
    return _authenticate_token(credentials.credentials, ctx)


def get_current_user_for_media(
    ctx: AppContext = Depends(get_ctx),
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    token: str | None = Query(default=None),
) -> UserModel:
    """Authenticate media streaming via Bearer header or ?token= query parameter."""
    raw_token = ""
    if credentials is not None and credentials.scheme.lower() == "bearer":
        raw_token = credentials.credentials
    elif token and token.strip():
        raw_token = token.strip()

    if not raw_token:
        raise HTTPException(status_code=401, detail="Yêu cầu đăng nhập để phát video.")
    return _authenticate_token(raw_token, ctx)


def require_permission(permission: str) -> Callable[[UserModel], UserModel]:
    """Build an RBAC dependency checking that the active user holds `permission`."""

    def _checker(current_user: UserModel = Depends(get_current_user)) -> UserModel:
        if not has_permission(current_user.role, permission):
            label = PERMISSION_LABELS.get(permission, permission)
            raise HTTPException(
                status_code=403,
                detail=(
                    f"Tài khoản '{current_user.username}' (vai trò: {current_user.role}) "
                    f"không có quyền thực hiện thao tác: {label}."
                ),
            )
        return current_user

    return _checker
