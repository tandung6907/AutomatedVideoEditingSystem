"""Unit tests for Day 3 VideoAnalyzer Audio, Silence, Beats, Subtitles & 4-Part Output."""

from __future__ import annotations

import math
import subprocess
import sys
import wave
from pathlib import Path

import cv2
import numpy as np

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from core.media_tools import resolve_ffmpeg_bin
from core.schemas import VideoAnalysisResult
from core.video_analyzer import VideoAnalyzer


def _run_ffmpeg(args: list[str]) -> None:
    ffmpeg = resolve_ffmpeg_bin()
    proc = subprocess.run([ffmpeg, "-y", *args], capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, f"FFmpeg failed: {proc.stderr}"


def _write_wav_with_silences_and_beats(wav_path: Path, duration_sec: float = 5.0, sr: int = 16000) -> None:
    t = np.linspace(0, duration_sec, int(sr * duration_sec), endpoint=False)
    signal = np.zeros_like(t, dtype=np.float32)

    # Active speech-like bursts at [0.2, 1.5], [2.4, 3.6], [4.2, 4.9] -> clear silence [1.5, 2.4] & [3.6, 4.2]
    for s_t, e_t in [(0.2, 1.5), (2.4, 3.6), (4.2, 4.9)]:
        mask = (t >= s_t) & (t <= e_t)
        signal[mask] = 0.35 * np.sin(2 * math.pi * 280.0 * t[mask]) + 0.15 * np.sin(2 * math.pi * 620.0 * t[mask])

    # Add rhythmic 120 BPM drum impulses every 0.5s inside active segments
    for beat_t in np.arange(0.25, duration_sec - 0.1, 0.5):
        if 1.55 < beat_t < 2.35 or 3.65 < beat_t < 4.15:
            continue
        idx = int(beat_t * sr)
        span = min(len(signal) - idx, int(0.05 * sr))
        if span > 0:
            env = np.exp(-np.linspace(0, 6, span))
            signal[idx : idx + span] += (0.55 * env).astype(np.float32)

    # Apply gentle fade-in (0-0.4s) and fade-out (4.5-5.0s)
    fade_in_n = int(0.4 * sr)
    signal[:fade_in_n] *= np.linspace(0.1, 1.0, fade_in_n, dtype=np.float32)
    fade_out_n = int(0.5 * sr)
    signal[-fade_out_n:] *= np.linspace(1.0, 0.02, fade_out_n, dtype=np.float32)

    pcm = np.clip(signal * 32767.0, -32768, 32767).astype(np.int16)
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def _create_video_with_burned_lower_subtitles(video_path: Path, wav_path: Path, duration_sec: float = 5.0) -> None:
    # Build silent/blank dark video with bright lower-center-safe text frames using OpenCV, then mux WAV via FFmpeg
    raw_avi = video_path.with_name(f"{video_path.stem}_raw.avi")
    w, h, fps = 480, 640, 12
    writer = cv2.VideoWriter(str(raw_avi), cv2.VideoWriter_fourcc(*"MJPG"), fps, (w, h))
    total_frames = int(duration_sec * fps)
    for i in range(total_frames):
        frame = np.full((h, w, 3), (28, 32, 42), dtype=np.uint8)
        # Draw simulated subject box in middle
        cv2.rectangle(frame, (180, 150), (300, 340), (90, 140, 190), -1)
        # Draw crisp high-contrast subtitle text in lower_center_safe band (y ~ 510..560)
        cv2.putText(
            frame,
            "BI QUYET DUNG VIDEO",
            (55, 530),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.95,
            (0, 225, 255),
            3,
            cv2.LINE_AA,
        )
        writer.write(frame)
    writer.release()

    _run_ffmpeg(
        [
            "-i", str(raw_avi),
            "-i", str(wav_path),
            "-c:v", "libx264", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-shortest",
            str(video_path),
        ]
    )
    raw_avi.unlink(missing_ok=True)


def test_audio_silence_beats_and_full_4_part_analysis(tmp_path: Path) -> None:
    wav_path = tmp_path / "audio_test.wav"
    video_path = tmp_path / "full_sample.mp4"
    _write_wav_with_silences_and_beats(wav_path, duration_sec=5.0)
    _create_video_with_burned_lower_subtitles(video_path, wav_path, duration_sec=5.0)

    def fake_asr(_wav: Path) -> dict:
        return {
            "backend": "mock_whisper",
            "language": "vi",
            "text": "Bí quyết dựng video nhanh chuẩn viral",
            "segments": [
                {
                    "start_sec": 0.2,
                    "end_sec": 1.5,
                    "text": "Bí quyết dựng video",
                    "words": [
                        {"word": "Bí", "start_sec": 0.22, "end_sec": 0.45, "confidence": 0.99},
                        {"word": "quyết", "start_sec": 0.46, "end_sec": 0.78, "confidence": 0.99},
                        {"word": "dựng", "start_sec": 0.80, "end_sec": 1.10, "confidence": 0.98},
                        {"word": "video", "start_sec": 1.12, "end_sec": 1.48, "confidence": 0.98},
                    ],
                },
                {
                    "start_sec": 2.4,
                    "end_sec": 3.6,
                    "text": "nhanh chuẩn viral",
                    "words": [
                        {"word": "nhanh", "start_sec": 2.45, "end_sec": 2.75, "confidence": 0.97},
                        {"word": "chuẩn", "start_sec": 2.78, "end_sec": 3.12, "confidence": 0.97},
                        {"word": "viral", "start_sec": 3.15, "end_sec": 3.55, "confidence": 0.99},
                    ],
                },
            ],
            "words": [
                {"word": "Bí", "start_sec": 0.22, "end_sec": 0.45, "confidence": 0.99},
                {"word": "quyết", "start_sec": 0.46, "end_sec": 0.78, "confidence": 0.99},
                {"word": "dựng", "start_sec": 0.80, "end_sec": 1.10, "confidence": 0.98},
                {"word": "video", "start_sec": 1.12, "end_sec": 1.48, "confidence": 0.98},
                {"word": "nhanh", "start_sec": 2.45, "end_sec": 2.75, "confidence": 0.97},
                {"word": "chuẩn", "start_sec": 2.78, "end_sec": 3.12, "confidence": 0.97},
                {"word": "viral", "start_sec": 3.15, "end_sec": 3.55, "confidence": 0.99},
            ],
        }

    report_dir = tmp_path / "reports"
    analyzer = VideoAnalyzer()
    result = analyzer.analyze(
        video_path,
        enable_asr=True,
        save_report_dir=report_dir,
        asr_transcriber=fake_asr,
    )

    assert isinstance(result, VideoAnalysisResult)
    # Part A: Visual
    assert result.visual.sampled_frames >= 5
    assert len(result.visual.dominant_colors) >= 1
    # Part B: Editing
    assert result.editing.total_scenes >= 1
    # Part C: Audio (silences, loudness, ASR)
    assert result.audio.has_audio is True
    assert result.audio.loudness_lufs > -60.0
    assert len(result.audio.silence_intervals) >= 2
    assert 0.2 <= result.audio.speech_ratio <= 0.9
    assert result.audio.asr_backend == "mock_whisper"
    assert len(result.audio.words) == 7
    # Part D: Subtitle region detected in lower_center_safe
    assert result.subtitle.visual_text_detected is True
    assert result.subtitle.estimated_position == "lower_center_safe"
    assert result.subtitle.estimated_wps > 0.0

    # Verify JSON report saved atomically
    saved_files = list(report_dir.glob("*.json"))
    assert len(saved_files) == 1
    reloaded = VideoAnalysisResult.model_validate_json(saved_files[0].read_text(encoding="utf-8"))
    assert reloaded.metadata.width == 480


def test_audio_energy_vad_fallback_when_asr_disabled(tmp_path: Path) -> None:
    wav_path = tmp_path / "vad.wav"
    video_path = tmp_path / "vad.mp4"
    _write_wav_with_silences_and_beats(wav_path, duration_sec=4.0)
    _run_ffmpeg(
        [
            "-f", "lavfi", "-i", "color=c=black:size=320x240:rate=12:duration=4.0",
            "-i", str(wav_path),
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
            str(video_path),
        ]
    )

    analyzer = VideoAnalyzer()
    result = analyzer.analyze(video_path, enable_asr=False)
    assert result.audio.asr_backend == "energy_vad_fallback"
    assert len(result.audio.silence_intervals) >= 1
    assert len(result.audio.transcript_segments) >= 1
