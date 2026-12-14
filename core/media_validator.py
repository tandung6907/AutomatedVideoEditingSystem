"""Media content validation (container magic bytes & max duration enforcement)."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def validate_video_magic_bytes(header: bytes, suffix: str) -> tuple[bool, str]:
    """Verify file magic bytes match the claimed video container extension."""
    ext = suffix.lower()
    if len(header) < 12:
        return False, "File quá nhỏ hoặc không phải dữ liệu video hợp lệ."

    if ext in {".mp4", ".mov"}:
        # ISO Base Media / QuickTime boxes: ftyp, moov, mdat, wide, free, skip
        if b"ftyp" in header[4:12]:
            return True, "ok"
        if ext == ".mov" and header[4:8] in {b"moov", b"mdat", b"wide", b"free", b"skip"}:
            return True, "ok"
        return False, "Nội dung file không khớp định dạng MP4/MOV (thiếu ISO BMFF header)."

    if ext in {".mkv", ".webm"}:
        if header.startswith(b"\x1a\x45\xdf\xa3"):
            return True, "ok"
        return False, "Nội dung file không khớp định dạng MKV/WEBM (thiếu EBML header)."

    if ext == ".avi":
        if header[:4] == b"RIFF" and header[8:12] == b"AVI ":
            return True, "ok"
        return False, "Nội dung file không khớp định dạng AVI (thiếu RIFF/AVI header)."

    return False, f"Định dạng video không được hỗ trợ: {ext}"


def probe_duration_safe(video_path: Path, analyzer: Any | None = None) -> float | None:
    """Try probing video duration without failing on lightweight cloud deployments lacking PyAV/FFprobe."""
    if analyzer is not None:
        try:
            meta = analyzer.probe_metadata(video_path)
            return float(meta.duration_sec)
        except RuntimeError:
            # Missing PyAV/FFmpeg on lightweight web tier -> skip duration probe
            return None
        except Exception as exc:
            raise ValueError(f"File video bị hỏng hoặc không đọc được stream: {exc}") from exc
    return None


def validate_video_duration_limit(
    video_path: Path,
    max_duration_sec: int,
    *,
    analyzer: Any | None = None,
) -> float | None:
    """Enforce maximum allowed video duration in seconds."""
    if max_duration_sec <= 0:
        return None
    duration = probe_duration_safe(video_path, analyzer=analyzer)
    if duration is not None and duration > float(max_duration_sec):
        mins = round(max_duration_sec / 60.0, 1)
        raise ValueError(
            f"Thời lượng video ({duration:.1f}s) vượt quá giới hạn tối đa cho phép ({max_duration_sec}s ~ {mins} phút)."
        )
    return duration
