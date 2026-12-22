"""FastAPI application factory assembling services, routers, security headers, and DB."""

from __future__ import annotations

import asyncio
import logging
import sys
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

# Ensure project root is importable regardless of launch CWD
_PACKAGE_ROOT = Path(__file__).resolve().parent.parent
if str(_PACKAGE_ROOT) not in sys.path:
    sys.path.insert(0, str(_PACKAGE_ROOT))

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from claude_integration.claude_client import ClaudeClient
from config.settings import get_settings
from core.auth import ensure_default_admin
from core.database import DatabaseManager
from core.editing_planner import EditingPlanner
from core.email_service import EmailService
from core.export_manager import ExportManager
from core.logging_config import configure_logging, init_sentry
from core.quality_control import QualityControlEngine
from core.quota import QuotaExceededError, QuotaManager
from core.rate_limiter import RateLimiter
from core.storage import StorageService
from core.style_learner import StyleLearner
from core.video_analyzer import VideoAnalyzer
from core.video_editor import VideoEditor
from memory.memory_store import MemoryStore
from routers import (
    admin_router,
    auth_router,
    jobs_router,
    pages_router,
    profiles_router,
    studio_router,
    workspace_router,
)
from routers.deps import AppContext
from services import (
    AuthService,
    JobService,
    MemoryService,
    ProfileService,
    ServiceError,
    StudioService,
    VideoHistoryService,
    WorkspaceService,
)

logger = logging.getLogger(__name__)

_INSECURE_DEFAULT_JWT_SECRETS = {"video-ai-editor-dev-jwt-secret-change-in-production-2026", "", "changeme"}


def _warn_insecure_defaults(settings) -> None:
    """Log loud warnings when the app runs with the public default JWT secret / admin password."""
    if (settings.jwt_secret_key or "").strip() in _INSECURE_DEFAULT_JWT_SECRETS:
        logger.warning(
            "JWT_SECRET_KEY đang dùng giá trị mặc định công khai: ai cũng có thể giả mạo token đăng nhập. "
            "Hãy đặt JWT_SECRET_KEY ngẫu nhiên (vd: python -c \"import secrets; print(secrets.token_urlsafe(48))\") "
            "trước khi deploy."
        )
    if settings.default_admin_password == "Admin@123":
        logger.warning(
            "DEFAULT_ADMIN_PASSWORD đang là 'Admin@123'. Hãy đổi mật khẩu admin trước khi mở hệ thống ra Internet."
        )


def _install_windows_proactor_disconnect_filter(loop: asyncio.AbstractEventLoop) -> None:
    """Suppress benign WinError 10054 logs emitted when browsers abort range requests on Windows."""
    if sys.platform != "win32":
        return
    prev_handler = loop.get_exception_handler()

    def _filtered_handler(active_loop: asyncio.AbstractEventLoop, context: dict) -> None:
        exc = context.get("exception")
        if isinstance(exc, ConnectionResetError):
            winerr = getattr(exc, "winerror", None)
            if winerr == 10054 or exc.errno == 10054:
                msg = str(context.get("message", ""))
                handle_str = str(context.get("handle", ""))
                if "_call_connection_lost" in msg or "_call_connection_lost" in handle_str:
                    return
        if prev_handler is not None:
            prev_handler(active_loop, context)
        else:
            active_loop.default_exception_handler(context)

    loop.set_exception_handler(_filtered_handler)


def create_app() -> FastAPI:
    """Create and configure the FastAPI application with multi-user isolation & security."""
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_format)
    init_sentry(settings.sentry_dsn)
    _warn_insecure_defaults(settings)

    db = DatabaseManager(settings.resolved_database_url)
    db.init_db()
    ensure_default_admin(db, settings)

    claude_client = ClaudeClient(settings=settings)
    export_manager = ExportManager(settings=settings)
    email_service = EmailService(settings=settings)
    quota_manager = QuotaManager(db=db, settings=settings)
    storage_service = StorageService(settings=settings)
    memory_store = MemoryStore(memory_dir=settings.memory_dir, assets_dir=settings.assets_dir)
    rate_limiter = RateLimiter()
    video_analyzer = VideoAnalyzer(settings=settings)
    style_learner = StyleLearner(claude_client=claude_client, settings=settings)
    editing_planner = EditingPlanner(claude_client=claude_client, settings=settings)
    video_editor = VideoEditor(settings=settings)
    quality_control = QualityControlEngine(settings=settings, analyzer=video_analyzer)

    auth_service = AuthService(db=db, settings=settings, email_service=email_service)
    workspace_service = WorkspaceService(
        settings=settings,
        db=db,
        export_manager=export_manager,
        claude_client=claude_client,
        storage_service=storage_service,
        video_analyzer=video_analyzer,
    )
    video_history_service = VideoHistoryService(db=db)
    profile_service = ProfileService(
        settings=settings,
        db=db,
        workspace_service=workspace_service,
        video_analyzer=video_analyzer,
        style_learner=style_learner,
        memory_store=memory_store,
    )
    memory_service = MemoryService(settings=settings, db=db)
    studio_service = StudioService(
        settings=settings,
        db=db,
        export_manager=export_manager,
        workspace_service=workspace_service,
        profile_service=profile_service,
        memory_service=memory_service,
        video_analyzer=video_analyzer,
        editing_planner=editing_planner,
        video_editor=video_editor,
        quality_control=quality_control,
    )
    job_service = JobService(
        settings=settings,
        db=db,
        export_manager=export_manager,
        workspace_service=workspace_service,
        profile_service=profile_service,
        video_analyzer=video_analyzer,
        editing_planner=editing_planner,
        video_editor=video_editor,
        quality_control=quality_control,
        quota_manager=quota_manager,
        email_service=email_service,
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        _install_windows_proactor_disconnect_filter(asyncio.get_running_loop())
        yield

    app = FastAPI(
        title="Framemint — AI Video Editing Automation API",
        version="2.3.0",
        description="Multi-user Production FastAPI Backend cho Framemint.",
        lifespan=lifespan,
    )
    app.state.db = db
    app.state.ctx = AppContext(
        settings=settings,
        db=db,
        claude_client=claude_client,
        export_manager=export_manager,
        memory_store=memory_store,
        rate_limiter=rate_limiter,
        auth_service=auth_service,
        workspace_service=workspace_service,
        video_history_service=video_history_service,
        profile_service=profile_service,
        memory_service=memory_service,
        studio_service=studio_service,
        job_service=job_service,
        email_service=email_service,
        quota_manager=quota_manager,
        storage_service=storage_service,
    )

    @app.exception_handler(ServiceError)
    def handle_service_error(_request: Request, exc: ServiceError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})

    @app.exception_handler(QuotaExceededError)
    def handle_quota_error(_request: Request, exc: QuotaExceededError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})

    @app.middleware("http")
    async def add_security_headers(request: Request, call_next):
        path = request.url.path
        if path.startswith("/static/"):
            rel_static = path[len("/static/"):]
            segments = [seg for seg in rel_static.split("/") if seg]
            lower_path = path.lower()
            if (
                lower_path.endswith((".map", ".py", ".env", ".bak", ".sql"))
                or any(seg.startswith(".") for seg in segments)
            ):
                return JSONResponse(status_code=404, content={"detail": "Not found"})
        response = await call_next(request)
        response.headers.setdefault("X-Request-ID", uuid.uuid4().hex[:12])
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        if settings.protect_web_source:
            response.headers.setdefault("X-Robots-Tag", "noindex, nofollow")
        if path in ("/", "/login", "/register") or path.startswith("/static/"):
            response.headers["Cache-Control"] = "no-cache, must-revalidate"
        return response

    raw_origins = [o.strip() for o in (settings.cors_origins or "*").split(",") if o.strip()]
    allow_origins = raw_origins or ["*"]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allow_origins,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    if settings.frontend_dir.exists():
        app.mount("/static", StaticFiles(directory=str(settings.frontend_dir)), name="static")

    app.include_router(pages_router)
    app.include_router(auth_router)
    app.include_router(admin_router)
    app.include_router(profiles_router)
    app.include_router(workspace_router)
    app.include_router(studio_router)
    app.include_router(jobs_router)

    return app


app = create_app()
