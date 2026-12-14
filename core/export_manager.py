"""Local computer auto-export manager with atomic writes and collision-safe naming."""

from __future__ import annotations

import json
import logging
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from config.settings import Settings, get_settings

logger = logging.getLogger(__name__)


class ExportManagerError(Exception):
    """Raised when the configured local export directory is invalid or unwritable."""


class ExportManager:
    """Manages persisting and writing finished outputs to a user-chosen local folder."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def _read_runtime_config(self) -> dict[str, str]:
        config_path = self.settings.runtime_config_path
        if not config_path.exists():
            return {}
        try:
            data = json.loads(config_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning("Failed to read runtime_config.json: %s", exc)
            return {}

    def _write_runtime_config(self, payload: dict[str, str]) -> None:
        config_path = self.settings.runtime_config_path
        config_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = config_path.with_suffix(".tmp")
        tmp_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp_path, config_path)

    def get_export_dir_info(self) -> tuple[Path, Literal["runtime_config", "env", "default_output"]]:
        """Return active export directory and where it was resolved from."""
        runtime = self._read_runtime_config()
        runtime_dir = str(runtime.get("auto_export_dir", "")).strip()
        if runtime_dir:
            return Path(runtime_dir).expanduser().resolve(), "runtime_config"
        if self.settings.auto_export_dir.strip():
            return Path(self.settings.auto_export_dir.strip()).expanduser().resolve(), "env"
        return self.settings.output_dir.resolve(), "default_output"

    def is_dir_writable(self, directory: Path) -> bool:
        """Verify directory exists and allows creating/deleting a temporary probe file."""
        if not directory.exists() or not directory.is_dir():
            return False
        probe = directory / f".write_probe_{os.getpid()}.tmp"
        try:
            probe.write_text("ok", encoding="utf-8")
            probe.unlink()
            return True
        except OSError:
            return False

    def set_export_dir(self, target_dir: str, create_if_missing: bool = True) -> Path:
        """Validate, optionally create, and persist the local auto-export folder."""
        cleaned = target_dir.strip()
        if not cleaned:
            raise ExportManagerError("Đường dẫn thư mục xuất file không được để trống.")

        resolved = Path(cleaned).expanduser()
        if not resolved.is_absolute():
            resolved = (self.settings.base_dir / resolved).resolve()
        else:
            resolved = resolved.resolve()

        if resolved.exists() and not resolved.is_dir():
            raise ExportManagerError(f"Đường dẫn tồn tại nhưng không phải thư mục: {resolved}")

        if not resolved.exists():
            if not create_if_missing:
                raise ExportManagerError(f"Thư mục chưa tồn tại: {resolved}")
            try:
                resolved.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                raise ExportManagerError(f"Không thể tạo thư mục {resolved}: {exc}") from exc

        if not self.is_dir_writable(resolved):
            raise ExportManagerError(f"Không có quyền ghi vào thư mục: {resolved}")

        runtime = self._read_runtime_config()
        runtime["auto_export_dir"] = str(resolved)
        self._write_runtime_config(runtime)
        logger.info("Configured local auto_export_dir=%s", resolved)
        return resolved

    def resolve_unique_filepath(self, target_dir: Path, filename: str) -> Path:
        """Return a collision-safe filepath so existing files are never overwritten."""
        safe_name = Path(filename).name
        candidate = target_dir / safe_name
        if not candidate.exists():
            return candidate

        stem = candidate.stem
        suffix = candidate.suffix
        counter = 2
        while True:
            numbered = target_dir / f"{stem}_v{counter}{suffix}"
            if not numbered.exists():
                return numbered
            counter += 1

    def export_file_atomic(self, source_path: Path, target_filename: str | None = None) -> Path:
        """Copy rendered artifact into the local auto-export folder atomically."""
        if not source_path.exists() or not source_path.is_file():
            raise ExportManagerError(f"Không tìm thấy file nguồn để export: {source_path}")

        export_dir, _ = self.get_export_dir_info()
        export_dir.mkdir(parents=True, exist_ok=True)
        if not self.is_dir_writable(export_dir):
            raise ExportManagerError(f"Thư mục đích không có quyền ghi: {export_dir}")

        destination = self.resolve_unique_filepath(export_dir, target_filename or source_path.name)
        tmp_dest = destination.with_name(f".{destination.name}.tmp")
        try:
            shutil.copy2(source_path, tmp_dest)
            os.replace(tmp_dest, destination)
        except OSError as exc:
            if tmp_dest.exists():
                tmp_dest.unlink(missing_ok=True)
            raise ExportManagerError(f"Lỗi khi lưu file về máy tính: {exc}") from exc

        logger.info("Auto-exported file to local machine: %s", destination)
        return destination

    def write_test_export_artifact(self) -> Path:
        """Write a small verification file into the configured local folder via atomic rename."""
        export_dir, _ = self.get_export_dir_info()
        export_dir.mkdir(parents=True, exist_ok=True)
        if not self.is_dir_writable(export_dir):
            raise ExportManagerError(f"Thư mục đích không có quyền ghi: {export_dir}")

        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        destination = self.resolve_unique_filepath(export_dir, f"export_connection_test_{stamp}.txt")
        tmp_dest = destination.with_name(f".{destination.name}.tmp")
        payload = (
            "AI Video Editing Automation - Local Auto-Export Verification\n"
            f"Timestamp (UTC): {datetime.now(timezone.utc).isoformat()}\n"
            f"Export Directory: {export_dir}\n"
            "Status: OK - Python Backend can save finished files here automatically.\n"
        )
        tmp_dest.write_text(payload, encoding="utf-8")
        os.replace(tmp_dest, destination)
        logger.info("Wrote test export artifact to %s", destination)
        return destination

    def export_with_qc_report(
        self,
        video_path: Path,
        qc_report: Any | None = None,
        target_filename: str | None = None,
    ) -> tuple[Path, Path | None]:
        """Atomically export a finished video and its companion .qc_report.json file."""
        exported_video = self.export_file_atomic(video_path, target_filename=target_filename)
        if qc_report is None:
            return exported_video, None

        if hasattr(qc_report, "model_dump"):
            payload = qc_report.model_dump(mode="json")
        elif isinstance(qc_report, dict):
            payload = dict(qc_report)
        else:
            raise ExportManagerError("Định dạng qc_report không hợp lệ.")

        payload["exported_video_path"] = str(exported_video)
        qc_dest = exported_video.with_name(f"{exported_video.stem}.qc_report.json")
        tmp_qc = qc_dest.with_name(f".{qc_dest.name}.tmp")
        try:
            tmp_qc.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp_qc, qc_dest)
        except OSError as exc:
            if tmp_qc.exists():
                tmp_qc.unlink(missing_ok=True)
            raise ExportManagerError(f"Lỗi khi lưu file QC report về máy tính: {exc}") from exc

        logger.info("Auto-exported companion QC report: %s", qc_dest)
        return exported_video, qc_dest
