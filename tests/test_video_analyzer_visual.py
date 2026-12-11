"""Unit tests for Day 2 VideoAnalyzer Visual, Metadata, Scene Detection & Motion."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from core.media_tools import resolve_ffmpeg_bin
from core.video_analyzer import VideoAnalyzer


def _run_ffmpeg(args: list[str]) -> None:
    ffmpeg = resolve_ffmpeg_bin()
    proc = subprocess.run([ffmpeg, "-y", *args], capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, f"FFmpeg failed: {proc.stderr}"


def test_probe_metadata_and_missing_file(tmp_path: Path) -> None:
    analyzer = VideoAnalyzer()
    with pytest.raises(FileNotFoundError):
        analyzer.probe_metadata(tmp_path / "does_not_exist.mp4")

    clip = tmp_path / "sample_16x9.mp4"
    _run_ffmpeg(
        [
            "-f", "lavfi", "-i", "testsrc=size=640x360:rate=24:duration=2.0",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=16000:duration=2.0",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
            str(clip),
        ]
    )

    meta = analyzer.probe_metadata(clip)
    assert meta.width == 640
    assert meta.height == 360
    assert meta.aspect_ratio == "16:9"
    assert 23.0 <= meta.fps <= 25.0
    assert 1.8 <= meta.duration_sec <= 2.3
    assert meta.has_audio is True
    assert meta.video_codec == "h264"


def test_scene_detection_multi_cut_video(tmp_path: Path) -> None:
    # Build 3 distinct high-contrast scenes concatenated together (2.0s each -> 6.0s total)
    clip = tmp_path / "multi_scene.mp4"
    _run_ffmpeg(
        [
            "-f", "lavfi", "-i", "color=c=red:size=320x240:rate=24:duration=2.0",
            "-f", "lavfi", "-i", "testsrc=size=320x240:rate=24:duration=2.0",
            "-f", "lavfi", "-i", "color=c=blue:size=320x240:rate=24:duration=2.0",
            "-filter_complex", "[0:v][1:v][2:v]concat=n=3:v=1:a=0[outv]",
            "-map", "[outv]", "-c:v", "libx264", "-pix_fmt", "yuv420p",
            str(clip),
        ]
    )

    analyzer = VideoAnalyzer()
    editing = analyzer.detect_scenes(clip, threshold=20.0)
    assert editing.total_scenes >= 2
    assert editing.avg_shot_duration_sec > 0.0
    assert editing.min_shot_duration_sec <= editing.avg_shot_duration_sec <= editing.max_shot_duration_sec
    assert editing.cuts_per_minute > 0.0


def test_visual_colors_brightness_and_motion(tmp_path: Path) -> None:
    # Bright red/warm static clip vs moving testsrc2 clip
    bright_clip = tmp_path / "bright_red.mp4"
    _run_ffmpeg(
        [
            "-f", "lavfi", "-i", "color=c=#FF3322:size=320x568:rate=24:duration=2.0",
            "-c:v", "libx264", "-pix_fmt", "yuv420p",
            str(bright_clip),
        ]
    )

    analyzer = VideoAnalyzer()
    res_bright = analyzer.analyze_visual(bright_clip)
    vis_bright = res_bright["visual"]
    assert vis_bright["aspect_ratio"] == "9:16"
    assert vis_bright["avg_brightness"] > 0.7
    assert vis_bright["avg_saturation"] > 0.7
    assert len(vis_bright["dominant_colors"]) >= 1
    assert vis_bright["dominant_colors"][0].startswith("#")
    assert vis_bright["camera_motion_level"] == "static"

    # Animated motion clip
    motion_clip = tmp_path / "motion.mp4"
    _run_ffmpeg(
        [
            "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=24:duration=2.5",
            "-c:v", "libx264", "-pix_fmt", "yuv420p",
            str(motion_clip),
        ]
    )
    res_motion = analyzer.analyze_visual(motion_clip)
    vis_motion = res_motion["visual"]
    assert vis_motion["sampled_frames"] >= 4
    assert vis_motion["mean_motion_magnitude"] > 0.35
    assert vis_motion["camera_motion_level"] in ("subtle", "dynamic")
