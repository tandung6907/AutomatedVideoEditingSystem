"""Hardware Acceleration Detector (Day 7): Auto-detect NVENC, VideoToolbox, QSV, AMF with CPU libx264 fallback."""

from __future__ import annotations

import logging
import subprocess
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

_PROBE_CACHE: dict[tuple[str, str], bool] = {}

_GPU_CANDIDATES: list[tuple[str, str]] = [
    ("h264_nvenc", "nvidia_nvenc"),
    ("h264_videotoolbox", "apple_videotoolbox"),
    ("h264_qsv", "intel_qsv"),
    ("h264_amf", "amd_amf"),
]


@dataclass
class EncoderSelection:
    """Selected FFmpeg H.264 video encoder and quality flags."""

    codec: str = "libx264"
    is_gpu: bool = False
    backend: str = "cpu_libx264"
    extra_args: list[str] = field(default_factory=list)
    warning: str | None = None


def clear_encoder_cache() -> None:
    """Clear cached FFmpeg hardware probe results (useful for testing)."""
    _PROBE_CACHE.clear()


def _cpu_selection(*, preview: bool, warning: str | None = None) -> EncoderSelection:
    return EncoderSelection(
        codec="libx264",
        is_gpu=False,
        backend="cpu_libx264",
        extra_args=[
            "-preset",
            "ultrafast" if preview else "veryfast",
            "-crf",
            "26" if preview else "22",
        ],
        warning=warning,
    )


def _gpu_extra_args(codec: str, *, preview: bool) -> list[str]:
    if codec == "h264_nvenc":
        return ["-preset", "p1" if preview else "p4", "-cq", "26" if preview else "22"]
    if codec == "h264_videotoolbox":
        return ["-b:v", "2500k" if preview else "6000k"]
    if codec == "h264_qsv":
        return ["-preset", "veryfast" if preview else "medium", "-global_quality", "26" if preview else "22"]
    if codec == "h264_amf":
        return ["-quality", "speed" if preview else "balanced"]
    return []


def _list_available_encoders(ffmpeg_bin: str) -> str:
    try:
        proc = subprocess.run(
            [ffmpeg_bin, "-hide_banner", "-encoders"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        return (proc.stdout or "") + "\n" + (proc.stderr or "")
    except Exception as exc:
        logger.debug("Failed to query ffmpeg encoders: %s", exc)
        return ""


def _probe_encoder_runtime(ffmpeg_bin: str, codec: str) -> bool:
    key = (ffmpeg_bin, codec)
    if key in _PROBE_CACHE:
        return _PROBE_CACHE[key]

    try:
        proc = subprocess.run(
            [
                ffmpeg_bin,
                "-y",
                "-f",
                "lavfi",
                "-i",
                "color=c=black:s=64x64:d=0.1",
                "-vframes",
                "1",
                "-c:v",
                codec,
                "-f",
                "null",
                "-",
            ],
            capture_output=True,
            text=True,
            timeout=8,
        )
        ok = proc.returncode == 0
    except Exception:
        ok = False

    _PROBE_CACHE[key] = ok
    return ok


def detect_video_encoder(
    ffmpeg_bin: str,
    use_gpu: str = "auto",
    *,
    preview: bool = False,
    probe_hardware: bool = True,
) -> EncoderSelection:
    """Select GPU hardware encoder if available & usable, else safely fall back to CPU libx264."""
    mode = str(use_gpu or "auto").strip().lower()
    if mode in {"false", "0", "no", "off", "cpu"}:
        return _cpu_selection(preview=preview)

    encoders_text = _list_available_encoders(ffmpeg_bin)
    for codec, backend in _GPU_CANDIDATES:
        if codec not in encoders_text:
            continue
        if probe_hardware and not _probe_encoder_runtime(ffmpeg_bin, codec):
            continue
        return EncoderSelection(
            codec=codec,
            is_gpu=True,
            backend=backend,
            extra_args=_gpu_extra_args(codec, preview=preview),
            warning=None,
        )

    warning = (
        "USE_GPU được bật nhưng không tìm thấy GPU encoder khả dụng; hệ thống tự động fallback sang CPU libx264."
        if mode in {"true", "1", "yes", "on", "gpu"}
        else None
    )
    if warning:
        logger.warning(warning)
    return _cpu_selection(preview=preview, warning=warning)
