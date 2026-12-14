"""Tests for QualityControlEngine (8-point pass + intentional fault injection failures)."""

from __future__ import annotations

import subprocess
from pathlib import Path

from core.media_tools import resolve_ffmpeg_bin
from core.quality_control import QualityControlEngine
from core.subtitle_engine import SubtitleEngine
from schemas.editing import EditingPlan, TimelineSegment
from schemas.profile import SubtitleRules


def _gen_test_video(
    out_path: Path,
    *,
    width: int = 540,
    height: int = 960,
    fps: int = 24,
    duration: float = 2.0,
    color: str = "blue",
    audio_volume: float = 0.25,
    with_audio: bool = True,
) -> None:
    ffmpeg = resolve_ffmpeg_bin()
    cmd = [
        ffmpeg,
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"color=c={color}:s={width}x{height}:r={fps}:d={duration}",
    ]
    if with_audio:
        cmd.extend(
            [
                "-f",
                "lavfi",
                "-i",
                f"sine=frequency=440:sample_rate=44100:duration={duration}",
                "-af",
                f"volume={audio_volume}",
                "-c:a",
                "aac",
            ]
        )
    else:
        cmd.append("-an")
    cmd.extend(["-c:v", "libx264", "-pix_fmt", "yuv420p", str(out_path)])
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    assert proc.returncode == 0, f"FFmpeg fixture failed: {proc.stderr}"


def test_qc_passes_all_8_checks_on_valid_video(tmp_path: Path) -> None:
    vid = tmp_path / "valid_preview.mp4"
    _gen_test_video(vid, width=540, height=960, fps=24, duration=2.0, color="teal", audio_volume=0.25)

    words = [
        {"word": "Chào", "start_sec": 0.2, "end_sec": 0.6},
        {"word": "bạn", "start_sec": 0.65, "end_sec": 1.1},
    ]
    ass_path = tmp_path / "valid_preview.ass"
    SubtitleEngine().generate_ass(words, SubtitleRules(), ass_path, target_width=540, target_height=960)

    plan = EditingPlan(
        job_id="qc_ok",
        input_video_path=str(vid),
        profile_name="sample_viral_tiktok",
        target_aspect_ratio="9:16",
        segments=[TimelineSegment(segment_id=1, role="hook", start_sec=0.0, end_sec=2.0)],
    )

    report = QualityControlEngine().inspect(
        vid,
        plan=plan,
        preview=True,
        subtitle_ass_path=ass_path,
        expected_words=words,
        subtitle_rules=SubtitleRules(),
        expected_duration_sec=2.0,
    )
    assert len(report.checks) == 8
    assert report.overall_passed is True
    assert report.score == 100.0


def test_qc_detects_wrong_resolution_clipped_audio_and_sync_drift(tmp_path: Path) -> None:
    vid = tmp_path / "faulty_clipped.mp4"
    # Wrong resolution (320x240 instead of 540x960), low FPS (10fps), and clipping audio (volume=30.0 -> 0dBFS)
    _gen_test_video(vid, width=320, height=240, fps=10, duration=2.0, color="green", audio_volume=30.0)

    expected_words = [
        {"word": "Word1", "start_sec": 0.2, "end_sec": 0.5},
        {"word": "Word2", "start_sec": 0.6, "end_sec": 0.9},
    ]
    # Shift ASS subtitle by +0.5s (> 150ms drift!) and use long overflow line
    shifted_words = [
        {"word": "SuperLongUnbrokenSubtitleLineThatExceedsAllowedWidth", "start_sec": 0.7, "end_sec": 1.1},
        {"word": "Word2", "start_sec": 1.1, "end_sec": 1.5},
    ]
    ass_path = tmp_path / "faulty_clipped.ass"
    SubtitleEngine().generate_ass(shifted_words, SubtitleRules(max_words_per_line=2), ass_path)

    plan = EditingPlan(
        job_id="qc_fail",
        input_video_path=str(vid),
        profile_name="sample_viral_tiktok",
        target_aspect_ratio="9:16",
        segments=[TimelineSegment(segment_id=1, role="hook", start_sec=0.0, end_sec=2.0)],
    )

    report = QualityControlEngine().inspect(
        vid,
        plan=plan,
        preview=True,
        subtitle_ass_path=ass_path,
        expected_words=expected_words,
        subtitle_rules=SubtitleRules(max_words_per_line=2),
    )
    failed_names = {c.name for c in report.checks if not c.passed}
    assert report.overall_passed is False
    assert report.score < 100.0
    assert "resolution" in failed_names
    assert "fps" in failed_names
    assert "audio_loudness_clipping" in failed_names
    assert "subtitle_presence_format" in failed_names
    assert "voice_subtitle_sync" in failed_names
    assert report.metrics.get("sync_drift_ms", 0) > 150.0


def test_qc_detects_black_frames_and_missing_audio(tmp_path: Path) -> None:
    vid = tmp_path / "black_silent.mp4"
    _gen_test_video(vid, width=540, height=960, fps=24, duration=2.0, color="black", with_audio=False)

    report = QualityControlEngine().inspect(vid, expect_audio=True, require_subtitles=True)
    failed_names = {c.name for c in report.checks if not c.passed}
    assert "corrupted_or_black_frames" in failed_names
    assert "audio_loudness_clipping" in failed_names
    assert "subtitle_presence_format" in failed_names
