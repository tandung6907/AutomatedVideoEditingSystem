"""Per-user Editing Profiles, One-Time Style Learning, Integrity & YAML routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from models import UserModel
from routers.deps import AppContext, get_ctx, require_permission
from schemas.profile import (
    CreateProfileRequest,
    LearnStyleRequest,
    ProfileYamlImportRequest,
)

router = APIRouter(prefix="/api/profiles", tags=["profiles"])


@router.get("")
def get_profiles(
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("dashboard:view")),
) -> dict[str, Any]:
    return ctx.profile_service.list_profiles(current_user)


@router.get("/{profile_name}")
def get_profile_detail(
    profile_name: str,
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("dashboard:view")),
) -> dict[str, Any]:
    return ctx.profile_service.get_profile_detail(profile_name, current_user)


@router.post("/create", status_code=201)
def create_profile(
    payload: CreateProfileRequest,
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("profile:create")),
) -> dict[str, Any]:
    return ctx.profile_service.create_profile(payload, current_user)


@router.post("/learn", status_code=201)
def learn_style_profile(
    payload: LearnStyleRequest,
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("profile:create")),
) -> dict[str, Any]:
    return ctx.profile_service.learn_style_profile(payload, current_user)


@router.get("/{profile_name}/integrity")
def check_profile_integrity(
    profile_name: str,
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("dashboard:view")),
) -> dict[str, Any]:
    return ctx.profile_service.check_integrity(profile_name, current_user)


@router.get("/{profile_name}/yaml")
def export_profile_as_yaml(
    profile_name: str,
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("dashboard:view")),
) -> dict[str, Any]:
    return ctx.profile_service.export_yaml(profile_name, current_user)


@router.post("/import-yaml", status_code=201)
def import_profile_from_yaml(
    payload: ProfileYamlImportRequest,
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("profile:create")),
) -> dict[str, Any]:
    return ctx.profile_service.import_yaml(payload, current_user)


class ProfileRollbackRequest(BaseModel):
    backup_name: str = Field(min_length=1, max_length=200)


@router.get("/{profile_name}/backups")
def list_profile_backups_endpoint(
    profile_name: str,
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("dashboard:view")),
) -> dict[str, Any]:
    return ctx.profile_service.list_backups(profile_name, current_user)


@router.post("/{profile_name}/rollback")
def rollback_profile_endpoint(
    profile_name: str,
    payload: ProfileRollbackRequest,
    ctx: AppContext = Depends(get_ctx),
    current_user: UserModel = Depends(require_permission("profile:create")),
) -> dict[str, Any]:
    return ctx.profile_service.rollback_profile_version(
        profile_name, payload.backup_name, current_user
    )
