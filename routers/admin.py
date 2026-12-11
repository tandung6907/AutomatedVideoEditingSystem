"""Admin RBAC user management and Audit Log routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from models import UserModel
from routers.deps import AppContext, get_ctx, require_permission
from schemas.auth import UpdateUserRoleRequest, UpdateUserStatusRequest

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/users")
def admin_list_users(
    ctx: AppContext = Depends(get_ctx),
    _admin_user: UserModel = Depends(require_permission("users:manage")),
) -> dict[str, Any]:
    return ctx.auth_service.list_users()


@router.patch("/users/{user_id}/role")
def admin_update_user_role(
    user_id: int,
    payload: UpdateUserRoleRequest,
    ctx: AppContext = Depends(get_ctx),
    admin_user: UserModel = Depends(require_permission("users:manage")),
) -> dict[str, Any]:
    return ctx.auth_service.update_user_role(user_id, payload.role, admin_user)


@router.patch("/users/{user_id}/status")
def admin_update_user_status(
    user_id: int,
    payload: UpdateUserStatusRequest,
    ctx: AppContext = Depends(get_ctx),
    admin_user: UserModel = Depends(require_permission("users:manage")),
) -> dict[str, Any]:
    return ctx.auth_service.update_user_status(user_id, payload.is_active, admin_user)


@router.get("/audit-logs")
def admin_get_audit_logs(
    limit: int = 50,
    ctx: AppContext = Depends(get_ctx),
    _admin_user: UserModel = Depends(require_permission("users:manage")),
) -> dict[str, Any]:
    return ctx.auth_service.get_audit_logs(limit=limit)
