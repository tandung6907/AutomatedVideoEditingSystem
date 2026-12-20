"""Video Analysis Engine (Days 2-3): Visual, Editing, Audio, and Subtitle analysis."""

from __future__ import annotations

import json
import logging
import math
import os
import re
import subprocess
import tempfile
import threading
import time
import wave
from datetime import datetime, timezone
from math import gcd
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable

from config.settings import Settings, get_settings
from core.media_tools import resolve_ffmpeg_bin, resolve_ffprobe_bin
from core.performance import compute_adaptive_sample_fps

if TYPE_CHECKING:
    import numpy as np
from schemas.analysis import (
    AudioAnalysisMetrics,
    EditingMetrics,
    SceneCutInfo,
    SilenceInterval,
    SubtitleAnalysisMetrics,
    TranscriptSegment,
    VideoAnalysisResult,
    VideoTechnicalMetadata,
    VisualAnalysisMetrics,
    WordTimestamp,
)

logger = logging.getLogger(__name__)

_WHISPER_MODEL_CACHE: dict[tuple[str, str, str], Any] = {}
_WHISPER_CACHE_LOCK = threading.Lock()


def _get_whisper_model(model_name: str, device: str, compute_type: str) -> Any:
    """Return a cached faster-whisper WhisperModel instance (thread-safe)."""
    key = (model_name, device, compute_type)
    with _WHISPER_CACHE_LOCK:
        cached = _WHISPER_MODEL_CACHE.get(key)
        if cached is not None:
            return cached
        from faster_whisper import WhisperModel

        model = WhisperModel(model_name, device=device, compute_type=compute_type)
        _WHISPER_MODEL_CACHE[key] = model
        return model


def _read_wav_mono_float32(wav_path: Path, np_mod: Any) -> tuple[Any, int]:
    """Read a PCM WAV file as mono float32 numpy array using soundfile or stdlib wave fallback."""
    try:
        import soundfile as sf  # type: ignore[import-not-found]

        samples, sr = sf.read(str(wav_path), dtype="float32")
        if samples.ndim > 1:
            samples = np_mod.mean(samples, axis=1)
        return samples, int(sr)
    except ImportError:
        with wave.open(str(wav_path), "rb") as wf:
            sr = wf.getframerate()
            channels = wf.getnchannels()
            sampwidth = wf.getsampwidth()
            raw = wf.readframes(wf.getnframes())
        if sampwidth == 2:
            arr = np_mod.frombuffer(raw, dtype=np_mod.int16).astype(np_mod.float32) / 32768.0
        elif sampwidth == 4:
            arr = np_mod.frombuffer(raw, dtype=np_mod.int32).astype(np_mod.float32) / 2147483648.0
        else:
            arr = np_mod.frombuffer(raw, dtype=np_mod.uint8).astype(np_mod.float32) / 128.0 - 1.0
        if channels > 1:
            arr = arr.reshape(-1, channels).mean(axis=1)
        return arr, int(sr)

_STANDARD_RATIOS: list[tuple[str, float]] = [
    ("9:16", 9.0 / 16.0),
    ("16:9", 16.0 / 9.0),
    ("1:1", 1.0),
    ("4:5", 4.0 / 5.0),
    ("4:3", 4.0 / 3.0),
]


def _format_aspect_ratio(width: int, height: int) -> str:
    if width <= 0 or height <= 0:
        return "16:9"
    ratio = width / height
    for label, target in _STANDARD_RATIOS:
        if abs(ratio - target) / target <= 0.04:
            return label
    divisor = gcd(width, height)
    return f"{width // divisor}:{height // divisor}"


def _parse_fraction(value: str | None) -> float:
    if not value:
        return 0.0
    text = str(value).strip()
    if "/" in text:
        parts = text.split("/", 1)
        try:
            num = float(parts[0])
            den = float(parts[1])
            return num / den if den != 0 else 0.0
        except ValueError:
            return 0.0
    try:
        return float(text)
    except ValueError:
        return 0.0


def _require_dep(module_name: str, feature: str) -> Any:
    """Import a heavy media/ML dependency lazily with a friendly cloud fallback message."""
    try:
        return __import__(module_name)
    except ImportError as exc:
        raise RuntimeError(
            f"Thiếu thư viện '{module_name}' để chạy tính năng '{feature}'. "
            "Môi trường cloud nhẹ (Render Free) chỉ chạy giao diện web & quản lý dự án; "
            "hãy cài requirements.txt ở máy cục bộ để xử lý video AI."
        ) from exc


def _cuda_available_for_whisper() -> bool:
    """Detect a CUDA GPU for faster-whisper without requiring PyTorch (~2 GB).

    faster-whisper runs on CTranslate2, which can report CUDA devices itself; torch is
    only consulted if it happens to be installed.
    """
    try:
        import ctranslate2  # bundled with faster-whisper

        return int(ctranslate2.get_cuda_device_count()) > 0
    except Exception:
        pass
    try:
        import torch  # optional

        return bool(torch.cuda.is_available())
    except Exception:
        return False


def _rgb_to_hex(rgb: tuple[int, int, int] | list[int] | np.ndarray) -> str:
    r = int(max(0, min(255, round(float(rgb[0])))))
    g = int(max(0, min(255, round(float(rgb[1])))))
    b = int(max(0, min(255, round(float(rgb[2])))))
    return f"#{r:02X}{g:02X}{b:02X}"


class VideoAnalyzer:
    """Analyzes sample and input videos using FFprobe/PyAV, PySceneDetect, OpenCV, and Whisper."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    # ------------------------------------------------------------------
    # D2-T1: Technical Metadata Probe (FFprobe + PyAV Fallback)
    # ------------------------------------------------------------------
    def probe_metadata(self, video_path: Path) -> VideoTechnicalMetadata:
        """Extract technical metadata from video via FFprobe or PyAV fallback."""
        path = Path(video_path)
        if not path.exists() or not path.is_file():
            raise FileNotFoundError(f"Video file not found: {path}")

        file_size = path.stat().st_size
        ffprobe_bin = resolve_ffprobe_bin(self.settings)
        if ffprobe_bin:
            try:
                return self._probe_with_ffprobe(ffprobe_bin, path, file_size)
            except Exception as exc:
                logger.warning("FFprobe failed (%s), falling back to PyAV.", exc)

        return self._probe_with_pyav(path, file_size)

    def _probe_with_ffprobe(
        self, ffprobe_bin: str, path: Path, file_size: int
    ) -> VideoTechnicalMetadata:
        cmd = [
            ffprobe_bin,
            "-v",
            "quiet",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(path),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, check=True, timeout=30)
        payload = json.loads(proc.stdout or "{}")
        streams = payload.get("streams", [])
        fmt = payload.get("format", {})

        v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
        a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
        sub_streams = [
            {
                "index": s.get("index"),
                "codec": s.get("codec_name", "unknown"),
                "language": (s.get("tags") or {}).get("language", "unknown"),
            }
            for s in streams
            if s.get("codec_type") == "subtitle"
        ]

        width = int(v_stream.get("width", 0)) if v_stream else 0
        height = int(v_stream.get("height", 0)) if v_stream else 0
        fps = _parse_fraction(v_stream.get("avg_frame_rate") or v_stream.get("r_frame_rate")) if v_stream else 0.0
        duration = float(fmt.get("duration") or (v_stream.get("duration") if v_stream else 0.0) or 0.0)
        bitrate = int(fmt.get("bit_rate") or (v_stream.get("bit_rate") if v_stream else 0) or 0)

        return VideoTechnicalMetadata(
            width=width,
            height=height,
            fps=round(fps, 3),
            duration_sec=round(max(0.0, duration), 3),
            video_codec=str(v_stream.get("codec_name", "unknown")) if v_stream else "none",
            pixel_format=str(v_stream.get("pix_fmt", "unknown")) if v_stream else "unknown",
            bitrate_bps=max(0, bitrate),
            audio_codec=str(a_stream.get("codec_name")) if a_stream else None,
            audio_sample_rate=int(a_stream["sample_rate"]) if a_stream and a_stream.get("sample_rate") else None,
            audio_channels=int(a_stream["channels"]) if a_stream and a_stream.get("channels") else None,
            has_audio=a_stream is not None,
            has_embedded_subtitles=len(sub_streams) > 0,
            embedded_subtitle_streams=sub_streams,
            aspect_ratio=_format_aspect_ratio(width, height),
            file_size_bytes=file_size,
            probe_backend="ffprobe",
        )

    def _probe_with_pyav(self, path: Path, file_size: int) -> VideoTechnicalMetadata:
        av = _require_dep("av", "probe_metadata (PyAV)")
        with av.open(str(path)) as container:
            v_stream = next((s for s in container.streams if s.type == "video"), None)
            a_stream = next((s for s in container.streams if s.type == "audio"), None)
            sub_streams = [
                {
                    "index": s.index,
                    "codec": getattr(s.codec_context, "name", "unknown") or "unknown",
                    "language": (s.metadata or {}).get("language", "unknown"),
                }
                for s in container.streams
                if s.type == "subtitle"
            ]

            width = int(v_stream.width) if v_stream else 0
            height = int(v_stream.height) if v_stream else 0
            fps = float(v_stream.average_rate) if v_stream and v_stream.average_rate else 0.0
            if fps <= 0 and v_stream and v_stream.guessed_rate:
                fps = float(v_stream.guessed_rate)

            duration_sec = 0.0
            if container.duration:
                duration_sec = float(container.duration) / float(av.time_base)
            elif v_stream and v_stream.duration and v_stream.time_base:
                duration_sec = float(v_stream.duration * v_stream.time_base)

            bitrate = int(container.bit_rate or 0)
            if bitrate <= 0 and duration_sec > 0:
                bitrate = int((file_size * 8) / duration_sec)

            return VideoTechnicalMetadata(
                width=width,
                height=height,
                fps=round(fps, 3),
                duration_sec=round(max(0.0, duration_sec), 3),
                video_codec=str(v_stream.codec_context.name) if v_stream and v_stream.codec_context else "none",
                pixel_format=str(v_stream.format.name) if v_stream and v_stream.format else "unknown",
                bitrate_bps=max(0, bitrate),
                audio_codec=str(a_stream.codec_context.name) if a_stream and a_stream.codec_context else None,
                audio_sample_rate=int(a_stream.rate) if a_stream and a_stream.rate else None,
                audio_channels=int(a_stream.channels) if a_stream and a_stream.channels else None,
                has_audio=a_stream is not None,
                has_embedded_subtitles=len(sub_streams) > 0,
                embedded_subtitle_streams=sub_streams,
                aspect_ratio=_format_aspect_ratio(width, height),
                file_size_bytes=file_size,
                probe_backend="pyav",
            )

    # ------------------------------------------------------------------
    # D2-T2: Scene Detection (PySceneDetect)
    # ------------------------------------------------------------------
    def detect_scenes(
        self,
        video_path: Path,
        metadata: VideoTechnicalMetadata | None = None,
        *,
        threshold: float = 24.0,
        use_adaptive: bool = False,
    ) -> EditingMetrics:
        """Detect scene cuts and compute shot pacing metrics."""
        path = Path(video_path)
        meta = metadata or self.probe_metadata(path)
        duration = max(0.0, meta.duration_sec)

        scene_list: list[tuple[Any, Any]] = []
        try:
            scenedetect = _require_dep("scenedetect", "detect_scenes")
            video = scenedetect.open_video(str(path))
            scene_manager = scenedetect.SceneManager()
            if use_adaptive:
                scene_manager.add_detector(scenedetect.AdaptiveDetector())
            else:
                scene_manager.add_detector(scenedetect.ContentDetector(threshold=threshold))
            scene_manager.detect_scenes(video, show_progress=False)
            scene_list = scene_manager.get_scene_list()
        except RuntimeError:
            raise
        except Exception as exc:
            logger.warning("PySceneDetect failed on %s (%s); defaulting to single scene.", path.name, exc)

        scenes: list[SceneCutInfo] = []
        for idx, (start_tc, end_tc) in enumerate(scene_list, start=1):
            start_s = round(float(getattr(start_tc, "seconds", None) if hasattr(start_tc, "seconds") else start_tc.get_seconds()), 3)
            end_s = round(float(getattr(end_tc, "seconds", None) if hasattr(end_tc, "seconds") else end_tc.get_seconds()), 3)
            if end_s > start_s:
                scenes.append(
                    SceneCutInfo(
                        index=idx,
                        start_sec=start_s,
                        end_sec=end_s,
                        duration_sec=round(end_s - start_s, 3),
                    )
                )

        if not scenes and duration > 0:
            scenes = [
                SceneCutInfo(
                    index=1,
                    start_sec=0.0,
                    end_sec=round(duration, 3),
                    duration_sec=round(duration, 3),
                )
            ]

        durations = [s.duration_sec for s in scenes]
        total_scenes = len(scenes)
        avg_dur = round(sum(durations) / total_scenes, 3) if total_scenes else 0.0
        min_dur = round(min(durations), 3) if durations else 0.0
        max_dur = round(max(durations), 3) if durations else 0.0

        # Number of cuts is boundaries between scenes (total_scenes - 1), or at least 0
        cuts_count = max(0, total_scenes - 1)
        cuts_per_min = round((cuts_count / duration) * 60.0, 2) if duration > 0 else 0.0

        if cuts_per_min >= 20.0:
            pacing_label = "fast"
        elif cuts_per_min >= 10.0:
            pacing_label = "medium"
        else:
            pacing_label = "slow"

        return EditingMetrics(
            total_scenes=total_scenes,
            scenes=scenes,
            avg_shot_duration_sec=avg_dur,
            min_shot_duration_sec=min_dur,
            max_shot_duration_sec=max_dur,
            cuts_per_minute=cuts_per_min,
            detected_pacing_label=pacing_label,
        )

    # ------------------------------------------------------------------
    # D2-T3 & D2-T4: Visual Color, Lighting & Optical Flow Motion/Zoom
    # ------------------------------------------------------------------
    def analyze_visual_frames(
        self,
        video_path: Path,
        metadata: VideoTechnicalMetadata,
        *,
        sample_fps: float | None = None,
        max_frames: int = 120,
    ) -> tuple[VisualAnalysisMetrics, list[tuple[float, np.ndarray]]]:
        """Sample video frames efficiently in RAM to extract color, brightness, motion & zoom."""
        cv2 = _require_dep("cv2", "analyze_visual_frames")
        np = _require_dep("numpy", "analyze_visual_frames")
        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            raise RuntimeError(f"OpenCV failed to open video: {video_path}")

        src_fps = float(cap.get(cv2.CAP_PROP_FPS) or metadata.fps or 24.0)
        if src_fps <= 0:
            src_fps = 24.0
        eff_sample_fps = (
            float(sample_fps)
            if sample_fps is not None
            else compute_adaptive_sample_fps(
                metadata.duration_sec,
                metadata.width,
                metadata.height,
                base_fps=2.5,
                max_samples=max_frames,
            )
        )
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        stride = max(1, int(round(src_fps / max(0.05, eff_sample_fps))))
        if total_frames > 0 and (total_frames // stride) > max_frames:
            stride = max(stride, total_frames // max_frames)

        sampled: list[tuple[float, np.ndarray]] = []
        brightness_vals: list[float] = []
        contrast_vals: list[float] = []
        saturation_vals: list[float] = []
        color_samples: list[np.ndarray] = []

        frame_idx = 0
        try:
            while len(sampled) < max_frames:
                ret, frame = cap.read()
                if not ret:
                    break
                if frame_idx % stride == 0:
                    h, w = frame.shape[:2]
                    if w > 320:
                        scale = 320.0 / float(w)
                        frame_small = cv2.resize(
                            frame,
                            (320, max(2, int(round(h * scale)))),
                            interpolation=cv2.INTER_AREA,
                        )
                    else:
                        frame_small = frame

                    t_sec = round(frame_idx / src_fps, 3)
                    sampled.append((t_sec, frame_small))

                    hsv = cv2.cvtColor(frame_small, cv2.COLOR_BGR2HSV)
                    gray = cv2.cvtColor(frame_small, cv2.COLOR_BGR2GRAY)
                    brightness_vals.append(float(np.mean(hsv[:, :, 2])) / 255.0)
                    saturation_vals.append(float(np.mean(hsv[:, :, 1])) / 255.0)
                    contrast_vals.append(float(np.std(gray)) / 128.0)

                    # Pool compact RGB subset for K-means palette
                    rgb_tiny = cv2.resize(
                        cv2.cvtColor(frame_small, cv2.COLOR_BGR2RGB),
                        (48, 48),
                        interpolation=cv2.INTER_AREA,
                    )
                    color_samples.append(rgb_tiny.reshape(-1, 3))
                frame_idx += 1
        finally:
            cap.release()

        dominant_colors = self._extract_dominant_colors(color_samples, k=5)
        avg_b = float(np.mean(brightness_vals)) if brightness_vals else 0.0
        std_b = float(np.std(brightness_vals)) if brightness_vals else 0.0
        avg_c = float(np.mean(contrast_vals)) if contrast_vals else 0.0
        std_c = float(np.std(contrast_vals)) if contrast_vals else 0.0
        avg_s = float(np.mean(saturation_vals)) if saturation_vals else 0.0
        std_s = float(np.std(saturation_vals)) if saturation_vals else 0.0

        color_tone = self._classify_color_tone(color_samples, avg_c, avg_s)
        motion_level, mean_mag, zoom_timestamps = self._estimate_motion_and_zoom(sampled)
        duration_min = max(metadata.duration_sec, 0.1) / 60.0
        zoom_per_min = round(len(zoom_timestamps) / duration_min, 2) if metadata.duration_sec > 0 else 0.0

        metrics = VisualAnalysisMetrics(
            avg_brightness=round(avg_b, 4),
            std_brightness=round(std_b, 4),
            avg_contrast=round(avg_c, 4),
            std_contrast=round(std_c, 4),
            avg_saturation=round(avg_s, 4),
            std_saturation=round(std_s, 4),
            dominant_colors=dominant_colors,
            color_tone_label=color_tone,
            camera_motion_level=motion_level,
            mean_motion_magnitude=round(mean_mag, 4),
            zoom_events_count=len(zoom_timestamps),
            zoom_events_per_min=zoom_per_min,
            zoom_timestamps=zoom_timestamps,
            aspect_ratio=metadata.aspect_ratio,
            sampled_frames=len(sampled),
        )
        return metrics, sampled

    def _extract_dominant_colors(self, color_samples: list[np.ndarray], k: int = 5) -> list[str]:
        if not color_samples:
            return []
        cv2 = _require_dep("cv2", "_extract_dominant_colors")
        np = _require_dep("numpy", "_extract_dominant_colors")
        stacked = np.vstack(color_samples).astype(np.float32)
        if len(stacked) > 12000:
            step = max(1, len(stacked) // 12000)
            stacked = stacked[::step]
        unique_count = len(np.unique(stacked.astype(np.uint8), axis=0))
        clusters = min(k, max(1, unique_count))
        if clusters == 1:
            return [_rgb_to_hex(np.mean(stacked, axis=0))]

        criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 15, 1.0)
        _, labels, centers = cv2.kmeans(
            stacked, clusters, None, criteria, 3, cv2.KMEANS_PP_CENTERS
        )
        counts = np.bincount(labels.flatten(), minlength=clusters)
        ordered = np.argsort(-counts)
        return [_rgb_to_hex(centers[idx]) for idx in ordered]

    def _classify_color_tone(
        self, color_samples: list[np.ndarray], avg_contrast: float, avg_saturation: float
    ) -> str:
        if not color_samples:
            return "neutral"
        np = _require_dep("numpy", "_classify_color_tone")
        pixels = np.vstack(color_samples)
        mean_r, mean_g, mean_b = np.mean(pixels, axis=0)
        if avg_contrast >= 0.52:
            return "high_contrast"
        if avg_saturation >= 0.55:
            return "vibrant"
        if (mean_r - mean_b) > 18.0:
            return "warm"
        if (mean_b - mean_r) > 18.0:
            return "cool"
        return "neutral"

    def _estimate_motion_and_zoom(
        self, sampled: list[tuple[float, np.ndarray]]
    ) -> tuple[str, float, list[float]]:
        if len(sampled) < 2:
            return "static", 0.0, []
        cv2 = _require_dep("cv2", "_estimate_motion_and_zoom")
        np = _require_dep("numpy", "_estimate_motion_and_zoom")

        mags: list[float] = []
        zoom_timestamps: list[float] = []
        last_zoom_t = -999.0

        prev_gray = cv2.cvtColor(sampled[0][1], cv2.COLOR_BGR2GRAY)
        h, w = prev_gray.shape[:2]
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        cx, cy = w / 2.0, h / 2.0
        dx = xx - cx
        dy = yy - cy
        dist = np.sqrt(dx * dx + dy * dy) + 1e-5
        ux = dx / dist
        uy = dy / dist
        outer_mask = dist > (0.18 * min(h, w))

        for t_sec, frame in sampled[1:]:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            flow = cv2.calcOpticalFlowFarneback(
                prev_gray, gray, None, 0.5, 2, 13, 2, 5, 1.1, 0
            )
            fx = flow[..., 0]
            fy = flow[..., 1]
            mag = np.sqrt(fx * fx + fy * fy)
            mean_frame_mag = float(np.mean(mag))
            mags.append(mean_frame_mag)

            # Radial alignment measures inward/outward zoom flow relative to frame center
            radial = fx * ux + fy * uy
            radial_score = float(np.mean(np.abs(radial[outer_mask]))) if np.any(outer_mask) else 0.0
            net_radial = abs(float(np.mean(radial[outer_mask]))) if np.any(outer_mask) else 0.0
            if net_radial > 0.65 and radial_score > 0.7 and (t_sec - last_zoom_t) >= 0.8:
                zoom_timestamps.append(round(t_sec, 3))
                last_zoom_t = t_sec

            prev_gray = gray

        mean_mag = float(np.mean(mags)) if mags else 0.0
        if mean_mag < 0.35:
            level = "static"
        elif mean_mag < 1.6:
            level = "subtle"
        else:
            level = "dynamic"
        return level, mean_mag, zoom_timestamps

    def analyze_visual(self, video_path: Path) -> dict[str, Any]:
        """Day 2 helper: run metadata probe, scene detection, and visual/camera analysis."""
        path = Path(video_path)
        meta = self.probe_metadata(path)
        editing = self.detect_scenes(path, metadata=meta)
        visual, _ = self.analyze_visual_frames(path, meta)
        return {
            "video_path": str(path),
            "metadata": meta.model_dump(),
            "visual": visual.model_dump(),
            "editing": editing.model_dump(),
        }

    # ------------------------------------------------------------------
    # D3-T1 & D3-T2: Audio Analysis (Loudness, Beats, Ducking, Fade, ASR)
    # ------------------------------------------------------------------
    def analyze_audio(
        self,
        video_path: Path,
        metadata: VideoTechnicalMetadata,
        *,
        enable_asr: bool = True,
        silence_threshold_db: float = -38.0,
        silence_min_duration_ms: int = 300,
        asr_transcriber: Callable[[Path], dict[str, Any]] | None = None,
    ) -> AudioAnalysisMetrics:
        """Analyze audio loudness, silence intervals, beat BPM, ducking, fade, and ASR."""
        if not metadata.has_audio:
            return AudioAnalysisMetrics(has_audio=False, duration_sec=metadata.duration_sec)

        np = _require_dep("numpy", "analyze_audio")
        ffmpeg_bin = resolve_ffmpeg_bin(self.settings)
        with tempfile.TemporaryDirectory(prefix="vae_audio_") as tmp_dir:
            wav_path = Path(tmp_dir) / "audio_16k.wav"
            extract_cmd = [
                ffmpeg_bin,
                "-y",
                "-i",
                str(video_path),
                "-vn",
                "-ac",
                "1",
                "-ar",
                "16000",
                "-c:a",
                "pcm_s16le",
                str(wav_path),
            ]
            subprocess.run(extract_cmd, capture_output=True, text=True, check=True, timeout=60)

            samples, sr = _read_wav_mono_float32(wav_path, np)
            audio_dur = round(len(samples) / float(sr), 3) if sr > 0 else metadata.duration_sec

            if len(samples) == 0:
                return AudioAnalysisMetrics(has_audio=False, duration_sec=metadata.duration_sec)

            rms = float(np.sqrt(np.mean(samples * samples)))
            peak = float(np.max(np.abs(samples)))
            rms_db = round(20.0 * math.log10(max(rms, 1e-7)), 2)
            peak_db = round(20.0 * math.log10(max(peak, 1e-7)), 2)

            lufs = self._measure_lufs(ffmpeg_bin, wav_path, fallback_rms_db=rms_db)
            silences, speech_ratio, frame_times, frame_db = self._detect_silence_intervals(
                samples,
                sr,
                threshold_db=silence_threshold_db,
                min_duration_ms=silence_min_duration_ms,
            )
            bpm, beat_timestamps = self._estimate_beats(samples, sr)
            ducking_detected, ducking_strength = self._detect_audio_ducking(
                samples, sr, frame_db, threshold_db=silence_threshold_db
            )
            fade_in, fade_in_sec, fade_out, fade_out_sec = self._detect_fades(
                frame_times, frame_db
            )

            transcript_text, segments, words, asr_backend, language = self._run_asr(
                wav_path=wav_path,
                enable_asr=enable_asr,
                silences=silences,
                duration_sec=audio_dur,
                asr_transcriber=asr_transcriber,
            )

            return AudioAnalysisMetrics(
                has_audio=True,
                duration_sec=audio_dur,
                loudness_lufs=lufs,
                peak_db=peak_db,
                rms_db=rms_db,
                estimated_bpm=bpm,
                beat_timestamps=beat_timestamps,
                ducking_detected=ducking_detected,
                ducking_strength_db=ducking_strength,
                fade_in_detected=fade_in,
                fade_in_sec=fade_in_sec,
                fade_out_detected=fade_out,
                fade_out_sec=fade_out_sec,
                silence_intervals=silences,
                speech_ratio=speech_ratio,
                transcript_text=transcript_text,
                transcript_segments=segments,
                words=words,
                asr_backend=asr_backend,
                language=language,
            )

    def _measure_lufs(self, ffmpeg_bin: str, wav_path: Path, fallback_rms_db: float) -> float:
        try:
            proc = subprocess.run(
                [ffmpeg_bin, "-i", str(wav_path), "-af", "ebur128=framelog=quiet", "-f", "null", "-"],
                capture_output=True,
                text=True,
                timeout=30,
            )
            matches = re.findall(r"I:\s*(-?\d+(?:\.\d+)?)\s*LUFS", proc.stderr or "")
            if matches:
                return round(float(matches[-1]), 2)
        except Exception:
            pass
        return round(max(-70.0, fallback_rms_db - 0.7), 2)

    def _detect_silence_intervals(
        self,
        samples: np.ndarray,
        sr: int,
        *,
        threshold_db: float = -38.0,
        min_duration_ms: int = 300,
    ) -> tuple[list[SilenceInterval], float, np.ndarray, np.ndarray]:
        np = _require_dep("numpy", "_detect_silence_intervals")
        librosa = _require_dep("librosa", "_detect_silence_intervals")
        win = max(1, int(0.05 * sr))
        hop = max(1, int(0.02 * sr))
        if len(samples) < win:
            rms = float(np.sqrt(np.mean(samples * samples)))
            db_val = 20.0 * math.log10(max(rms, 1e-7))
            return [], 1.0 if db_val >= threshold_db else 0.0, np.array([0.0]), np.array([db_val])

        frames = librosa.util.frame(samples, frame_length=win, hop_length=hop)
        frame_rms = np.sqrt(np.mean(frames * frames, axis=0))
        frame_db = 20.0 * np.log10(np.maximum(frame_rms, 1e-7))
        frame_times = np.arange(len(frame_db)) * (hop / float(sr))

        is_silent = frame_db < threshold_db
        silences: list[SilenceInterval] = []
        min_sec = min_duration_ms / 1000.0
        total_dur = len(samples) / float(sr)

        in_silence = False
        start_idx = 0
        for idx, silent in enumerate(is_silent):
            if silent and not in_silence:
                in_silence = True
                start_idx = idx
            elif not silent and in_silence:
                in_silence = False
                s_t = round(float(frame_times[start_idx]), 3)
                e_t = round(float(frame_times[idx]), 3)
                if (e_t - s_t) >= min_sec:
                    silences.append(
                        SilenceInterval(start_sec=s_t, end_sec=e_t, duration_sec=round(e_t - s_t, 3))
                    )
        if in_silence:
            s_t = round(float(frame_times[start_idx]), 3)
            e_t = round(total_dur, 3)
            if (e_t - s_t) >= min_sec:
                silences.append(
                    SilenceInterval(start_sec=s_t, end_sec=e_t, duration_sec=round(e_t - s_t, 3))
                )

        silent_dur = sum(s.duration_sec for s in silences)
        speech_ratio = round(max(0.0, min(1.0, (total_dur - silent_dur) / total_dur)), 3) if total_dur > 0 else 0.0
        return silences, speech_ratio, frame_times, frame_db

    def _estimate_beats(self, samples: np.ndarray, sr: int) -> tuple[float, list[float]]:
        np = _require_dep("numpy", "_estimate_beats")
        if len(samples) < sr * 0.5 or float(np.max(np.abs(samples))) < 1e-4:
            return 0.0, []
        try:
            librosa = _require_dep("librosa", "_estimate_beats")
            tempo, beat_frames = librosa.beat.beat_track(y=samples, sr=sr)
            bpm_val = float(np.atleast_1d(tempo)[0])
            beat_times = librosa.frames_to_time(beat_frames, sr=sr)
            return round(bpm_val, 1), [round(float(t), 3) for t in beat_times[:120]]
        except Exception as exc:
            logger.debug("Beat tracking skipped: %s", exc)
            return 0.0, []

    def _detect_audio_ducking(
        self,
        samples: np.ndarray,
        sr: int,
        frame_db: np.ndarray,
        *,
        threshold_db: float = -38.0,
    ) -> tuple[bool, float]:
        if len(samples) < sr or len(frame_db) < 10:
            return False, 0.0
        try:
            np = _require_dep("numpy", "_detect_audio_ducking")
            librosa = _require_dep("librosa", "_detect_audio_ducking")
            hop = max(1, int(0.02 * sr))
            stft = np.abs(librosa.stft(samples, n_fft=512, hop_length=hop))
            freqs = librosa.fft_frequencies(sr=sr, n_fft=512)
            bg_mask = (freqs < 250.0) | (freqs > 3800.0)
            voice_mask = (freqs >= 300.0) & (freqs <= 3200.0)
            n_frames = min(stft.shape[1], len(frame_db))
            if n_frames < 10:
                return False, 0.0

            bg_energy = np.mean(stft[bg_mask, :n_frames], axis=0)
            voice_energy = np.mean(stft[voice_mask, :n_frames], axis=0)

            voice_db = 20.0 * np.log10(np.maximum(voice_energy, 1e-7))
            bg_db = 20.0 * np.log10(np.maximum(bg_energy, 1e-7))
            active = voice_db > (threshold_db + 6.0)
            quiet_voice = (frame_db[:n_frames] > -58.0) & (~active)

            if np.sum(active) >= 5 and np.sum(quiet_voice) >= 5:
                diff = float(np.mean(bg_db[quiet_voice]) - np.mean(bg_db[active]))
                if diff >= 3.0:
                    return True, round(diff, 2)
        except Exception:
            pass
        return False, 0.0

    def _detect_fades(
        self, frame_times: np.ndarray, frame_db: np.ndarray
    ) -> tuple[bool, float, bool, float]:
        if len(frame_times) < 12:
            return False, 0.0, False, 0.0
        np = _require_dep("numpy", "_detect_fades")

        fade_in = False
        fade_in_sec = 0.0
        head_mask = frame_times <= 1.5
        if np.sum(head_mask) >= 5:
            head_db = frame_db[head_mask]
            if (head_db[-1] - head_db[0]) >= 8.0 and np.mean(np.diff(head_db)) > 0.05:
                fade_in = True
                fade_in_sec = round(float(frame_times[head_mask][-1]), 2)

        fade_out = False
        fade_out_sec = 0.0
        end_t = float(frame_times[-1])
        tail_mask = frame_times >= max(0.0, end_t - 1.5)
        if np.sum(tail_mask) >= 5:
            tail_db = frame_db[tail_mask]
            if (tail_db[0] - tail_db[-1]) >= 8.0 and np.mean(np.diff(tail_db)) < -0.05:
                fade_out = True
                fade_out_sec = round(float(end_t - frame_times[tail_mask][0]), 2)

        return fade_in, fade_in_sec, fade_out, fade_out_sec

    def _run_asr(
        self,
        *,
        wav_path: Path,
        enable_asr: bool,
        silences: list[SilenceInterval],
        duration_sec: float,
        asr_transcriber: Callable[[Path], dict[str, Any]] | None,
    ) -> tuple[str, list[TranscriptSegment], list[WordTimestamp], str, str]:
        if asr_transcriber is not None:
            raw = asr_transcriber(wav_path)
            words = [WordTimestamp.model_validate(w) for w in raw.get("words", [])]
            segments = [TranscriptSegment.model_validate(s) for s in raw.get("segments", [])]
            text = str(raw.get("text") or " ".join(s.text for s in segments)).strip()
            return (
                text,
                segments,
                words,
                str(raw.get("backend", "custom_transcriber")),
                str(raw.get("language", "vi")),
            )

        if enable_asr:
            try:
                device = self.settings.whisper_device.strip().lower()
                if device == "auto":
                    device = "cuda" if _cuda_available_for_whisper() else "cpu"
                compute_type = "float16" if device == "cuda" else "int8"

                model = _get_whisper_model(
                    self.settings.whisper_model,
                    device=device,
                    compute_type=compute_type,
                )
                seg_iter, info = model.transcribe(
                    str(wav_path),
                    word_timestamps=True,
                    vad_filter=True,
                )
                segments: list[TranscriptSegment] = []
                all_words: list[WordTimestamp] = []
                texts: list[str] = []
                for seg in seg_iter:
                    seg_words: list[WordTimestamp] = []
                    for w in seg.words or []:
                        wt = WordTimestamp(
                            word=w.word.strip(),
                            start_sec=round(float(w.start), 3),
                            end_sec=round(float(w.end), 3),
                            confidence=round(float(getattr(w, "probability", 1.0)), 3),
                        )
                        if wt.word:
                            seg_words.append(wt)
                            all_words.append(wt)
                    seg_text = (seg.text or "").strip()
                    if seg_text:
                        texts.append(seg_text)
                        segments.append(
                            TranscriptSegment(
                                start_sec=round(float(seg.start), 3),
                                end_sec=round(float(seg.end), 3),
                                text=seg_text,
                                words=seg_words,
                            )
                        )
                lang = str(getattr(info, "language", "unknown") or "unknown")
                return " ".join(texts), segments, all_words, f"faster-whisper-{device}", lang
            except Exception as exc:
                logger.warning("Faster-Whisper ASR unavailable (%s); using energy VAD fallback.", exc)

        # Energy-based speech interval fallback when ASR is disabled or offline
        speech_segs: list[TranscriptSegment] = []
        cursor = 0.0
        for idx, sil in enumerate(silences, start=1):
            if sil.start_sec - cursor >= 0.25:
                speech_segs.append(
                    TranscriptSegment(
                        start_sec=round(cursor, 3),
                        end_sec=round(sil.start_sec, 3),
                        text=f"[speech_segment_{idx}]",
                        words=[],
                    )
                )
            cursor = max(cursor, sil.end_sec)
        if duration_sec - cursor >= 0.25:
            speech_segs.append(
                TranscriptSegment(
                    start_sec=round(cursor, 3),
                    end_sec=round(duration_sec, 3),
                    text=f"[speech_segment_{len(speech_segs) + 1}]",
                    words=[],
                )
            )
        return "", speech_segs, [], "energy_vad_fallback", "unknown"

    # ------------------------------------------------------------------
    # D3-T3: Subtitle Region & Style Analysis
    # ------------------------------------------------------------------
    def analyze_subtitles(
        self,
        metadata: VideoTechnicalMetadata,
        sampled_frames: list[tuple[float, np.ndarray]],
        audio: AudioAnalysisMetrics,
    ) -> SubtitleAnalysisMetrics:
        """Analyze embedded subtitle streams and visual burned-in caption bands."""
        if not sampled_frames:
            return SubtitleAnalysisMetrics(
                has_embedded_subtitles=metadata.has_embedded_subtitles,
                embedded_tracks=metadata.embedded_subtitle_streams,
            )

        cv2 = _require_dep("cv2", "analyze_subtitles")
        np = _require_dep("numpy", "analyze_subtitles")
        band_scores: dict[str, list[float]] = {
            "top": [],
            "middle": [],
            "lower_center_safe": [],
        }
        highlight_candidates: list[str] = []

        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (9, 2))
        for _, frame in sampled_frames:
            h, w = frame.shape[:2]
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            edges = cv2.Canny(gray, 110, 220)
            closed = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, kernel)

            bands = {
                "top": (0, int(0.26 * h)),
                "middle": (int(0.36 * h), int(0.64 * h)),
                "lower_center_safe": (int(0.65 * h), int(0.95 * h)),
            }
            for band_name, (y0, y1) in bands.items():
                if y1 <= y0 + 4:
                    band_scores[band_name].append(0.0)
                    continue
                roi = closed[y0:y1, int(0.1 * w) : int(0.9 * w)]
                contours, _ = cv2.findContours(roi, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                text_area = 0.0
                for cnt in contours:
                    bx, by, bw, bh = cv2.boundingRect(cnt)
                    if bw >= 8 and 4 <= bh <= max(18, int(0.35 * (y1 - y0))) and (bw / max(1, bh)) >= 1.2:
                        text_area += float(bw * bh)
                        if band_name == "lower_center_safe" and len(highlight_candidates) < 8:
                            patch = frame[y0 + by : y0 + by + bh, int(0.1 * w) + bx : int(0.1 * w) + bx + bw]
                            if patch.size > 0:
                                bright_mask = cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY) > 190
                                if np.any(bright_mask):
                                    rgb_patch = cv2.cvtColor(patch, cv2.COLOR_BGR2RGB)[bright_mask]
                                    highlight_candidates.append(_rgb_to_hex(np.mean(rgb_patch, axis=0)))
                density = min(1.0, text_area / max(1.0, float(roi.shape[0] * roi.shape[1])))
                band_scores[band_name].append(density)

        band_means = {k: float(np.mean(v)) if v else 0.0 for k, v in band_scores.items()}
        best_band = max(band_means, key=band_means.get)
        best_score = band_means[best_band]

        # Count frames with noticeable text density in the dominant band
        active_frames = sum(1 for val in band_scores[best_band] if val >= 0.018)
        presence_ratio = round(active_frames / len(sampled_frames), 3)
        visual_detected = best_score >= 0.015 and presence_ratio >= 0.15

        estimated_pos = best_band if visual_detected else ("lower_center_safe" if metadata.has_embedded_subtitles else "none")
        margin_ratio = 0.18 if estimated_pos == "lower_center_safe" else (0.45 if estimated_pos == "middle" else 0.78)

        speech_sec = max(0.5, audio.duration_sec * max(0.2, audio.speech_ratio)) if audio.duration_sec > 0 else 1.0
        estimated_wps = round(len(audio.words) / speech_sec, 2) if audio.words else 0.0
        max_words = 4 if estimated_wps <= 3.8 else 3

        dedup_colors = list(dict.fromkeys(highlight_candidates))[:3]
        return SubtitleAnalysisMetrics(
            has_embedded_subtitles=metadata.has_embedded_subtitles,
            embedded_tracks=metadata.embedded_subtitle_streams,
            visual_text_detected=visual_detected,
            estimated_position=estimated_pos,  # type: ignore[arg-type]
            margin_bottom_ratio=margin_ratio,
            highlight_colors=dedup_colors or (["#FFFFFF"] if visual_detected else []),
            text_presence_ratio=presence_ratio,
            estimated_wps=estimated_wps,
            max_words_per_line_est=max_words,
        )

    # ------------------------------------------------------------------
    # D3-T4: Unified 4-Part Analysis Entry Point
    # ------------------------------------------------------------------
    def analyze(
        self,
        video_path: Path,
        *,
        enable_asr: bool = True,
        save_report_dir: Path | None = None,
        asr_transcriber: Callable[[Path], dict[str, Any]] | None = None,
    ) -> VideoAnalysisResult:
        """Run full 4-part analysis (Visual, Editing, Audio, Subtitle) on a video file."""
        started = time.perf_counter()
        path = Path(video_path)
        if not path.exists() or not path.is_file():
            raise FileNotFoundError(f"Video file not found: {path}")

        metadata = self.probe_metadata(path)
        editing = self.detect_scenes(path, metadata=metadata)
        visual, sampled_frames = self.analyze_visual_frames(path, metadata=metadata)
        audio = self.analyze_audio(
            path,
            metadata=metadata,
            enable_asr=enable_asr,
            asr_transcriber=asr_transcriber,
        )
        subtitle = self.analyze_subtitles(metadata, sampled_frames, audio)

        result = VideoAnalysisResult(
            video_path=str(path),
            analyzed_at=datetime.now(timezone.utc),
            metadata=metadata,
            visual=visual,
            editing=editing,
            audio=audio,
            subtitle=subtitle,
            analysis_duration_sec=round(time.perf_counter() - started, 3),
        )

        if save_report_dir is not None:
            out_dir = Path(save_report_dir)
            out_dir.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
            target = out_dir / f"{path.stem}__analysis_{stamp}.json"
            tmp = target.with_name(f".{target.name}.tmp")
            tmp.write_text(result.model_dump_json(indent=2), encoding="utf-8")
            os.replace(tmp, target)
            logger.info("Saved VideoAnalysisResult to %s", target)

        logger.info(
            "VideoAnalyzer completed %s in %.2fs (scenes=%d, cpm=%.1f, lufs=%.1f, asr=%s)",
            path.name,
            result.analysis_duration_sec,
            editing.total_scenes,
            editing.cuts_per_minute,
            audio.loudness_lufs,
            audio.asr_backend,
        )
        return result
