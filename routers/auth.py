"""Authentication routes: Register, Login, and Current User."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from core.auth import user_to_public_dict
from models import UserModel
from routers.deps import AppContext, get_ctx, get_current_user
from schemas.auth import AuthTokenResponse, LoginRequest, RegisterRequest, UserPublic

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", status_code=201, response_model=AuthTokenResponse)
def register_user(
    payload: RegisterRequest,
    ctx: AppContext = Depends(get_ctx),
) -> AuthTokenResponse:
    return ctx.auth_service.register_user(payload)


@router.post("/login", response_model=AuthTokenResponse)
def login_user(
    payload: LoginRequest,
    ctx: AppContext = Depends(get_ctx),
) -> AuthTokenResponse:
    return ctx.auth_service.login_user(payload)


@router.get("/me", response_model=UserPublic)
def get_me(current_user: UserModel = Depends(get_current_user)) -> UserPublic:
    return UserPublic(**user_to_public_dict(current_user))
