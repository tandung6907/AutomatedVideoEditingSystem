"""Workspace file scanning, per-user media isolation, upload limits, and Auto-Export service."""

from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import delete

from claude_integration.claude_client import ClaudeClient
from config.settings import Settings
from core.database import DatabaseManager
from core.export_manager import ExportManager, ExportManagerError
from core.folder_dialog import FolderDialogError, open_native_folder_dialog
from core.media_tools import get_ai_engine_capabilities, get_media_tools_status
from core.media_validator import validate_video_duration_limit, validate_video_magic_bytes
from core.storage import StorageService
from core.video_analyzer import VideoAnalyzer
from models import EditingVideoModel, ExportedVideoModel, UserModel, UserUsageLogModel
from schemas.export import ExportConfigRequest, ExportConfigResponse, ExportTestResponse
from services.exceptions import ServiceError

ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm", ".avi"}
ALLOWED_OVERLAY_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
ALLOWED_VOICEOVER_AUDIO_EXTENSIONS = {".webm", ".wav", ".mp3", ".m4a", ".ogg"}
ALLOWED_STREAMABLE_EXTENSIONS = ALLOWED_VIDEO_EXTENSIONS | {
    ".mp3",
    ".wav",
    ".aac",
    ".m4a",
    ".ogg",
    ".srt",
    ".jpg",
    ".jpeg",
    ".png",
    ".webp",
    ".gif",
}


class WorkspaceService:
    """Manages user-scoped media directories, uploads, streaming, and Auto-Export."""

    def __init__(
        self,
        settings: Settings,
        db: DatabaseManager,
        export_manager: ExportManager,
        claude_client: ClaudeClient,
        storage_service: StorageService | None = None,
        video_analyzer: VideoAnalyzer | None = None,
    ) -> None:
        self.settings = settings
        self.db = db
        self.export_manager = export_manager
        self.claude_client = claude_client
        self.storage_service = storage_service or StorageService(settings=settings)
        self.video_analyzer = video_analyzer or VideoAnalyzer(settings=settings)

    def user_input_dir(self, current_user: UserModel) -> Path:
        return self.settings.input_dir / f"user_{current_user.id}"

    def user_output_dir(self, current_user: UserModel) -> Path:
        return self.settings.output_dir / f"user_{current_user.id}"

    def user_memory_dir(self, current_user: UserModel) -> Path:
        return self.settings.memory_dir / f"user_{current_user.id}"

    def user_profiles_dir(self, current_user: UserModel) -> Path:
        return self.settings.profiles_dir / "users" / f"user_{current_user.id}"

    def allowed_media_roots(self, current_user: UserModel) -> list[Path]:
        roots = [
            self.user_input_dir(current_user).resolve(),
            self.user_output_dir(current_user).resolve(),
        ]
        if current_user.role == "admin":
            export_dir, _ = self.export_manager.get_export_dir_info()
            roots.append(export_dir.resolve())
        return roots

    def _is_path_allowed_for_user(self, resolved: Path, current_user: UserModel) -> bool:
        if any(resolved.is_relative_to(root) for root in self.allowed_media_roots(current_user)):
            return True
        if current_user.role == "admin":
            # Admin may access top-level shared input/output files, but NOT other users' private folders
            in_root = self.settings.input_dir.resolve()
            out_root = self.settings.output_dir.resolve()
            for shared_root in (in_root, out_root):
                if resolved.is_relative_to(shared_root):
                    rel_parts = resolved.relative_to(shared_root).parts
                    if rel_parts and rel_parts[0].startswith("user_") and rel_parts[0] != f"user_{current_user.id}":
                        return False
                    return True
        return False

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

    def resolve_video_path(self, raw_path: str, current_user: UserModel) -> Path:
        """Resolve a video path strictly scoped to `current_user`."""
        cleaned = raw_path.strip()
        if not cleaned:
            raise ServiceError(400, "Đường dẫn video không được để trống.")

        candidate = Path(cleaned).expanduser()
        if candidate.is_absolute():
            resolved = candidate.resolve()
            if not resolved.is_file():
                raise ServiceError(404, f"Không tìm thấy file video: {cleaned}")
            if not self._is_path_allowed_for_user(resolved, current_user):
                raise ServiceError(403, "Bạn không có quyền truy cập file media của người dùng khác.")
            return resolved

        norm = cleaned.replace("\\", "/").lstrip("./")
        u_in = self.user_input_dir(current_user)
        u_out = self.user_output_dir(current_user)
        in_prefix = f"input/user_{current_user.id}/"
        out_prefix = f"output/user_{current_user.id}/"

        candidates: list[Path] = []
        if norm.startswith(in_prefix):
            candidates.append(u_in / norm[len(in_prefix) :])
        if norm.startswith(out_prefix):
            candidates.append(u_out / norm[len(out_prefix) :])
        candidates.extend([u_in / norm, u_out / norm, self.settings.base_dir / norm])
        if norm.startswith("input/"):
            candidates.append(self.settings.input_dir / norm[len("input/") :])
        if norm.startswith("output/"):
            candidates.append(self.settings.output_dir / norm[len("output/") :])

        for item in candidates:
            resolved = item.resolve()
            if resolved.is_file():
                if not self._is_path_allowed_for_user(resolved, current_user):
                    raise ServiceError(
                        403, "Bạn không có quyền truy cập file media của người dùng khác."
                    )
                return resolved

        raise ServiceError(404, f"Không tìm thấy file video: {cleaned}")

    def resolve_streamable_media(self, raw_path: str, current_user: UserModel) -> Path:
        """Resolve a streamable media file in current_user's folders or read-only assets/."""
        cleaned = (raw_path or "").strip()
        if not cleaned:
            raise ServiceError(400, "Đường dẫn media không được để trống.")

        assets_root = self.settings.assets_dir.resolve()
        norm = cleaned.replace("\\", "/").lstrip("./")
        asset_candidates = [
            assets_root / norm,
            assets_root / "bgm" / norm,
            assets_root / "sfx" / norm,
            assets_root / "broll" / norm,
        ]
        if norm.startswith("assets/"):
            asset_candidates.insert(0, assets_root / norm[len("assets/") :])

        for item in asset_candidates:
            resolved = item.resolve()
            if (
                resolved.is_file()
                and resolved.is_relative_to(assets_root)
                and resolved.suffix.lower() in ALLOWED_STREAMABLE_EXTENSIONS
            ):
                rel_parts = resolved.relative_to(assets_root).parts
                if rel_parts and rel_parts[0] in ("bgm", "sfx", "broll"):
                    return resolved

        resolved = self.resolve_video_path(raw_path, current_user)
        if resolved.suffix.lower() not in ALLOWED_STREAMABLE_EXTENSIONS:
            raise ServiceError(403, f"Định dạng file không được phép stream: {resolved.suffix}")
        return resolved

    def resolve_asset_or_user_file(self, raw_path: str, current_user: UserModel) -> Path:
        """Resolve a supporting file (BGM, font, SFX, B-roll, LUT, image, SRT) from assets/ or user folders."""
        cleaned = (raw_path or "").strip()
        if not cleaned:
            raise ServiceError(400, "Đường dẫn tài nguyên không được để trống.")

        assets_root = self.settings.assets_dir.resolve()
        candidate = Path(cleaned).expanduser()
        if candidate.is_absolute():
            resolved = candidate.resolve()
            if not resolved.is_file():
                raise ServiceError(404, f"Không tìm thấy file tài nguyên: {cleaned}")
            if resolved.is_relative_to(assets_root) or self._is_path_allowed_for_user(
                resolved, current_user
            ):
                return resolved
            raise ServiceError(403, "Không được phép truy cập đường dẫn ngoài thư mục hợp lệ.")

        norm = cleaned.replace("\\", "/").lstrip("./")
        asset_candidates = [
            assets_root / norm,
            assets_root / "bgm" / norm,
            assets_root / "fonts" / norm,
            assets_root / "sfx" / norm,
            assets_root / "broll" / norm,
            assets_root / "luts" / norm,
        ]
        if norm.startswith("assets/"):
            asset_candidates.insert(0, assets_root / norm[len("assets/") :])

        for item in asset_candidates:
            resolved = item.resolve()
            if resolved.is_file() and resolved.is_relative_to(assets_root):
                return resolved

        return self.resolve_video_path(cleaned, current_user)

    def save_uploaded_overlay(
        self, filename: str, content: bytes, current_user: UserModel
    ) -> dict[str, Any]:
        """Save an uploaded PNG/JPG/WebP/GIF overlay image into current_user's private overlays dir."""
        original_name = Path(filename or "overlay.png").name
        suffix = Path(original_name).suffix.lower() or ".png"
        if suffix not in ALLOWED_OVERLAY_IMAGE_EXTENSIONS:
            raise ServiceError(400, f"Định dạng ảnh không hỗ trợ: {suffix}")
        if not content:
            raise ServiceError(400, "File ảnh rỗng.")
        if len(content) > 20 * 1024 * 1024:
            raise ServiceError(413, "Ảnh phủ vượt quá giới hạn 20 MB.")

        dest_dir = self.user_input_dir(current_user) / "overlays"
        dest_dir.mkdir(parents=True, exist_ok=True)
        target = self.export_manager.resolve_unique_filepath(dest_dir, original_name)
        tmp = target.with_name(f".{target.name}.tmp")
        try:
            tmp.write_bytes(content)
            os.replace(tmp, target)
        finally:
            tmp.unlink(missing_ok=True)
        rel_path = f"input/user_{current_user.id}/overlays/{target.name}"
        return {
            "filename": target.name,
            "path": str(target),
            "relative_path": rel_path,
            "size_bytes": target.stat().st_size,
        }

    def save_uploaded_audio(
        self, filename: str, content: bytes, current_user: UserModel
    ) -> dict[str, Any]:
        """Save an uploaded voiceover/audio clip into current_user's private voiceovers dir."""
        original_name = Path(filename or "voiceover.webm").name
        suffix = Path(original_name).suffix.lower() or ".webm"
        if suffix not in ALLOWED_VOICEOVER_AUDIO_EXTENSIONS:
            raise ServiceError(400, f"Định dạng âm thanh không hỗ trợ: {suffix}")
        if not content:
            raise ServiceError(400, "File âm thanh rỗng.")
        if len(content) > 30 * 1024 * 1024:
            raise ServiceError(413, "File âm thanh vượt quá giới hạn 30 MB.")

        dest_dir = self.user_input_dir(current_user) / "voiceovers"
        dest_dir.mkdir(parents=True, exist_ok=True)
        target = self.export_manager.resolve_unique_filepath(dest_dir, original_name)
        tmp = target.with_name(f".{target.name}.tmp")
        try:
            tmp.write_bytes(content)
            os.replace(tmp, target)
        finally:
            tmp.unlink(missing_ok=True)
        dur = 0.0
        try:
            dur = float(self.video_analyzer.probe_metadata(target).duration_sec or 0.0)
        except Exception:
            dur = 0.0
        rel_path = f"input/user_{current_user.id}/voiceovers/{target.name}"
        return {
            "filename": target.name,
            "path": str(target),
            "relative_path": rel_path,
            "size_bytes": target.stat().st_size,
            "duration_sec": round(dur, 3),
        }

    def save_uploaded_video(
        self, filename: str, content: bytes, current_user: UserModel
    ) -> dict[str, Any]:
        """Persist an uploaded video atomically into current_user's private input directory."""
        original_name = Path(filename or "upload.mp4").name
        suffix = Path(original_name).suffix.lower() or ".mp4"
        if suffix not in ALLOWED_VIDEO_EXTENSIONS:
            raise ServiceError(400, f"Định dạng video không hỗ trợ: {suffix}")
        if not content:
            raise ServiceError(400, "File upload rỗng.")

        max_bytes = max(1, int(self.settings.max_upload_size_mb)) * 1024 * 1024
        if len(content) > max_bytes:
            raise ServiceError(
                413,
                f"Dung lượng video vượt quá giới hạn {self.settings.max_upload_size_mb} MB.",
            )

        magic_ok, magic_reason = validate_video_magic_bytes(content[:64], suffix)
        if not magic_ok:
            raise ServiceError(400, magic_reason)

        u_in = self.user_input_dir(current_user)
        u_in.mkdir(parents=True, exist_ok=True)
        target = self.export_manager.resolve_unique_filepath(u_in, original_name)
        tmp_path = target.with_name(f".{target.name}.tmp")
        try:
            tmp_path.write_bytes(content)
            try:
                validate_video_duration_limit(
                    tmp_path,
                    self.settings.max_video_duration_sec,
                    analyzer=self.video_analyzer,
                )
            except ValueError as exc:
                raise ServiceError(400, str(exc)) from exc
            os.replace(tmp_path, target)
        finally:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)

        return self._finalize_uploaded_record(target, current_user)

    async def save_uploaded_video_stream(
        self, filename: str, upload_file: Any, current_user: UserModel
    ) -> dict[str, Any]:
        """Stream-upload a video in 1MB chunks to disk, enforcing size, magic bytes & duration."""
        original_name = Path(filename or "upload.mp4").name
        suffix = Path(original_name).suffix.lower() or ".mp4"
        if suffix not in ALLOWED_VIDEO_EXTENSIONS:
            raise ServiceError(400, f"Định dạng video không hỗ trợ: {suffix}")

        max_bytes = max(1, int(self.settings.max_upload_size_mb)) * 1024 * 1024
        u_in = self.user_input_dir(current_user)
        u_in.mkdir(parents=True, exist_ok=True)
        target = self.export_manager.resolve_unique_filepath(u_in, original_name)
        tmp_path = target.with_name(f".{target.name}.tmp")

        total_bytes = 0
        header_buf = bytearray()
        try:
            with tmp_path.open("wb") as fh:
                while True:
                    chunk = await upload_file.read(1024 * 1024)
                    if not chunk:
                        break
                    total_bytes += len(chunk)
                    if total_bytes > max_bytes:
                        raise ServiceError(
                            413,
                            f"Dung lượng video vượt quá giới hạn {self.settings.max_upload_size_mb} MB.",
                        )
                    if len(header_buf) < 64:
                        header_buf.extend(chunk[: 64 - len(header_buf)])
                    fh.write(chunk)

            if total_bytes == 0:
                raise ServiceError(400, "File upload rỗng.")

            magic_ok, magic_reason = validate_video_magic_bytes(bytes(header_buf), suffix)
            if not magic_ok:
                raise ServiceError(400, magic_reason)

            try:
                validate_video_duration_limit(
                    tmp_path,
                    self.settings.max_video_duration_sec,
                    analyzer=self.video_analyzer,
                )
            except ValueError as exc:
                raise ServiceError(400, str(exc)) from exc

            os.replace(tmp_path, target)
        finally:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)

        return self._finalize_uploaded_record(target, current_user)

    def _finalize_uploaded_record(self, target: Path, current_user: UserModel) -> dict[str, Any]:
        size_bytes = target.stat().st_size
        rel_path = f"input/user_{current_user.id}/{target.name}"
        with self.db.session_scope() as session:
            self.db.log_activity(
                session,
                current_user.id,
                current_user.username,
                "video_upload",
                f"Upload video '{target.name}' ({size_bytes} bytes) vào {rel_path}.",
            )

        return {
            "status": "uploaded",
            "filename": target.name,
            "path": str(target),
            "relative_path": rel_path,
            "size_bytes": size_bytes,
        }

    def delete_user_file(self, raw_path: str, current_user: UserModel) -> dict[str, Any]:
        """Delete a file strictly inside current_user's input, output, or (for admin) export directory."""
        resolved = self.resolve_video_path(raw_path, current_user)
        u_in = self.user_input_dir(current_user).resolve()
        u_out = self.user_output_dir(current_user).resolve()
        in_own_workspace = resolved.is_relative_to(u_in) or resolved.is_relative_to(u_out)
        in_admin_export = False
        if not in_own_workspace and current_user.role == "admin":
            export_dir, _ = self.export_manager.get_export_dir_info()
            export_resolved = export_dir.resolve()
            if resolved.is_relative_to(export_resolved):
                rel_parts = resolved.relative_to(export_resolved).parts
                if not (rel_parts and rel_parts[0].startswith("user_") and rel_parts[0] != f"user_{current_user.id}"):
                    in_admin_export = True

        if not (in_own_workspace or in_admin_export):
            raise ServiceError(403, "Bạn chỉ có thể xóa file trong thư mục cá nhân của mình.")

        name = resolved.name
        resolved.unlink(missing_ok=True)
        for companion in (
            resolved.with_name(f"{resolved.stem}.qc_report.json"),
            resolved.with_suffix(".ass"),
        ):
            if companion.is_file():
                companion.unlink(missing_ok=True)

        with self.db.session_scope() as session:
            self.db.log_activity(
                session,
                current_user.id,
                current_user.username,
                "video_delete",
                f"Xóa file cá nhân '{name}'.",
            )
        return {"status": "deleted", "filename": name}

    def delete_user_account_data(self, current_user: UserModel) -> dict[str, Any]:
        """Wipe all personal media, profiles, memory, and video history for `current_user`."""
        removed_dirs: list[str] = []
        for d in (
            self.user_input_dir(current_user),
            self.user_output_dir(current_user),
            self.user_memory_dir(current_user),
            self.user_profiles_dir(current_user),
        ):
            if d.exists():
                shutil.rmtree(d, ignore_errors=True)
                removed_dirs.append(str(d))

        with self.db.session_scope() as session:
            session.execute(
                delete(EditingVideoModel).where(EditingVideoModel.user_id == current_user.id)
            )
            session.execute(
                delete(ExportedVideoModel).where(ExportedVideoModel.user_id == current_user.id)
            )
            session.execute(
                delete(UserUsageLogModel).where(UserUsageLogModel.user_id == current_user.id)
            )
            self.db.log_activity(
                session,
                current_user.id,
                current_user.username,
                "account_data_wipe",
                "Người dùng đã xóa toàn bộ video và dữ liệu cá nhân.",
            )
        return {"status": "wiped", "cleared_directories": len(removed_dirs)}

    def presign_upload(
        self, filename: str, content_type: str, current_user: UserModel
    ) -> dict[str, Any]:
        safe_name = Path(filename or "upload.mp4").name
        suffix = Path(safe_name).suffix.lower() or ".mp4"
        if suffix not in ALLOWED_VIDEO_EXTENSIONS:
            raise ServiceError(400, f"Định dạng video không hỗ trợ: {suffix}")
        object_key = f"users/user_{current_user.id}/input/{safe_name}"
        return self.storage_service.generate_presigned_upload_url(
            object_key, content_type=content_type or "video/mp4"
        )

    def presign_download(self, object_key: str, current_user: UserModel) -> dict[str, Any]:
        cleaned = object_key.strip().lstrip("/")
        prefix = f"users/user_{current_user.id}/"
        if cleaned.startswith("users/") and not cleaned.startswith(prefix) and current_user.role != "admin":
            raise ServiceError(403, "Không có quyền tải file của người dùng khác.")
        return self.storage_service.generate_presigned_download_url(cleaned)

    def get_workspace_files(self, current_user: UserModel) -> dict[str, Any]:
        export_dir, _ = self.export_manager.get_export_dir_info()
        media_status = get_media_tools_status(self.settings)
        capabilities = get_ai_engine_capabilities(self.settings)
        u_in = self.user_input_dir(current_user)
        u_out = self.user_output_dir(current_user)

        export_files = (
            self.list_dir_files(export_dir)
            if current_user.role == "admin"
            else self.list_dir_files(u_out)
        )

        return {
            "python_pid": os.getpid(),
            "user_id": current_user.id,
            "workspace_dir": str(self.settings.base_dir),
            "ffmpeg_available": media_status["ffmpeg_available"],
            "ffprobe_available": media_status["ffprobe_available"],
            "probe_backend": media_status["probe_backend"],
            "capabilities": capabilities,
            "claude_api_configured": self.claude_client.is_configured(),
            "input_dir": str(u_in),
            "output_dir": str(u_out),
            "export_dir": str(export_dir if current_user.role == "admin" else u_out),
            "input_files": self.list_dir_files(u_in),
            "output_files": self.list_dir_files(u_out),
            "export_files": export_files,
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

    def browse_export_dir(self, current_user: UserModel) -> dict[str, Any]:
        """Open native OS folder picker on local server and persist chosen export folder."""
        current_cfg = self.get_export_dir_config()
        try:
            chosen = open_native_folder_dialog(
                initial_dir=current_cfg.export_dir,
                title="Chọn thư mục tự động lưu video (VideoAI Studio)",
            )
        except FolderDialogError as exc:
            raise ServiceError(400, str(exc)) from exc

        if not chosen:
            return {
                "status": "cancelled",
                "cancelled": True,
                "config": current_cfg.model_dump(mode="json"),
            }

        updated = self.update_export_dir_config(
            ExportConfigRequest(export_dir=chosen, create_if_missing=True),
            current_user,
        )
        return {
            "status": "selected",
            "cancelled": False,
            "config": updated.model_dump(mode="json"),
        }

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

    def save_video_to_local_dir(
        self,
        *,
        video_path: str,
        target_dir: str | None = None,
        filename: str | None = None,
        current_user: UserModel,
    ) -> dict[str, Any]:
        """Atomically copy an already-rendered video (and companion QC report) to a chosen local directory."""
        resolved = self.resolve_video_path(video_path, current_user)
        if target_dir and target_dir.strip():
            try:
                self.export_manager.set_export_dir(
                    target_dir=target_dir.strip(),
                    create_if_missing=True,
                )
            except ExportManagerError as exc:
                raise ServiceError(400, str(exc)) from exc

        desired_name = Path(filename.strip()).name if filename and filename.strip() else resolved.name
        if not Path(desired_name).suffix:
            desired_name += resolved.suffix or ".mp4"

        try:
            saved_file = self.export_manager.export_file_atomic(
                resolved,
                target_filename=desired_name,
            )
            qc_companion = resolved.with_name(f"{resolved.stem}.qc_report.json")
            if qc_companion.is_file():
                self.export_manager.export_file_atomic(
                    qc_companion,
                    target_filename=f"{saved_file.stem}.qc_report.json",
                )
        except ExportManagerError as exc:
            raise ServiceError(400, str(exc)) from exc

        size_bytes = saved_file.stat().st_size
        with self.db.session_scope() as session:
            self.db.log_activity(
                session,
                current_user.id,
                current_user.username,
                "video_export_local",
                f"Lưu video '{saved_file.name}' vào thư mục '{saved_file.parent}'.",
            )

        return {
            "status": "saved",
            "saved_path": str(saved_file),
            "export_dir": str(saved_file.parent),
            "filename": saved_file.name,
            "size_bytes": size_bytes,
        }

    def get_system_diagnostics(self, current_user: UserModel) -> dict[str, Any]:
        """Return runtime diagnostics for FFmpeg, GPU encoder, Whisper, Claude CLI, disk, and cache."""
        media_status = get_media_tools_status(self.settings)
        ffmpeg_bin = str(media_status.get("ffmpeg_bin") or self.settings.ffmpeg_bin or "ffmpeg")
        gpu_info: dict[str, Any] = {
            "codec": "libx264",
            "backend": "cpu_libx264",
            "is_gpu": False,
        }
        if media_status.get("ffmpeg_available"):
            try:
                from core.hardware_accel import detect_video_encoder

                enc = detect_video_encoder(
                    ffmpeg_bin,
                    self.settings.use_gpu,
                    preview=False,
                    probe_hardware=True,
                )
                gpu_info = {
                    "codec": enc.codec,
                    "backend": enc.backend,
                    "is_gpu": bool(enc.is_gpu),
                    "warning": enc.warning,
                }
            except Exception as exc:
                gpu_info["warning"] = str(exc)

        faster_whisper_installed = importlib.util.find_spec("faster_whisper") is not None
        cli_status: dict[str, Any] = {"ready": False, "installed": False}
        try:
            from claude_integration.local_cli_bridge import LocalClaudeCLIBridge

            cli_status = LocalClaudeCLIBridge(settings=self.settings).get_status()
        except Exception:
            pass

        disk_target = self.user_output_dir(current_user)
        while not disk_target.exists() and disk_target != disk_target.parent:
            disk_target = disk_target.parent
        free_gb = 0.0
        total_gb = 0.0
        try:
            usage = shutil.disk_usage(disk_target)
            free_gb = round(usage.free / (1024**3), 2)
            total_gb = round(usage.total / (1024**3), 2)
        except OSError:
            pass

        cache_bytes = 0
        cache_files = 0
        u_out = self.user_output_dir(current_user)
        if u_out.is_dir():
            for cache_name in (".thumbs", ".waveforms", ".tmp"):
                cdir = u_out / cache_name
                if cdir.is_dir():
                    for fp in cdir.rglob("*"):
                        if fp.is_file():
                            try:
                                cache_bytes += fp.stat().st_size
                                cache_files += 1
                            except OSError:
                                pass
            for fp in u_out.glob("*.tmp"):
                if fp.is_file():
                    try:
                        cache_bytes += fp.stat().st_size
                        cache_files += 1
                    except OSError:
                        pass

        return {
            "ffmpeg_available": bool(media_status.get("ffmpeg_available")),
            "ffprobe_available": bool(media_status.get("ffprobe_available")),
            "probe_backend": media_status.get("probe_backend"),
            "gpu_encoder": gpu_info,
            "whisper_model": self.settings.whisper_model,
            "faster_whisper_installed": faster_whisper_installed,
            "claude_cli": cli_status,
            "claude_api_configured": self.claude_client.is_configured(),
            "local_mode": bool(
                self.settings.local_mode and self.settings.api_host in ("127.0.0.1", "localhost")
            ),
            "protect_web_source": bool(self.settings.protect_web_source),
            "disk": {"free_gb": free_gb, "total_gb": total_gb},
            "cache": {
                "bytes": cache_bytes,
                "mb": round(cache_bytes / (1024 * 1024), 2),
                "files": cache_files,
            },
        }

    def cleanup_user_cache(self, current_user: UserModel) -> dict[str, Any]:
        """Safely delete ONLY thumbnail, waveform, and .tmp cache artifacts for `current_user`."""
        u_out = self.user_output_dir(current_user)
        removed_files = 0
        freed_bytes = 0
        if u_out.is_dir():
            for cache_name in (".thumbs", ".waveforms", ".tmp"):
                cdir = u_out / cache_name
                if cdir.is_dir():
                    for fp in list(cdir.rglob("*")):
                        if fp.is_file():
                            try:
                                freed_bytes += fp.stat().st_size
                                fp.unlink(missing_ok=True)
                                removed_files += 1
                            except OSError:
                                pass
                    shutil.rmtree(cdir, ignore_errors=True)
            for fp in list(u_out.glob("*.tmp")):
                if fp.is_file():
                    try:
                        freed_bytes += fp.stat().st_size
                        fp.unlink(missing_ok=True)
                        removed_files += 1
                    except OSError:
                        pass
        return {
            "status": "cleaned",
            "removed_files": removed_files,
            "freed_bytes": freed_bytes,
            "freed_mb": round(freed_bytes / (1024 * 1024), 2),
        }

    def open_local_folder(self, path_str: str, current_user: UserModel) -> dict[str, Any]:
        """Open a user-accessible folder in OS file explorer when running on localhost."""
        if self.settings.api_host not in ("127.0.0.1", "localhost"):
            raise ServiceError(403, "Chức năng mở thư mục chỉ hoạt động ở chế độ Local (localhost).")
        cleaned = (path_str or "").strip()
        if cleaned:
            target = Path(cleaned).expanduser()
            if not target.is_absolute():
                try:
                    resolved_file = self.resolve_video_path(cleaned, current_user)
                    target = resolved_file.parent
                except ServiceError:
                    target = self.user_output_dir(current_user)
            else:
                target = target.resolve()
                if target.is_file():
                    target = target.parent
                if not self._is_path_allowed_for_user(target, current_user):
                    # Also allow user's own dir itself
                    u_in = self.user_input_dir(current_user).resolve()
                    u_out = self.user_output_dir(current_user).resolve()
                    if target not in (u_in, u_out) and not (
                        target.is_relative_to(u_in) or target.is_relative_to(u_out)
                    ):
                        raise ServiceError(403, "Bạn không có quyền mở thư mục ngoài workspace cá nhân.")
        else:
            target = self.user_output_dir(current_user).resolve()

        target.mkdir(parents=True, exist_ok=True)
        try:
            if sys.platform == "win32":
                os.startfile(str(target))  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(target)])
            else:
                subprocess.Popen(["xdg-open", str(target)])
        except Exception as exc:
            raise ServiceError(500, f"Không thể mở thư mục '{target}': {exc}") from exc
        return {"status": "opened", "folder": str(target)}
