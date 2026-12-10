"""FastAPI Backend serving the Web Dashboard and REST API endpoints."""

from __future__ import annotations

import logging
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Ensure video_ai_editor root is importable regardless of launch CWD
_PACKAGE_ROOT = Path(__file__).resolve().parent.parent
if str(_PACKAGE_ROOT) not in sys.path:
    sys.path.insert(0, str(_PACKAGE_ROOT))

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from claude_integration.claude_client import ClaudeClient
from claude_integration.mcp_server import build_mcp_manifest
from config.settings import get_settings
from core.export_manager import ExportManager, ExportManagerError
from core.schemas import (
    ExportConfigRequest,
    ExportConfigResponse,
    ExportTestResponse,
    HealthResponse,
    PingRequest,
    PingResponse,
)
from core.style_learner import ProfileNotFoundError, list_profiles, load_profile

logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()
    export_manager = ExportManager(settings=settings)
    claude_client = ClaudeClient(settings=settings)

    app = FastAPI(
        title="AI Video Editing Automation API",
        version="1.0.0",
        description="Backend Python (FastAPI) kết nối Frontend Dashboard cho hệ thống video_ai_editor.",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    if settings.frontend_dir.exists():
        app.mount("/static", StaticFiles(directory=str(settings.frontend_dir)), name="static")

    @app.get("/", include_in_schema=False)
    def serve_index() -> FileResponse:
        index_path = settings.frontend_dir / "index.html"
        if not index_path.exists():
            raise HTTPException(status_code=404, detail="Không tìm thấy frontend/index.html")
        return FileResponse(index_path)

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
        )

    @app.post("/api/ping", response_model=PingResponse)
    def ping_backend(payload: PingRequest) -> PingResponse:
        now = datetime.now(timezone.utc)
        return PingResponse(
            backend_status="connected",
            echo=payload.message,
            reply=f"Python Backend đã nhận thông điệp: '{payload.message}'",
            client_time=payload.client_time,
            received_at=now,
        )

    @app.get("/api/profiles")
    def get_profiles() -> dict[str, Any]:
        profiles = list_profiles(settings.profiles_dir)
        return {"count": len(profiles), "profiles": profiles}

    @app.get("/api/profiles/{profile_name}")
    def get_profile_detail(profile_name: str) -> dict[str, Any]:
        try:
            profile = load_profile(settings.profiles_dir, profile_name)
        except ProfileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return profile.model_dump()

    @app.get("/api/config/export-dir", response_model=ExportConfigResponse)
    def get_export_dir_config() -> ExportConfigResponse:
        export_dir, source = export_manager.get_export_dir_info()
        return ExportConfigResponse(
            export_dir=str(export_dir),
            exists=export_dir.exists(),
            writable=export_manager.is_dir_writable(export_dir),
            source=source,
        )

    @app.post("/api/config/export-dir", response_model=ExportConfigResponse)
    def update_export_dir_config(payload: ExportConfigRequest) -> ExportConfigResponse:
        try:
            saved_dir = export_manager.set_export_dir(
                target_dir=payload.export_dir,
                create_if_missing=payload.create_if_missing,
            )
        except ExportManagerError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        _, source = export_manager.get_export_dir_info()
        return ExportConfigResponse(
            export_dir=str(saved_dir),
            exists=saved_dir.exists(),
            writable=export_manager.is_dir_writable(saved_dir),
            source=source,
        )

    @app.post("/api/export/test", response_model=ExportTestResponse)
    def test_local_export() -> ExportTestResponse:
        try:
            saved_file = export_manager.write_test_export_artifact()
        except ExportManagerError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        return ExportTestResponse(
            status="saved",
            saved_path=str(saved_file),
            export_dir=str(saved_file.parent),
            filename=saved_file.name,
            size_bytes=saved_file.stat().st_size,
        )

    @app.get("/api/system/architecture")
    def get_system_architecture() -> dict[str, Any]:
        core_modules = [
            ("core/video_analyzer.py", "Phase 2", "Phân tích Visual, Editing, Audio & Subtitle"),
            ("core/style_learner.py", "Phase 3-4", "One-Time Style Learning & Nạp 5-file Profile"),
            ("core/editing_planner.py", "Phase 5", "Lập EditingPlan thích ứng qua Claude + Pydantic"),
            ("core/video_editor.py", "Phase 5-7", "Pipeline dựng & render FFmpeg / GPU / CPU"),
            ("core/subtitle_engine.py", "Phase 6", "ASR & phụ đề động highlight từ khóa"),
            ("core/audio_engine.py", "Phase 6", "BGM, SFX, Audio Ducking & Beat Sync"),
            ("core/transition_engine.py", "Phase 6", "Chuyển cảnh, zoom & camera motion"),
            ("core/quality_control.py", "Phase 7", "Kiểm tra chất lượng, Preview & Rollback"),
            ("core/export_manager.py", "Ready", "Tự động lưu video đầu ra về thư mục máy tính"),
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
            for name in ("config", "profiles", "input", "output", "assets", "core", "claude_integration", "memory", "templates", "docs", "api", "frontend", "tests")
            if (settings.base_dir / name).is_dir()
        ]
        return {
            "claude_api_configured": claude_client.is_configured(),
            "mcp_tools": build_mcp_manifest()["tools"],
            "directories": directories,
            "modules": modules_status,
        }

    return app


app = create_app()
