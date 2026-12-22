"""Pages (SSR HTML), Health, Ping, and Architecture status routes."""

from __future__ import annotations

import json
import os
import platform
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse

from claude_integration.mcp_server import build_mcp_manifest
from core.auth import PERMISSION_LABELS, ROLE_DESCRIPTIONS, ROLE_PERMISSIONS
from core.database import detect_database_backend
from core.style_learner import list_profiles
from models import UserModel
from routers.deps import AppContext, get_ctx, require_permission
from schemas.export import HealthResponse, PingRequest, PingResponse

router = APIRouter(tags=["pages"])

_BOOTSTRAP_MARKER = "<!--__PY_BOOTSTRAP__-->"


def _build_health(ctx: AppContext) -> HealthResponse:
    export_dir, _ = ctx.export_manager.get_export_dir_info()
    profiles = list_profiles(ctx.settings.profiles_dir)
    return HealthResponse(
        status="ok",
        service="video_ai_editor",
        python_version=platform.python_version(),
        platform=f"{platform.system()} {platform.release()}",
        server_time=datetime.now(timezone.utc),
        workspace_dir=str(ctx.settings.base_dir),
        auto_export_dir=str(export_dir),
        profiles_count=len(profiles),
        database_backend=detect_database_backend(ctx.db.database_url),
    )


def _render_frontend_html(ctx: AppContext, default_view: str) -> HTMLResponse:
    index_path = ctx.settings.frontend_dir / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="Không tìm thấy frontend/index.html")

    html_raw = index_path.read_text(encoding="utf-8")
    is_local_mode = bool(
        ctx.settings.local_mode and ctx.settings.api_host in ("127.0.0.1", "localhost")
    )
    bootstrap = {
        "rendered_by": "python-fastapi",
        "python_pid": os.getpid(),
        "default_view": default_view,
        "auth_required": True,
        "local_mode": is_local_mode,
        "protect_web_source": bool(ctx.settings.protect_web_source),
        "show_demo_admin_hint": ctx.settings.default_admin_password == "Admin@123",
        "health": _build_health(ctx).model_dump(mode="json"),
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


@router.get("/", include_in_schema=False, response_class=HTMLResponse)
def serve_index(ctx: AppContext = Depends(get_ctx)) -> HTMLResponse:
    return _render_frontend_html(ctx, default_view="register")


@router.get("/register", include_in_schema=False, response_class=HTMLResponse)
def serve_register(ctx: AppContext = Depends(get_ctx)) -> HTMLResponse:
    return _render_frontend_html(ctx, default_view="register")


@router.get("/login", include_in_schema=False, response_class=HTMLResponse)
def serve_login(ctx: AppContext = Depends(get_ctx)) -> HTMLResponse:
    return _render_frontend_html(ctx, default_view="login")


@router.get("/api/health", response_model=HealthResponse)
def health_check(ctx: AppContext = Depends(get_ctx)) -> HealthResponse:
    return _build_health(ctx)


@router.post("/api/ping", response_model=PingResponse)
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


@router.get("/api/system/architecture")
def get_system_architecture(
    ctx: AppContext = Depends(get_ctx),
    _current_user: UserModel = Depends(require_permission("dashboard:view")),
) -> dict[str, Any]:
    core_modules = [
        ("schemas/", "Ready", "Pydantic schemas tách riêng theo domain"),
        ("services/", "Ready", "Business services tách riêng khỏi HTTP layer"),
        ("routers/", "Ready", "FastAPI routers phân chia theo domain"),
        ("models/user.py", "Ready", "ORM UserModel (bảng users)"),
        ("models/audit_log.py", "Ready", "ORM AuditLogModel (bảng audit_logs)"),
        ("models/video.py", "Ready", "ORM EditingVideoModel & ExportedVideoModel (tối đa 5 video)"),
        ("core/database.py", "Ready", "DatabaseManager, kết nối SQLite/PostgreSQL & rolling 5"),
        ("core/auth.py", "Ready", "Bcrypt Hash, PyJWT & Phân quyền RBAC"),
        ("core/media_tools.py", "Ready", "Giải quyết FFmpeg/FFprobe & PyAV fallback"),
        ("core/export_manager.py", "Ready", "Tự động lưu video đầu ra về thư mục máy tính"),
        ("core/video_analyzer.py", "Ready", "Phân tích Visual, Editing, Audio, Subtitle & ASR"),
        ("core/style_learner.py", "Ready", "One-Time Style Learning, 5-File Profile & YAML"),
        ("memory/memory_store.py", "Ready", "Persistent Memory (Preferences, Runs & Assets)"),
        ("core/editing_planner.py", "Ready", "Lập EditingPlan thích ứng (Hook-Main-Ending)"),
        ("core/video_editor.py", "Ready", "Rough-cut, xóa lặng & Smart Reframe 9:16/16:9/1:1"),
        ("core/quick_editor.py", "Ready", "Engine 14 thao tác FFmpeg nhanh cho Skill & Web Quick-Edit"),
        ("claude_integration/claude_client.py", "Ready", "Claude API client với retry & JSON parsing"),
        ("claude_integration/local_cli_bridge.py", "Ready", "Cầu nối Claude Pro CLI (claude -p) chạy local cho Web"),
        ("core/subtitle_engine.py", "Day 6", "ASR & phụ đề động highlight từ khóa"),
        ("core/audio_engine.py", "Day 6", "BGM, SFX, Audio Ducking & Beat Sync"),
        ("core/transition_engine.py", "Day 6", "Chuyển cảnh, zoom & camera motion"),
        ("core/quality_control.py", "Day 9", "Kiểm tra chất lượng, Preview & Rollback"),
        ("claude_integration/mcp_server.py", "Day 8", "MCP Server điều khiển qua Claude Code"),
    ]
    modules_status = []
    for rel_path, phase, purpose in core_modules:
        exists = (ctx.settings.base_dir / rel_path.rstrip("/")).exists()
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
            "schemas",
            "services",
            "routers",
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
        if (ctx.settings.base_dir / name).is_dir()
    ]
    return {
        "claude_api_configured": ctx.claude_client.is_configured(),
        "mcp_tools": build_mcp_manifest()["tools"],
        "directories": directories,
        "modules": modules_status,
    }
