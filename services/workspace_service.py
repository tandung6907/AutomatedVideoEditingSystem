"""Workspace file scanning, upload handling, secure media streaming, and Auto-Export service."""

from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from claude_integration.claude_client import ClaudeClient
from config.settings import Settings
from core.database import DatabaseManager
from core.export_manager import ExportManager, ExportManagerError
from core.media_tools import get_media_tools_status
from models import UserModel
from schemas.export import ExportConfigRequest, ExportConfigResponse, ExportTestResponse
from services.exceptions import ServiceError

ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm", ".avi"}


class WorkspaceService:
    """Manages local workspace directories, video uploads, streaming, and Auto-Export."""

    def __init__(
        self,
        settings: Settings,
        db: DatabaseManager,
        export_manager: ExportManager,
        claude_client: ClaudeClient,
    ) -> None:
        self.settings = settings
        self.db = db
        self.export_manager = export_manager
        self.claude_client = claude_client

    @staticmethod
    def list_dir_files(directory: Path, limit: int = 30) -> list[dict[str, Any]]:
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
                        "modified_at": datetime.fromtimestamp(
                            stat.st_mtime, tz=timezone.utc
                        ).isoformat(),
                        "path": str(entry),
                    },
                )
            )

        items.sort(key=lambda pair: pair[0], reverse=True)
        return [item for _, item in items[:limit]]

    def resolve_video_path(self, raw_path: str) -> Path:
        """Resolve a video path safely across absolute paths, input/, output/, and workspace."""
        cleaned = raw_path.strip()
        if not cleaned:
            raise ServiceError(400, "Đường dẫn video không được để trống.")
        candidate = Path(cleaned).expanduser()
        if candidate.is_absolute() and candidate.is_file():
            return candidate.resolve()

        norm = cleaned.replace("\\", "/").lstrip("./")
        candidates: list[Path] = [
            self.settings.base_dir / norm,
            self.settings.input_dir / norm,
            self.settings.output_dir / norm,
        ]
        if norm.startswith("input/"):
            candidates.insert(0, self.settings.input_dir / norm[len("input/") :])
        if norm.startswith("output/"):
            candidates.insert(0, self.settings.output_dir / norm[len("output/") :])

        for item in candidates:
            resolved = item.resolve()
            if resolved.is_file():
                return resolved
        raise ServiceError(404, f"Không tìm thấy file video: {cleaned}")

    def resolve_streamable_media(self, raw_path: str) -> Path:
        """Resolve a video file ONLY inside allowed media folders (input/, output/, export_dir)."""
        resolved = self.resolve_video_path(raw_path)
        if resolved.suffix.lower() not in ALLOWED_VIDEO_EXTENSIONS:
            raise ServiceError(403, f"Định dạng file không được phép stream: {resolved.suffix}")

        export_dir, _ = self.export_manager.get_export_dir_info()
        allowed_roots = [
            self.settings.input_dir.resolve(),
            self.settings.output_dir.resolve(),
            export_dir.resolve(),
        ]
        if not any(resolved.is_relative_to(root) for root in allowed_roots):
            raise ServiceError(403, "Không được phép truy cập file ngoài thư mục media hợp lệ.")
        return resolved

    def save_uploaded_video(
        self, filename: str, content: bytes, current_user: UserModel
    ) -> dict[str, Any]:
        """Persist an uploaded video atomically into settings.input_dir."""
        original_name = Path(filename or "upload.mp4").name
        suffix = Path(original_name).suffix.lower() or ".mp4"
        if suffix not in ALLOWED_VIDEO_EXTENSIONS:
            raise ServiceError(400, f"Định dạng video không hỗ trợ: {suffix}")
        if not content:
            raise ServiceError(400, "File upload rỗng.")

        self.settings.input_dir.mkdir(parents=True, exist_ok=True)
        target = self.export_manager.resolve_unique_filepath(self.settings.input_dir, original_name)
        tmp_path = target.with_name(f".{target.name}.tmp")
        try:
            tmp_path.write_bytes(content)
            os.replace(tmp_path, target)
        finally:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)

        size_bytes = target.stat().st_size
        with self.db.session_scope() as session:
            self.db.log_activity(
                session,
                current_user.id,
                current_user.username,
                "video_upload",
                f"Upload video '{target.name}' ({size_bytes} bytes) vào input/.",
            )

        return {
            "status": "uploaded",
            "filename": target.name,
            "path": str(target),
            "relative_path": f"input/{target.name}",
            "size_bytes": size_bytes,
        }

    def get_workspace_files(self) -> dict[str, Any]:
        export_dir, _ = self.export_manager.get_export_dir_info()
        media_status = get_media_tools_status(self.settings)
        return {
            "python_pid": os.getpid(),
            "workspace_dir": str(self.settings.base_dir),
            "ffmpeg_available": media_status["ffmpeg_available"],
            "ffprobe_available": media_status["ffprobe_available"],
            "probe_backend": media_status["probe_backend"],
            "claude_api_configured": self.claude_client.is_configured(),
            "input_dir": str(self.settings.input_dir),
            "output_dir": str(self.settings.output_dir),
            "export_dir": str(export_dir),
            "input_files": self.list_dir_files(self.settings.input_dir),
            "output_files": self.list_dir_files(self.settings.output_dir),
            "export_files": self.list_dir_files(export_dir),
        }

    def get_export_dir_config(self) -> ExportConfigResponse:
        export_dir, source = self.export_manager.get_export_dir_info()
        return ExportConfigResponse(
            export_dir=str(export_dir),
            exists=export_dir.exists(),
            writable=self.export_manager.is_dir_writable(export_dir),
            source=source,
        )

    def update_export_dir_config(
        self, payload: ExportConfigRequest, current_user: UserModel
    ) -> ExportConfigResponse:
        try:
            saved_dir = self.export_manager.set_export_dir(
                target_dir=payload.export_dir,
                create_if_missing=payload.create_if_missing,
            )
        except ExportManagerError as exc:
            raise ServiceError(400, str(exc)) from exc

        with self.db.session_scope() as session:
            self.db.log_activity(
                session,
                current_user.id,
                current_user.username,
                "export_dir_update",
                f"Đổi thư mục Auto-Export thành: {saved_dir}",
            )

        _, source = self.export_manager.get_export_dir_info()
        return ExportConfigResponse(
            export_dir=str(saved_dir),
            exists=saved_dir.exists(),
            writable=self.export_manager.is_dir_writable(saved_dir),
            source=source,
        )

    def run_export_test(self, current_user: UserModel) -> ExportTestResponse:
        try:
            saved_file = self.export_manager.write_test_export_artifact()
        except ExportManagerError as exc:
            raise ServiceError(400, str(exc)) from exc

        size_bytes = saved_file.stat().st_size
        with self.db.session_scope() as session:
            self.db.add_exported_video(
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
            self.db.log_activity(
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
