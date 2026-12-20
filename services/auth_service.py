"""Authentication, RBAC User Management, and Audit Log business service."""

from __future__ import annotations

from datetime import timedelta, timezone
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
from core.email_service import (
    EmailService,
    generate_otp_code,
    hash_otp_code,
    is_disposable_email,
    verify_email_domain_mx,
    verify_otp_code,
)
from models import AuditLogModel, UserModel, ensure_utc, utc_now
from schemas.auth import AuthTokenResponse, LoginRequest, RegisterRequest, UserPublic
from services.exceptions import ServiceError


class AuthService:
    """Handles user registration, real email OTP verification, login, RBAC updates, and audit logs."""

    def __init__(
        self,
        db: DatabaseManager,
        settings: Settings,
        email_service: EmailService | None = None,
    ) -> None:
        self.db = db
        self.settings = settings
        self.email_service = email_service or EmailService(settings=settings)

    def register_user(self, payload: RegisterRequest) -> AuthTokenResponse:
        if not payload.terms_accepted:
            raise ServiceError(
                400,
                "Bạn phải đồng ý Điều khoản sử dụng và Cam kết bản quyền nội dung trước khi đăng ký.",
            )

        username = payload.username.strip().lower()
        email = str(payload.email).strip().lower()
        full_name = payload.full_name.strip()

        if is_disposable_email(email):
            raise ServiceError(
                400,
                "Không chấp nhận email tạm thời/dùng một lần. Vui lòng sử dụng địa chỉ email thật.",
            )

        if self.settings.email_check_mx:
            mx_ok, mx_reason = verify_email_domain_mx(email)
            if not mx_ok:
                raise ServiceError(400, mx_reason)

        require_verify = bool(self.settings.require_email_verification)
        otp_code = generate_otp_code() if require_verify else None

        with self.db.session_scope() as session:
            if session.scalar(select(UserModel).where(UserModel.username == username)) is not None:
                raise ServiceError(409, f"Tên đăng nhập '{username}' đã được sử dụng.")
            if session.scalar(select(UserModel).where(UserModel.email == email)) is not None:
                raise ServiceError(409, f"Email '{email}' đã được đăng ký.")

            raw_default_role = self.settings.default_register_role.strip().lower()
            assigned_role = raw_default_role if raw_default_role in ("viewer", "editor") else "viewer"
            now = utc_now()

            new_user = UserModel(
                username=username,
                email=email,
                full_name=full_name,
                password_hash=hash_password(payload.password),
                role=assigned_role,
                is_active=True,
                email_verified=not require_verify,
                email_verified_at=None if require_verify else now,
                verification_code_hash=(
                    hash_otp_code(otp_code, self.settings.jwt_secret_key) if otp_code else None
                ),
                verification_expires_at=(now + timedelta(minutes=15)) if otp_code else None,
                terms_accepted=True,
                terms_accepted_at=now,
                last_login_at=None if require_verify else now,
            )
            session.add(new_user)
            session.flush()
            self.db.log_activity(
                session,
                new_user.id,
                new_user.username,
                "auth_register",
                f"Đăng ký tài khoản mới ({new_user.email}, email_verified={not require_verify}).",
            )
            user_data = user_to_public_dict(new_user)
            if require_verify:
                token = ""
                expires_in = 0
            else:
                token, expires_in = create_access_token(new_user, self.settings)

        if require_verify and otp_code:
            try:
                self.email_service.send_verification_email(
                    to_email=email, full_name=full_name, otp_code=otp_code
                )
            except Exception as exc:
                raise ServiceError(502, f"Không gửi được email xác thực tới {email}: {exc}") from exc

        return AuthTokenResponse(
            access_token=token,
            token_type="bearer",
            expires_in=expires_in,
            email_verification_required=require_verify,
            message=(
                f"Đã gửi mã OTP 6 số tới {email}. Vui lòng kiểm tra hộp thư để kích hoạt."
                if require_verify
                else "Đăng ký thành công."
            ),
            user=UserPublic(**user_data),
        )

    def verify_email(self, email_raw: str, code: str) -> AuthTokenResponse:
        email = str(email_raw).strip().lower()
        with self.db.session_scope() as session:
            user = session.scalar(select(UserModel).where(UserModel.email == email))
            if user is None:
                raise ServiceError(404, f"Không tìm thấy tài khoản với email '{email}'.")
            if user.email_verified:
                token, expires_in = create_access_token(user, self.settings)
                return AuthTokenResponse(
                    access_token=token,
                    token_type="bearer",
                    expires_in=expires_in,
                    email_verification_required=False,
                    message="Email đã được xác thực trước đó.",
                    user=UserPublic(**user_to_public_dict(user)),
                )

            expires_at = ensure_utc(user.verification_expires_at)
            if expires_at is None or utc_now() > expires_at:
                raise ServiceError(400, "Mã xác thực OTP đã hết hạn. Vui lòng yêu cầu gửi lại mã mới.")
            if not verify_otp_code(code, user.verification_code_hash, self.settings.jwt_secret_key):
                raise ServiceError(400, "Mã xác thực OTP không chính xác.")

            now = utc_now()
            user.email_verified = True
            user.email_verified_at = now
            user.verification_code_hash = None
            user.verification_expires_at = None
            user.last_login_at = now
            self.db.log_activity(
                session,
                user.id,
                user.username,
                "auth_email_verified",
                f"Xác thực email thật thành công ({user.email}).",
            )
            user_data = user_to_public_dict(user)
            token, expires_in = create_access_token(user, self.settings)

        return AuthTokenResponse(
            access_token=token,
            token_type="bearer",
            expires_in=expires_in,
            email_verification_required=False,
            message="Xác thực email thành công!",
            user=UserPublic(**user_data),
        )

    def resend_verification(self, email_raw: str) -> dict[str, Any]:
        email = str(email_raw).strip().lower()
        otp_code = generate_otp_code()
        with self.db.session_scope() as session:
            user = session.scalar(select(UserModel).where(UserModel.email == email))
            if user is None:
                raise ServiceError(404, f"Không tìm thấy tài khoản với email '{email}'.")
            if user.email_verified:
                return {"status": "already_verified", "message": "Email này đã được xác thực."}
            user.verification_code_hash = hash_otp_code(otp_code, self.settings.jwt_secret_key)
            user.verification_expires_at = utc_now() + timedelta(minutes=15)
            full_name = user.full_name

        self.email_service.send_verification_email(
            to_email=email, full_name=full_name, otp_code=otp_code
        )
        return {"status": "sent", "message": f"Đã gửi lại mã OTP 6 số tới {email}."}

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
            if self.settings.require_email_verification and not user.email_verified and user.role != "admin":
                raise ServiceError(
                    403,
                    "Email chưa được xác thực. Vui lòng nhập mã OTP đã gửi về hộp thư của bạn.",
                )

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
            if not is_active:
                target.token_version = int(getattr(target, "token_version", 1) or 1) + 1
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

    def revoke_user_tokens(self, current_user: UserModel) -> dict[str, Any]:
        """Increment token_version to immediately invalidate all existing JWTs for this user."""
        with self.db.session_scope() as session:
            target = session.get(UserModel, current_user.id)
            if target is None:
                raise ServiceError(404, "Tài khoản không tồn tại.")
            target.token_version = int(getattr(target, "token_version", 1) or 1) + 1
            self.db.log_activity(
                session,
                target.id,
                target.username,
                "auth_logout",
                "Đăng xuất & thu hồi toàn bộ phiên JWT cũ.",
            )
        return {"status": "logged_out", "message": "Đã đăng xuất và thu hồi phiên đăng nhập."}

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
