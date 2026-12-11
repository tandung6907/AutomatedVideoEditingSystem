"""Authentication, RBAC User Management, and Audit Log business service."""

from __future__ import annotations

from datetime import timezone
from typing import Any

from sqlalchemy import func, select

from config.settings import Settings
from core.auth import (
    create_access_token,
    hash_password,
    user_to_public_dict,
    verify_password,
)
from core.database import DatabaseManager
from models import AuditLogModel, UserModel, utc_now
from schemas.auth import AuthTokenResponse, LoginRequest, RegisterRequest, UserPublic
from services.exceptions import ServiceError


class AuthService:
    """Handles user registration, login, RBAC updates, and audit logs."""

    def __init__(self, db: DatabaseManager, settings: Settings) -> None:
        self.db = db
        self.settings = settings

    def register_user(self, payload: RegisterRequest) -> AuthTokenResponse:
        username = payload.username.strip().lower()
        email = str(payload.email).strip().lower()
        full_name = payload.full_name.strip()

        with self.db.session_scope() as session:
            if session.scalar(select(UserModel).where(UserModel.username == username)) is not None:
                raise ServiceError(409, f"Tên đăng nhập '{username}' đã được sử dụng.")
            if session.scalar(select(UserModel).where(UserModel.email == email)) is not None:
                raise ServiceError(409, f"Email '{email}' đã được đăng ký.")

            raw_default_role = self.settings.default_register_role.strip().lower()
            assigned_role = raw_default_role if raw_default_role in ("viewer", "editor") else "viewer"

            new_user = UserModel(
                username=username,
                email=email,
                full_name=full_name,
                password_hash=hash_password(payload.password),
                role=assigned_role,
                is_active=True,
                last_login_at=utc_now(),
            )
            session.add(new_user)
            session.flush()
            self.db.log_activity(
                session,
                new_user.id,
                new_user.username,
                "auth_register",
                f"Đăng ký tài khoản mới với vai trò mặc định '{assigned_role}' ({new_user.email}).",
            )
            user_data = user_to_public_dict(new_user)
            token, expires_in = create_access_token(new_user, self.settings)

        return AuthTokenResponse(
            access_token=token,
            token_type="bearer",
            expires_in=expires_in,
            user=UserPublic(**user_data),
        )

    def login_user(self, payload: LoginRequest) -> AuthTokenResponse:
        ident = payload.identifier.strip().lower()

        with self.db.session_scope() as session:
            user = session.scalar(
                select(UserModel).where(
                    (UserModel.username == ident) | (UserModel.email == ident)
                )
            )
            if user is None or not verify_password(payload.password, user.password_hash):
                raise ServiceError(401, "Tên đăng nhập/email hoặc mật khẩu không chính xác.")
            if not user.is_active:
                raise ServiceError(403, "Tài khoản đã bị khóa. Vui lòng liên hệ Quản trị viên.")

            user.last_login_at = utc_now()
            self.db.log_activity(
                session,
                user.id,
                user.username,
                "auth_login",
                f"Đăng nhập thành công (role={user.role}).",
            )
            user_data = user_to_public_dict(user)
            token, expires_in = create_access_token(user, self.settings)

        return AuthTokenResponse(
            access_token=token,
            token_type="bearer",
            expires_in=expires_in,
            user=UserPublic(**user_data),
        )

    def get_user_by_id(self, user_id: int) -> UserModel | None:
        with self.db.session_scope() as session:
            return session.get(UserModel, user_id)

    def list_users(self) -> dict[str, Any]:
        with self.db.session_scope() as session:
            users = session.scalars(select(UserModel).order_by(UserModel.id.asc())).all()
            user_dicts = [user_to_public_dict(u) for u in users]

        stats = {
            "total": len(user_dicts),
            "viewer": sum(1 for u in user_dicts if u["role"] == "viewer"),
            "editor": sum(1 for u in user_dicts if u["role"] == "editor"),
            "admin": sum(1 for u in user_dicts if u["role"] == "admin"),
            "active": sum(1 for u in user_dicts if u["is_active"]),
            "locked": sum(1 for u in user_dicts if not u["is_active"]),
        }
        return {"stats": stats, "users": user_dicts}

    def update_user_role(self, user_id: int, role: str, admin_user: UserModel) -> dict[str, Any]:
        with self.db.session_scope() as session:
            target = session.get(UserModel, user_id)
            if target is None:
                raise ServiceError(404, f"Không tìm thấy người dùng ID={user_id}.")

            if target.role == "admin" and role != "admin":
                active_admins = session.scalar(
                    select(func.count(UserModel.id)).where(
                        UserModel.role == "admin",
                        UserModel.is_active.is_(True),
                    )
                )
                if (active_admins or 0) <= 1 and target.is_active:
                    raise ServiceError(
                        400,
                        "Không thể hạ quyền Quản trị viên hoạt động duy nhất trong hệ thống.",
                    )

            old_role = target.role
            target.role = role
            self.db.log_activity(
                session,
                admin_user.id,
                admin_user.username,
                "admin_update_role",
                f"Đổi vai trò của '{target.username}' từ '{old_role}' sang '{role}'.",
            )
            updated = user_to_public_dict(target)

        return {"status": "updated", "user": updated}

    def update_user_status(
        self, user_id: int, is_active: bool, admin_user: UserModel
    ) -> dict[str, Any]:
        with self.db.session_scope() as session:
            target = session.get(UserModel, user_id)
            if target is None:
                raise ServiceError(404, f"Không tìm thấy người dùng ID={user_id}.")

            if target.id == admin_user.id and not is_active:
                raise ServiceError(400, "Bạn không thể tự khóa tài khoản của chính mình.")

            if target.role == "admin" and target.is_active and not is_active:
                active_admins = session.scalar(
                    select(func.count(UserModel.id)).where(
                        UserModel.role == "admin",
                        UserModel.is_active.is_(True),
                    )
                )
                if (active_admins or 0) <= 1:
                    raise ServiceError(
                        400,
                        "Không thể khóa Quản trị viên hoạt động duy nhất trong hệ thống.",
                    )

            target.is_active = is_active
            action_label = "mở khóa" if is_active else "khóa"
            self.db.log_activity(
                session,
                admin_user.id,
                admin_user.username,
                "admin_update_status",
                f"Đã {action_label} tài khoản '{target.username}'.",
            )
            updated = user_to_public_dict(target)

        return {"status": "updated", "user": updated}

    def get_audit_logs(self, limit: int = 50) -> dict[str, Any]:
        safe_limit = max(1, min(limit, 200))
        with self.db.session_scope() as session:
            logs = session.scalars(
                select(AuditLogModel).order_by(AuditLogModel.id.desc()).limit(safe_limit)
            ).all()
            items = [
                {
                    "id": log.id,
                    "user_id": log.user_id,
                    "username": log.username,
                    "action": log.action,
                    "detail": log.detail,
                    "created_at": (
                        log.created_at
                        if log.created_at.tzinfo
                        else log.created_at.replace(tzinfo=timezone.utc)
                    ).isoformat(),
                }
                for log in logs
            ]
        return {"count": len(items), "logs": items}
