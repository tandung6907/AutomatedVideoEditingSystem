"""Tests for Hardware Acceleration detection and GPU -> CPU libx264 fallback."""

from __future__ import annotations

from core import hardware_accel
from core.hardware_accel import clear_encoder_cache, detect_video_encoder


def test_cpu_mode_skips_gpu_probe(monkeypatch) -> None:
    clear_encoder_cache()
    sel = detect_video_encoder("ffmpeg", use_gpu="false", preview=True)
    assert sel.codec == "libx264"
    assert sel.is_gpu is False
    assert "ultrafast" in sel.extra_args


def test_gpu_auto_falls_back_to_cpu_when_probe_fails(monkeypatch) -> None:
    clear_encoder_cache()
    monkeypatch.setattr(hardware_accel, "_list_available_encoders", lambda _bin: " V..... h264_nvenc")
    monkeypatch.setattr(hardware_accel, "_probe_encoder_runtime", lambda _bin, _c: False)

    sel = detect_video_encoder("ffmpeg", use_gpu="true", preview=False)
    assert sel.codec == "libx264"
    assert sel.is_gpu is False
    assert sel.warning is not None


def test_gpu_selected_when_available_and_probe_succeeds(monkeypatch) -> None:
    clear_encoder_cache()
    monkeypatch.setattr(hardware_accel, "_list_available_encoders", lambda _bin: " V..... h264_nvenc")
    monkeypatch.setattr(hardware_accel, "_probe_encoder_runtime", lambda _bin, _c: True)

    sel = detect_video_encoder("ffmpeg", use_gpu="auto", preview=False)
    assert sel.codec == "h264_nvenc"
    assert sel.is_gpu is True
    assert sel.backend == "nvidia_nvenc"
