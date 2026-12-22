"""Authentication routes: Register, Real Email OTP Verify, Login, Terms & Current User."""

from __future__ import annotations

import html
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from sqlalchemy import select

from core.auth import create_access_token, user_to_public_dict
from models import UserModel
from routers.deps import AppContext, get_ctx, get_current_user
from schemas.auth import (
    AuthTokenResponse,
    LoginRequest,
    RegisterRequest,
    ResendVerificationRequest,
    UserPublic,
    VerifyEmailRequest,
)

router = APIRouter(tags=["auth"])


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "").strip()
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


@router.post("/api/auth/register", status_code=201, response_model=AuthTokenResponse)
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


@router.post("/api/auth/verify-email", response_model=AuthTokenResponse)
def verify_email_post(
    payload: VerifyEmailRequest,
    request: Request,
    ctx: AppContext = Depends(get_ctx),
) -> AuthTokenResponse:
    ctx.rate_limiter.check(
        f"verify:{_client_ip(request)}",
        ctx.settings.auth_rate_limit_per_minute,
    )
    return ctx.auth_service.verify_email(str(payload.email), payload.code)


@router.get("/api/auth/verify-email", response_model=None)
def verify_email_link(
    request: Request,
    email: str = Query(..., min_length=3),
    code: str = Query(..., min_length=6, max_length=6),
    ctx: AppContext = Depends(get_ctx),
) -> HTMLResponse | AuthTokenResponse:
    result = ctx.auth_service.verify_email(email, code)
    accept = request.headers.get("accept", "").lower()
    if "text/html" in accept:
        safe_email = html.escape(str(result.user.email))
        body = (
            "<!DOCTYPE html><html lang='vi'><head><meta charset='utf-8'/>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'/>"
            "<title>Xác thực email thành công - Framemint</title>"
            "<style>body{margin:0;min-height:100vh;display:grid;place-items:center;"
            "background:#f7f6f3;font-family:Inter,system-ui,sans-serif;color:#18181b;padding:24px;}"
            ".card{max-width:440px;width:100%;background:#fff;border:1px solid #e7e5e0;"
            "border-radius:20px;padding:32px;text-align:center;box-shadow:0 16px 40px rgba(24,24,27,.06);}"
            ".badge{display:inline-flex;align-items:center;justify-content:center;width:52px;height:52px;"
            "border-radius:14px;background:#eeecfc;color:#5b4ee6;font-size:24px;font-weight:700;margin-bottom:16px;}"
            "h1{font-size:20px;margin:0 0 8px;}p{color:#6b7280;font-size:14px;line-height:1.6;margin:0 0 24px;}"
            "a.btn{display:inline-block;background:#5b4ee6;color:#fff;text-decoration:none;font-weight:600;"
            "padding:12px 24px;border-radius:12px;font-size:14px;}</style></head>"
            f"<body><div class='card'><div class='badge'>✓</div>"
            f"<h1>Email đã được xác thực!</h1>"
            f"<p>Tài khoản <strong>{safe_email}</strong> đã kích hoạt thành công trên Framemint.</p>"
            f"<a class='btn' href='/'>Mở Framemint Studio</a></div></body></html>"
        )
        return HTMLResponse(content=body, status_code=200)
    return result


@router.post("/api/auth/resend-verification")
def resend_verification(
    payload: ResendVerificationRequest,
    request: Request,
    ctx: AppContext = Depends(get_ctx),
) -> dict[str, Any]:
    ctx.rate_limiter.check(
        f"resend:{_client_ip(request)}",
        max(5, ctx.settings.auth_rate_limit_per_minute // 3),
    )
    return ctx.auth_service.resend_verification(str(payload.email))


@router.post("/api/auth/login", response_model=AuthTokenResponse)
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


@router.post("/api/auth/local-login", response_model=AuthTokenResponse)
def local_login(
    request: Request,
    ctx: AppContext = Depends(get_ctx),
) -> AuthTokenResponse:
    if not (
        ctx.settings.local_mode
        and ctx.settings.api_host in ("127.0.0.1", "localhost")
    ):
        raise HTTPException(
            status_code=403,
            detail="LOCAL_MODE chưa được bật hoặc server không chạy trên localhost.",
        )
    client_host = request.client.host if request.client else ""
    if client_host not in ("127.0.0.1", "::1", "localhost", "testclient"):
        raise HTTPException(
            status_code=403,
            detail="Chỉ cho phép tự đăng nhập local từ loopback (127.0.0.1/localhost).",
        )
    with ctx.db.session_scope() as session:
        user = session.scalar(
            select(UserModel)
            .where(UserModel.username == ctx.settings.default_admin_username, UserModel.is_active.is_(True))
            .limit(1)
        )
        if user is None:
            user = session.scalar(
                select(UserModel)
                .where(UserModel.role == "admin", UserModel.is_active.is_(True))
                .order_by(UserModel.id.asc())
                .limit(1)
            )
        if user is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy tài khoản admin đang hoạt động.")
        token, expires_in = create_access_token(user, ctx.settings)
        return AuthTokenResponse(
            access_token=token,
            token_type="bearer",
            expires_in=expires_in,
            email_verification_required=False,
            message="Đã tự động đăng nhập chế độ Local Mode.",
            user=UserPublic(**user_to_public_dict(user)),
        )


@router.get("/api/auth/me", response_model=UserPublic)
def get_me(current_user: UserModel = Depends(get_current_user)) -> UserPublic:
    return UserPublic(**user_to_public_dict(current_user))


@router.get("/api/legal/terms")
def get_legal_terms() -> dict[str, Any]:
    return {
        "brand": "Framemint",
        "version": "1.0.0",
        "sections": [
            {
                "title": "1. Quyền sở hữu & Bản quyền nội dung",
                "content": (
                    "Người dùng cam kết sở hữu hợp pháp hoặc có đầy đủ giấy phép sử dụng đối với mọi video, "
                    "giọng nói, hình ảnh và âm nhạc tải lên Framemint. Nghiêm cấm tải lên nội dung vi phạm bản quyền, "
                    "xâm phạm quyền riêng tư hoặc trái pháp luật."
                ),
            },
            {
                "title": "2. Lưu trữ, Xử lý tự động & Xóa dữ liệu",
                "content": (
                    "Video tải lên và bản dựng được lưu cô lập theo từng tài khoản và có thể tự động dọn dẹp theo "
                    "chính sách lưu trữ (mặc định 14 ngày). Bạn có toàn quyền xóa từng video hoặc xóa toàn bộ dữ liệu "
                    "tài khoản bất cứ lúc nào trong phần Cài đặt tài khoản."
                ),
            },
            {
                "title": "3. Giới hạn sử dụng (Quota & Bảo mật)",
                "content": (
                    "Mỗi tài khoản có hạn mức số lượt dựng/ngày và tổng thời lượng video/tháng nhằm đảm bảo hệ thống "
                    "vận hành ổn định và công bằng cho mọi người dùng."
                ),
            },
        ],
    }
