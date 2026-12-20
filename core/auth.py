"""Authentication, bcrypt password hashing, JWT tokens, and RBAC permissions."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import bcrypt
import jwt
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from config.settings import Settings
from core.database import DatabaseManager
from models import UserModel, ensure_utc

ROLE_PERMISSIONS: dict[str, list[str]] = {
    "viewer": [
        "dashboard:view",
        "ping:run",
    ],
    "editor": [
        "dashboard:view",
        "ping:run",
        "profile:create",
        "export:test",
    ],
    "admin": [
        "dashboard:view",
        "ping:run",
        "profile:create",
        "export:test",
        "export:config",
        "users:manage",
    ],
}

PERMISSION_LABELS: dict[str, str] = {
    "dashboard:view": "Xem Dashboard, Profile & danh sách file",
    "ping:run": "Kiểm thử kết nối Ping JS ↔ Python",
    "profile:create": "Tạo mới Editing Profile (5 file JSON)",
    "export:test": "Ghi file kiểm chứng vào thư mục Auto-Export",
    "export:config": "Đổi đường dẫn thư mục Auto-Export hệ thống",
    "users:manage": "Quản lý tài khoản, phân quyền & xem Audit Logs",
}

ROLE_DESCRIPTIONS: dict[str, dict[str, str]] = {
    "viewer": {
        "label": "Viewer (Người xem)",
        "summary": "Chỉ xem Dashboard, Profiles, danh sách file và Ping kiểm tra kết nối.",
    },
    "editor": {
        "label": "Editor (Biên tập viên)",
        "summary": "Được xem, tạo Profile mới và test lưu file xuất; không được đổi thư mục hệ thống hay quản lý tài khoản.",
    },
    "admin": {
        "label": "Admin (Quản trị viên)",
        "summary": "Toàn quyền cấu hình thư mục Auto-Export, tạo Profile, phân quyền và khóa/mở tài khoản.",
    },
}


class AuthError(Exception):
    """Raised when authentication or authorization fails."""

    def __init__(self, detail: str, status_code: int = 401) -> None:
        super().__init__(detail)
        self.detail = detail
        self.status_code = status_code


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using bcrypt."""
    pw_bytes = plain_password.encode("utf-8")[:72]
    return bcrypt.hashpw(pw_bytes, bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored bcrypt hash."""
    if not plain_password or not password_hash:
        return False
    try:
        pw_bytes = plain_password.encode("utf-8")[:72]
        return bcrypt.checkpw(pw_bytes, password_hash.encode("utf-8"))
    except ValueError:
        return False


def get_role_permissions(role: str) -> list[str]:
    """Return list of permission strings assigned to an RBAC role."""
    return list(ROLE_PERMISSIONS.get(role, []))


def has_permission(role: str, permission: str) -> bool:
    """Return True if the given role grants the requested permission."""
    return permission in ROLE_PERMISSIONS.get(role, [])


def create_access_token(user: UserModel, settings: Settings) -> tuple[str, int]:
    """Create a signed JWT access token and return (token, expires_in_seconds)."""
    expires_seconds = max(60, settings.jwt_expire_minutes * 60)
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user.id),
        "username": user.username,
        "role": user.role,
        "ver": int(getattr(user, "token_version", 1) or 1),
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=expires_seconds)).timestamp()),
    }
    token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    return token, expires_seconds


def decode_access_token(token: str, settings: Settings) -> dict[str, Any]:
    """Verify and decode a JWT access token."""
    try:
        decoded = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
        return dict(decoded)
    except jwt.ExpiredSignatureError as exc:
        raise AuthError("Phiên đăng nhập (JWT) đã hết hạn. Vui lòng đăng nhập lại.", status_code=401) from exc
    except jwt.PyJWTError as exc:
        raise AuthError("Token xác thực không hợp lệ.", status_code=401) from exc


def user_to_public_dict(user: UserModel) -> dict[str, Any]:
    """Convert a UserModel to a safe public dict without exposing password_hash."""
    return {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role,
        "is_active": user.is_active,
        "email_verified": bool(getattr(user, "email_verified", True)),
        "terms_accepted": bool(getattr(user, "terms_accepted", True)),
        "permissions": get_role_permissions(user.role),
        "created_at": ensure_utc(user.created_at),
        "last_login_at": ensure_utc(user.last_login_at),
    }


def ensure_default_admin(db: DatabaseManager, settings: Settings) -> None:
    """Seed a default admin account if no admin exists in the database."""
    try:
        with db.session_scope() as session:
            existing_admin = session.scalar(
                select(UserModel).where(UserModel.role == "admin").limit(1)
            )
            if existing_admin is not None:
                return

            admin_username = settings.default_admin_username.strip().lower() or "admin"
            admin_email = settings.default_admin_email.strip().lower() or "admin@local.dev"

            conflict = session.scalar(
                select(UserModel).where(
                    (UserModel.username == admin_username) | (UserModel.email == admin_email)
                )
            )
            if conflict is not None:
                conflict.role = "admin"
                conflict.is_active = True
                db.log_activity(
                    session,
                    conflict.id,
                    conflict.username,
                    "seed_admin_promoted",
                    "Khôi phục quyền admin mặc định.",
                )
                return

            admin_user = UserModel(
                username=admin_username,
                email=admin_email,
                full_name="Quản trị viên Hệ thống",
                password_hash=hash_password(settings.default_admin_password),
                role="admin",
                is_active=True,
            )
            session.add(admin_user)
            session.flush()
            db.log_activity(
                session,
                admin_user.id,
                admin_user.username,
                "seed_default_admin",
                "Khởi tạo tài khoản quản trị mặc định.",
            )
    except IntegrityError:
        # Another worker seeded the default admin concurrently during startup.
        pass
