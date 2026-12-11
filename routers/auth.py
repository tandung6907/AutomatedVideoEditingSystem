"""Authentication routes: Register, Login, and Current User with rate limiting."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from core.auth import user_to_public_dict
from models import UserModel
from routers.deps import AppContext, get_ctx, get_current_user
from schemas.auth import AuthTokenResponse, LoginRequest, RegisterRequest, UserPublic

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "").strip()
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


@router.post("/register", status_code=201, response_model=AuthTokenResponse)
def register_user(
    payload: RegisterRequest,
    request: Request,
    ctx: AppContext = Depends(get_ctx),
) -> AuthTokenResponse:
    ctx.rate_limiter.check(
        f"register:{_client_ip(request)}",
        ctx.settings.auth_rate_limit_per_minute,
    )
    return ctx.auth_service.register_user(payload)


@router.post("/login", response_model=AuthTokenResponse)
def login_user(
    payload: LoginRequest,
    request: Request,
    ctx: AppContext = Depends(get_ctx),
) -> AuthTokenResponse:
    ctx.rate_limiter.check(
        f"login:{_client_ip(request)}",
        ctx.settings.auth_rate_limit_per_minute,
    )
    return ctx.auth_service.login_user(payload)


@router.get("/me", response_model=UserPublic)
def get_me(current_user: UserModel = Depends(get_current_user)) -> UserPublic:
    return UserPublic(**user_to_public_dict(current_user))
