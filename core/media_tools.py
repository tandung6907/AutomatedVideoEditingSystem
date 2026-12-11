"""Centralized FFmpeg / FFprobe binary resolution with imageio-ffmpeg & PyAV fallbacks."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from config.settings import Settings, get_settings


def resolve_ffmpeg_bin(settings: Settings | None = None) -> str:
    """Resolve a working ffmpeg executable path from config, PATH, or imageio-ffmpeg."""
    cfg = settings or get_settings()
    configured = cfg.ffmpeg_bin.strip()
    if configured:
        candidate = Path(configured).expanduser()
        if candidate.is_file():
            return str(candidate.resolve())
        found = shutil.which(configured)
        if found:
            return found

    try:
        import imageio_ffmpeg

        bundled = imageio_ffmpeg.get_ffmpeg_exe()
        if bundled and Path(bundled).is_file():
            return str(Path(bundled).resolve())
    except Exception:
        pass

    raise RuntimeError(
        "FFmpeg binary not found. Install ffmpeg into PATH, set FFMPEG_BIN in .env, "
        "or install imageio-ffmpeg."
    )


def resolve_ffprobe_bin(settings: Settings | None = None) -> str | None:
    """Resolve ffprobe executable path if available; returns None when PyAV fallback is needed."""
    cfg = settings or get_settings()
    configured = cfg.ffprobe_bin.strip()
    if configured:
        candidate = Path(configured).expanduser()
        if candidate.is_file():
            return str(candidate.resolve())
        found = shutil.which(configured)
        if found:
            return found

    # Check sibling ffprobe next to resolved ffmpeg
    try:
        ffmpeg_path = Path(resolve_ffmpeg_bin(cfg))
        for probe_name in ("ffprobe.exe", "ffprobe"):
            sibling = ffmpeg_path.with_name(probe_name)
            if sibling.is_file():
                return str(sibling.resolve())
    except RuntimeError:
        pass

    return None


def get_media_tools_status(settings: Settings | None = None) -> dict[str, Any]:
    """Return availability status of FFmpeg, FFprobe, and active probing backend."""
    cfg = settings or get_settings()
    ffmpeg_path: str | None = None
    try:
        ffmpeg_path = resolve_ffmpeg_bin(cfg)
    except RuntimeError:
        ffmpeg_path = None

    ffprobe_path = resolve_ffprobe_bin(cfg)
    return {
        "ffmpeg_available": ffmpeg_path is not None,
        "ffmpeg_path": ffmpeg_path,
        "ffprobe_available": ffprobe_path is not None,
        "ffprobe_path": ffprobe_path,
        "probe_backend": "ffprobe" if ffprobe_path else "pyav",
    }
