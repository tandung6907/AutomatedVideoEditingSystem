"""FastAPI Backend serving the Web Dashboard, JWT Auth, SQLite DB, and RBAC APIs."""

from __future__ import annotations

import json
import logging
import os
import platform
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

# Ensure project root is importable regardless of launch CWD
_PACKAGE_ROOT = Path(__file__).resolve().parent.parent
if str(_PACKAGE_ROOT) not in sys.path:
    sys.path.insert(0, str(_PACKAGE_ROOT))

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select

from claude_integration.claude_client import ClaudeClient
from claude_integration.mcp_server import build_mcp_manifest
from config.settings import get_settings
from core.auth import (
    PERMISSION_LABELS,
    ROLE_DESCRIPTIONS,
    ROLE_PERMISSIONS,
    AuthError,
    create_access_token,
    decode_access_token,
    ensure_default_admin,
    has_permission,
    hash_password,
    user_to_public_dict,
    verify_password,
)
from core.database import DatabaseManager, detect_database_backend
from core.export_manager import ExportManager, ExportManagerError
from core.schemas import (
    AuthTokenResponse,
    CreateProfileRequest,
    EditingProfile,
    EditingVideoCreateRequest,
    ExportConfigRequest,
    ExportConfigResponse,
    ExportTestResponse,
    ExportedVideoCreateRequest,
    HealthResponse,
    LoginRequest,
    PingRequest,
    PingResponse,
    RegisterRequest,
    UpdateUserRoleRequest,
    UpdateUserStatusRequest,
    UserPublic,
)
from models import (
    AuditLogModel,
    EditingVideoModel,
    ExportedVideoModel,
    MAX_RECENT_VIDEOS,
    UserModel,
    utc_now,
)
from core.style_learner import (
    ProfileNotFoundError,
    list_profiles,
    load_profile,
    save_profile,
)

logger = logging.getLogger(__name__)

_BOOTSTRAP_MARKER = "<!--__PY_BOOTSTRAP__-->"


def _list_dir_files(directory: Path, limit: int = 30) -> list[dict[str, Any]]:
    """List regular non-hidden files in a directory sorted newest first."""
    if not directory.exists() or not directory.is_dir():
        return []

    items: list[tuple[float, dict[str, Any]]] = []
    for entry in directory.iterdir():
        if not entry.is_file() or entry.name.startswith("."):
            continue
        try:
            stat = entry.stat()
        except OSError:
            continue
        items.append(
            (
                stat.st_mtime,
                {
                    "name": entry.name,
                    "size_bytes": stat.st_size,
                    "modified_at": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(),
                    "path": str(entry),
                },
            )
        )

    items.sort(key=lambda pair: pair[0], reverse=True)
    return [item for _, item in items[:limit]]


def create_app() -> FastAPI:
    """Create and configure the FastAPI application with Auth, SQLite DB, and RBAC."""
    settings = get_settings()
    export_manager = ExportManager(settings=settings)
    claude_client = ClaudeClient(settings=settings)

    db = DatabaseManager(settings.resolved_database_url)
    db.init_db()
    ensure_default_admin(db, settings)

    app = FastAPI(
        title="AI Video Editing Automation API",
        version="2.0.0",
        description="Backend Python (FastAPI + SQLite + JWT + RBAC) cho hệ thống video_ai_editor.",
    )
    app.state.db = db

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    if settings.frontend_dir.exists():
        app.mount("/static", StaticFiles(directory=str(settings.frontend_dir)), name="static")

    bearer_scheme = HTTPBearer(auto_error=False)

    def get_current_user(
        credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    ) -> UserModel:
        if credentials is None or credentials.scheme.lower() != "bearer":
            raise HTTPException(
                status_code=401,
                detail="Yêu cầu đăng nhập (thiếu Bearer JWT token).",
            )
        try:
            payload = decode_access_token(credentials.credentials, settings)
        except AuthError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc

        sub = payload.get("sub")
        try:
            user_id = int(sub)
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=401, detail="Token không chứa thông tin người dùng hợp lệ.") from exc

        with db.session_scope() as session:
            user = session.get(UserModel, user_id)

        if user is None:
            raise HTTPException(status_code=401, detail="Tài khoản không còn tồn tại.")
        if not user.is_active:
            raise HTTPException(
                status_code=403,
                detail="Tài khoản của bạn đã bị khóa bởi Quản trị viên.",
            )
        return user

    def require_permission(permission: str) -> Callable[[UserModel], UserModel]:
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

    def _render_frontend_html(default_view: str) -> HTMLResponse:
        index_path = settings.frontend_dir / "index.html"
        if not index_path.exists():
            raise HTTPException(status_code=404, detail="Không tìm thấy frontend/index.html")

        html_raw = index_path.read_text(encoding="utf-8")
        bootstrap = {
            "rendered_by": "python-fastapi",
            "python_pid": os.getpid(),
            "default_view": default_view,
            "auth_required": True,
            "show_demo_admin_hint": (
                settings.default_admin_password == "Admin@123"
                and not os.getenv("RENDER", "").strip()
            ),
            "health": health_check().model_dump(mode="json"),
            "roles_meta": {
                "roles": ROLE_DESCRIPTIONS,
                "permissions": PERMISSION_LABELS,
                "matrix": ROLE_PERMISSIONS,
            },
        }
        payload_json = json.dumps(bootstrap, ensure_ascii=False).replace("</", "<\\/")
        bootstrap_script = f'<script id="py-bootstrap">window.__PY_BOOTSTRAP__ = {payload_json};</script>'

        if _BOOTSTRAP_MARKER in html_raw:
            rendered_html = html_raw.replace(_BOOTSTRAP_MARKER, bootstrap_script, 1)
        else:
            rendered_html = html_raw.replace("</head>", f"  {bootstrap_script}\n</head>", 1)

        return HTMLResponse(content=rendered_html)

    # ------------------------------------------------------------------
    # Public Entry & Health Endpoints
    # ------------------------------------------------------------------
    @app.get("/", include_in_schema=False, response_class=HTMLResponse)
    def serve_index() -> HTMLResponse:
        return _render_frontend_html(default_view="register")

    @app.get("/register", include_in_schema=False, response_class=HTMLResponse)
    def serve_register() -> HTMLResponse:
        return _render_frontend_html(default_view="register")

    @app.get("/login", include_in_schema=False, response_class=HTMLResponse)
    def serve_login() -> HTMLResponse:
        return _render_frontend_html(default_view="login")

    @app.get("/api/health", response_model=HealthResponse)
    def health_check() -> HealthResponse:
        export_dir, _ = export_manager.get_export_dir_info()
        profiles = list_profiles(settings.profiles_dir)
        return HealthResponse(
            status="ok",
            service="video_ai_editor",
            python_version=platform.python_version(),
            platform=f"{platform.system()} {platform.release()}",
            server_time=datetime.now(timezone.utc),
            workspace_dir=str(settings.base_dir),
            auto_export_dir=str(export_dir),
            profiles_count=len(profiles),
            database_backend=detect_database_backend(db.database_url),
        )

    # ------------------------------------------------------------------
    # Authentication Endpoints (Register / Login / Me)
    # ------------------------------------------------------------------
    @app.post("/api/auth/register", status_code=201, response_model=AuthTokenResponse)
    def register_user(payload: RegisterRequest) -> AuthTokenResponse:
        username = payload.username.strip().lower()
        email = str(payload.email).strip().lower()
        full_name = payload.full_name.strip()

        with db.session_scope() as session:
            existing_username = session.scalar(
                select(UserModel).where(UserModel.username == username)
            )
            if existing_username is not None:
                raise HTTPException(status_code=409, detail=f"Tên đăng nhập '{username}' đã được sử dụng.")

            existing_email = session.scalar(
                select(UserModel).where(UserModel.email == email)
            )
            if existing_email is not None:
                raise HTTPException(status_code=409, detail=f"Email '{email}' đã được đăng ký.")

            new_user = UserModel(
                username=username,
                email=email,
                full_name=full_name,
                password_hash=hash_password(payload.password),
                role="viewer",
                is_active=True,
                last_login_at=utc_now(),
            )
            session.add(new_user)
            session.flush()
            db.log_activity(
                session,
                new_user.id,
                new_user.username,
                "auth_register",
                f"Đăng ký tài khoản mới với vai trò mặc định 'viewer' ({new_user.email}).",
            )
            user_data = user_to_public_dict(new_user)
            token, expires_in = create_access_token(new_user, settings)

        return AuthTokenResponse(
            access_token=token,
            token_type="bearer",
            expires_in=expires_in,
            user=UserPublic(**user_data),
        )

    @app.post("/api/auth/login", response_model=AuthTokenResponse)
    def login_user(payload: LoginRequest) -> AuthTokenResponse:
        ident = payload.identifier.strip().lower()

        with db.session_scope() as session:
            user = session.scalar(
                select(UserModel).where(
                    (UserModel.username == ident) | (UserModel.email == ident)
                )
            )
            if user is None or not verify_password(payload.password, user.password_hash):
                raise HTTPException(
                    status_code=401,
                    detail="Tên đăng nhập/email hoặc mật khẩu không chính xác.",
                )
            if not user.is_active:
                raise HTTPException(
                    status_code=403,
                    detail="Tài khoản đã bị khóa. Vui lòng liên hệ Quản trị viên.",
                )

            user.last_login_at = utc_now()
            db.log_activity(
                session,
                user.id,
                user.username,
                "auth_login",
                f"Đăng nhập thành công (role={user.role}).",
            )
            user_data = user_to_public_dict(user)
            token, expires_in = create_access_token(user, settings)

        return AuthTokenResponse(
            access_token=token,
            token_type="bearer",
            expires_in=expires_in,
            user=UserPublic(**user_data),
        )

    @app.get("/api/auth/me", response_model=UserPublic)
    def get_me(current_user: UserModel = Depends(get_current_user)) -> UserPublic:
        return UserPublic(**user_to_public_dict(current_user))

    # ------------------------------------------------------------------
    # Protected Operational Endpoints (RBAC Enforced)
    # ------------------------------------------------------------------
    @app.post("/api/ping", response_model=PingResponse)
    def ping_backend(
        payload: PingRequest,
        current_user: UserModel = Depends(require_permission("ping:run")),
    ) -> PingResponse:
        now = datetime.now(timezone.utc)
        return PingResponse(
            backend_status="connected",
            echo=payload.message,
            reply=f"[{current_user.username} | {current_user.role}] Python Backend đã nhận: '{payload.message}'",
            client_time=payload.client_time,
            received_at=now,
        )

    @app.get("/api/profiles")
    def get_profiles(
        _current_user: UserModel = Depends(require_permission("dashboard:view")),
    ) -> dict[str, Any]:
        profiles = list_profiles(settings.profiles_dir)
        return {"count": len(profiles), "profiles": profiles}

    @app.get("/api/profiles/{profile_name}")
    def get_profile_detail(
        profile_name: str,
        _current_user: UserModel = Depends(require_permission("dashboard:view")),
    ) -> dict[str, Any]:
        try:
            profile = load_profile(settings.profiles_dir, profile_name)
        except ProfileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return profile.model_dump()

    @app.post("/api/profiles/create", status_code=201)
    def create_profile(
        payload: CreateProfileRequest,
        current_user: UserModel = Depends(require_permission("profile:create")),
    ) -> dict[str, Any]:
        base_name = Path(payload.base_profile).name if payload.base_profile.strip() else ""
        if base_name and (settings.profiles_dir / base_name / "profile.json").exists():
            try:
                base = load_profile(settings.profiles_dir, base_name)
                new_profile = base.model_copy(
                    update={
                        "profile_name": payload.profile_name,
                        "display_name": payload.display_name,
                        "default_aspect_ratio": payload.default_aspect_ratio,
                        "description": payload.description or base.description,
                    }
                )
            except ProfileNotFoundError:
                new_profile = EditingProfile(
                    profile_name=payload.profile_name,
                    display_name=payload.display_name,
                    default_aspect_ratio=payload.default_aspect_ratio,
                    description=payload.description,
                )
        else:
            new_profile = EditingProfile(
                profile_name=payload.profile_name,
                display_name=payload.display_name,
                default_aspect_ratio=payload.default_aspect_ratio,
                description=payload.description,
            )

        try:
            saved_dir = save_profile(settings.profiles_dir, new_profile, overwrite=False)
        except FileExistsError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

        with db.session_scope() as session:
            db.log_activity(
                session,
                current_user.id,
                current_user.username,
                "profile_create",
                f"Tạo profile '{payload.profile_name}' ({payload.default_aspect_ratio}).",
            )

        return {
            "status": "created",
            "profile_dir": str(saved_dir),
            "profile": new_profile.model_dump(),
        }

    @app.get("/api/config/export-dir", response_model=ExportConfigResponse)
    def get_export_dir_config(
        _current_user: UserModel = Depends(require_permission("dashboard:view")),
    ) -> ExportConfigResponse:
        export_dir, source = export_manager.get_export_dir_info()
        return ExportConfigResponse(
            export_dir=str(export_dir),
            exists=export_dir.exists(),
            writable=export_manager.is_dir_writable(export_dir),
            source=source,
        )

    @app.post("/api/config/export-dir", response_model=ExportConfigResponse)
    def update_export_dir_config(
        payload: ExportConfigRequest,
        current_user: UserModel = Depends(require_permission("export:config")),
    ) -> ExportConfigResponse:
        try:
            saved_dir = export_manager.set_export_dir(
                target_dir=payload.export_dir,
                create_if_missing=payload.create_if_missing,
            )
        except ExportManagerError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        with db.session_scope() as session:
            db.log_activity(
                session,
                current_user.id,
                current_user.username,
                "export_dir_update",
                f"Đổi thư mục Auto-Export thành: {saved_dir}",
            )

        _, source = export_manager.get_export_dir_info()
        return ExportConfigResponse(
            export_dir=str(saved_dir),
            exists=saved_dir.exists(),
            writable=export_manager.is_dir_writable(saved_dir),
            source=source,
        )

    @app.post("/api/export/test", response_model=ExportTestResponse)
    def test_local_export(
        current_user: UserModel = Depends(require_permission("export:test")),
    ) -> ExportTestResponse:
        try:
            saved_file = export_manager.write_test_export_artifact()
        except ExportManagerError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        size_bytes = saved_file.stat().st_size
        with db.session_scope() as session:
            db.add_exported_video(
                session,
                user_id=current_user.id,
                username=current_user.username,
                title=f"Auto-Export Test ({saved_file.name})",
                output_path=str(saved_file),
                filename=saved_file.name,
                profile_name="sample_viral_tiktok",
                aspect_ratio="9:16",
                size_bytes=size_bytes,
                duration_sec=0.0,
                qc_passed=True,
                qc_score=100.0,
            )
            db.log_activity(
                session,
                current_user.id,
                current_user.username,
                "export_test_write",
                f"Ghi file kiểm chứng: {saved_file.name}",
            )

        return ExportTestResponse(
            status="saved",
            saved_path=str(saved_file),
            export_dir=str(saved_file.parent),
            filename=saved_file.name,
            size_bytes=size_bytes,
        )

    @app.get("/api/videos/editing")
    def list_editing_videos(
        _current_user: UserModel = Depends(require_permission("dashboard:view")),
    ) -> dict[str, Any]:
        with db.session_scope() as session:
            rows = session.scalars(
                select(EditingVideoModel)
                .order_by(EditingVideoModel.created_at.desc(), EditingVideoModel.id.desc())
                .limit(MAX_RECENT_VIDEOS)
            ).all()
            videos = [row.to_dict() for row in rows]
        return {"max_items": MAX_RECENT_VIDEOS, "count": len(videos), "videos": videos}

    @app.post("/api/videos/editing", status_code=201)
    def create_editing_video(
        payload: EditingVideoCreateRequest,
        current_user: UserModel = Depends(require_permission("export:test")),
    ) -> dict[str, Any]:
        with db.session_scope() as session:
            entry, evicted = db.add_editing_video(
                session,
                user_id=current_user.id,
                username=current_user.username,
                title=payload.title.strip(),
                source_path=payload.source_path.strip(),
                profile_name=payload.profile_name.strip(),
                aspect_ratio=payload.aspect_ratio,
                status=payload.status,
                progress_percent=payload.progress_percent,
                notes=payload.notes.strip(),
            )
            total_stored = session.scalar(select(func.count(EditingVideoModel.id))) or 0
            evicted_note = (
                f" | Đã đẩy cũ nhất: {', '.join(item['title'] for item in evicted)}"
                if evicted
                else ""
            )
            db.log_activity(
                session,
                current_user.id,
                current_user.username,
                "video_editing_add",
                f"Lưu video đang chỉnh sửa '{entry.title}' ({entry.status}){evicted_note}.",
            )
            video_dict = entry.to_dict()

        return {
            "status": "saved",
            "max_items": MAX_RECENT_VIDEOS,
            "video": video_dict,
            "evicted": evicted,
            "total_stored": total_stored,
        }

    @app.get("/api/videos/exported")
    def list_exported_videos(
        _current_user: UserModel = Depends(require_permission("dashboard:view")),
    ) -> dict[str, Any]:
        with db.session_scope() as session:
            rows = session.scalars(
                select(ExportedVideoModel)
                .order_by(ExportedVideoModel.exported_at.desc(), ExportedVideoModel.id.desc())
                .limit(MAX_RECENT_VIDEOS)
            ).all()
            videos = [row.to_dict() for row in rows]
        return {"max_items": MAX_RECENT_VIDEOS, "count": len(videos), "videos": videos}

    @app.post("/api/videos/exported", status_code=201)
    def create_exported_video(
        payload: ExportedVideoCreateRequest,
        current_user: UserModel = Depends(require_permission("export:test")),
    ) -> dict[str, Any]:
        resolved_filename = payload.filename.strip() or Path(payload.output_path.strip()).name or "video.mp4"
        with db.session_scope() as session:
            entry, evicted = db.add_exported_video(
                session,
                user_id=current_user.id,
                username=current_user.username,
                title=payload.title.strip(),
                output_path=payload.output_path.strip(),
                filename=resolved_filename,
                profile_name=payload.profile_name.strip(),
                aspect_ratio=payload.aspect_ratio,
                size_bytes=payload.size_bytes,
                duration_sec=payload.duration_sec,
                qc_passed=payload.qc_passed,
                qc_score=payload.qc_score,
            )
            total_stored = session.scalar(select(func.count(ExportedVideoModel.id))) or 0
            evicted_note = (
                f" | Đã đẩy cũ nhất: {', '.join(item['title'] for item in evicted)}"
                if evicted
                else ""
            )
            db.log_activity(
                session,
                current_user.id,
                current_user.username,
                "video_exported_add",
                f"Lưu video đã xuất '{entry.title}' ({entry.filename}){evicted_note}.",
            )
            video_dict = entry.to_dict()

        return {
            "status": "saved",
            "max_items": MAX_RECENT_VIDEOS,
            "video": video_dict,
            "evicted": evicted,
            "total_stored": total_stored,
        }

    @app.get("/api/workspace/files")
    def get_workspace_files(
        _current_user: UserModel = Depends(require_permission("dashboard:view")),
    ) -> dict[str, Any]:
        export_dir, _ = export_manager.get_export_dir_info()
        return {
            "python_pid": os.getpid(),
            "workspace_dir": str(settings.base_dir),
            "ffmpeg_available": shutil.which(settings.ffmpeg_bin) is not None,
            "ffprobe_available": shutil.which(settings.ffprobe_bin) is not None,
            "claude_api_configured": claude_client.is_configured(),
            "input_dir": str(settings.input_dir),
            "output_dir": str(settings.output_dir),
            "export_dir": str(export_dir),
            "input_files": _list_dir_files(settings.input_dir),
            "output_files": _list_dir_files(settings.output_dir),
            "export_files": _list_dir_files(export_dir),
        }

    @app.get("/api/system/architecture")
    def get_system_architecture(
        _current_user: UserModel = Depends(require_permission("dashboard:view")),
    ) -> dict[str, Any]:
        core_modules = [
            ("models/user.py", "Ready", "ORM UserModel (bảng users)"),
            ("models/audit_log.py", "Ready", "ORM AuditLogModel (bảng audit_logs)"),
            ("models/video.py", "Ready", "ORM EditingVideoModel & ExportedVideoModel (tối đa 5 video)"),
            ("core/database.py", "Ready", "DatabaseManager, kết nối SQLite/PostgreSQL & rolling 5"),
            ("core/auth.py", "Ready", "Bcrypt Hash, PyJWT & Phân quyền RBAC"),
            ("core/export_manager.py", "Ready", "Tự động lưu video đầu ra về thư mục máy tính"),
            ("core/video_analyzer.py", "Phase 2", "Phân tích Visual, Editing, Audio & Subtitle"),
            ("core/style_learner.py", "Phase 3-4", "One-Time Style Learning & Nạp 5-file Profile"),
            ("core/editing_planner.py", "Phase 5", "Lập EditingPlan thích ứng qua Claude + Pydantic"),
            ("core/video_editor.py", "Phase 5-7", "Pipeline dựng & render FFmpeg / GPU / CPU"),
            ("core/subtitle_engine.py", "Phase 6", "ASR & phụ đề động highlight từ khóa"),
            ("core/audio_engine.py", "Phase 6", "BGM, SFX, Audio Ducking & Beat Sync"),
            ("core/transition_engine.py", "Phase 6", "Chuyển cảnh, zoom & camera motion"),
            ("core/quality_control.py", "Phase 7", "Kiểm tra chất lượng, Preview & Rollback"),
            ("claude_integration/mcp_server.py", "Phase 6", "MCP Server điều khiển qua Claude Code"),
        ]
        modules_status = []
        for rel_path, phase, purpose in core_modules:
            exists = (settings.base_dir / rel_path).exists()
            status = "ready" if phase == "Ready" and exists else ("scaffolded" if exists else "missing")
            modules_status.append(
                {
                    "path": rel_path,
                    "phase": phase,
                    "purpose": purpose,
                    "status": status,
                }
            )

        directories = [
            name
            for name in (
                "models",
                "config",
                "profiles",
                "input",
                "output",
                "assets",
                "core",
                "claude_integration",
                "memory",
                "templates",
                "docs",
                "api",
                "frontend",
                "tests",
            )
            if (settings.base_dir / name).is_dir()
        ]
        return {
            "claude_api_configured": claude_client.is_configured(),
            "mcp_tools": build_mcp_manifest()["tools"],
            "directories": directories,
            "modules": modules_status,
        }

    # ------------------------------------------------------------------
    # Admin RBAC Management Endpoints
    # ------------------------------------------------------------------
    @app.get("/api/admin/users")
    def admin_list_users(
        _admin_user: UserModel = Depends(require_permission("users:manage")),
    ) -> dict[str, Any]:
        with db.session_scope() as session:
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

    @app.patch("/api/admin/users/{user_id}/role")
    def admin_update_user_role(
        user_id: int,
        payload: UpdateUserRoleRequest,
        admin_user: UserModel = Depends(require_permission("users:manage")),
    ) -> dict[str, Any]:
        with db.session_scope() as session:
            target = session.get(UserModel, user_id)
            if target is None:
                raise HTTPException(status_code=404, detail=f"Không tìm thấy người dùng ID={user_id}.")

            if target.role == "admin" and payload.role != "admin":
                active_admins = session.scalar(
                    select(func.count(UserModel.id)).where(
                        UserModel.role == "admin",
                        UserModel.is_active.is_(True),
                    )
                )
                if (active_admins or 0) <= 1 and target.is_active:
                    raise HTTPException(
                        status_code=400,
                        detail="Không thể hạ quyền Quản trị viên hoạt động duy nhất trong hệ thống.",
                    )

            old_role = target.role
            target.role = payload.role
            db.log_activity(
                session,
                admin_user.id,
                admin_user.username,
                "admin_update_role",
                f"Đổi vai trò của '{target.username}' từ '{old_role}' sang '{payload.role}'.",
            )
            updated = user_to_public_dict(target)

        return {"status": "updated", "user": updated}

    @app.patch("/api/admin/users/{user_id}/status")
    def admin_update_user_status(
        user_id: int,
        payload: UpdateUserStatusRequest,
        admin_user: UserModel = Depends(require_permission("users:manage")),
    ) -> dict[str, Any]:
        with db.session_scope() as session:
            target = session.get(UserModel, user_id)
            if target is None:
                raise HTTPException(status_code=404, detail=f"Không tìm thấy người dùng ID={user_id}.")

            if target.id == admin_user.id and not payload.is_active:
                raise HTTPException(
                    status_code=400,
                    detail="Bạn không thể tự khóa tài khoản của chính mình.",
                )

            if target.role == "admin" and target.is_active and not payload.is_active:
                active_admins = session.scalar(
                    select(func.count(UserModel.id)).where(
                        UserModel.role == "admin",
                        UserModel.is_active.is_(True),
                    )
                )
                if (active_admins or 0) <= 1:
                    raise HTTPException(
                        status_code=400,
                        detail="Không thể khóa Quản trị viên hoạt động duy nhất trong hệ thống.",
                    )

            target.is_active = payload.is_active
            action_label = "mở khóa" if payload.is_active else "khóa"
            db.log_activity(
                session,
                admin_user.id,
                admin_user.username,
                "admin_update_status",
                f"Đã {action_label} tài khoản '{target.username}'.",
            )
            updated = user_to_public_dict(target)

        return {"status": "updated", "user": updated}

    @app.get("/api/admin/audit-logs")
    def admin_get_audit_logs(
        limit: int = 50,
        _admin_user: UserModel = Depends(require_permission("users:manage")),
    ) -> dict[str, Any]:
        safe_limit = max(1, min(limit, 200))
        with db.session_scope() as session:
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
                        log.created_at if log.created_at.tzinfo else log.created_at.replace(tzinfo=timezone.utc)
                    ).isoformat(),
                }
                for log in logs
            ]
        return {"count": len(items), "logs": items}

    return app


app = create_app()
