"""Unit & integration tests for Day 5 EditingPlanner and Multi-Ratio VideoEditor."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from claude_integration.claude_client import ClaudeClient
from config.settings import Settings
from core.editing_planner import EditingPlanner
from core.media_tools import resolve_ffmpeg_bin
from core.schemas import EditingProfile
from core.video_analyzer import VideoAnalyzer
from core.video_editor import VideoEditor


def _create_offcenter_subject_video(video_path: Path, duration_sec: float = 6.0) -> None:
    """Create a 640x360 video with a distinct bright subject on the RIGHT side + audio."""
    raw_avi = video_path.with_name(f"{video_path.stem}_raw.avi")
    w, h, fps = 640, 360, 15
    writer = cv2.VideoWriter(str(raw_avi), cv2.VideoWriter_fourcc(*"MJPG"), fps, (w, h))
    for i in range(int(duration_sec * fps)):
        frame = np.full((h, w, 3), (15, 18, 22), dtype=np.uint8)
        # Bright textured subject box shifted strongly to the right (x=470..590)
        cx_shift = int(4 * np.sin(i * 0.4))
        cv2.rectangle(frame, (470 + cx_shift, 80), (590 + cx_shift, 270), (140, 180, 230), -1)
        cv2.circle(frame, (530 + cx_shift, 130), 28, (180, 210, 245), -1)
        cv2.putText(frame, "HOST", (492 + cx_shift, 230), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (20, 20, 20), 2)
        writer.write(frame)
    writer.release()

    ffmpeg = resolve_ffmpeg_bin()
    proc = subprocess.run(
        [
            ffmpeg, "-y",
            "-i", str(raw_avi),
            "-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=16000:duration={duration_sec}",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
            str(video_path),
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, f"FFmpeg failed: {proc.stderr}"
    raw_avi.unlink(missing_ok=True)


def test_editing_planner_adaptive_rules_hook_and_no_word_cut() -> None:
    profile = EditingProfile(profile_name="viral_test", display_name="Viral Test")

    # Input analysis with 3 utterances separated by silences:
    # 1) Slow intro [0.1, 2.2] (3 words in 2.1s -> 1.43 wps < 2.2 => no zoom spam!)
    # 2) Silence [2.2, 3.0]
    # 3) High-impact question hook [3.0, 4.9] (7 words in 1.9s -> 3.68 wps)
    # 4) Silence [4.9, 5.6]
    # 5) Ending [5.6, 7.3]
    fake_analysis = {
        "metadata": {"duration_sec": 7.5, "width": 1280, "height": 720, "has_audio": True},
        "editing": {"scenes": []},
        "audio": {
            "duration_sec": 7.5,
            "silence_intervals": [
                {"start_sec": 2.2, "end_sec": 3.0, "duration_sec": 0.8},
                {"start_sec": 4.9, "end_sec": 5.6, "duration_sec": 0.7},
            ],
            "transcript_segments": [
                {"start_sec": 0.1, "end_sec": 2.2, "text": "Hôm nay mình chia sẻ", "words": []},
                {"start_sec": 3.0, "end_sec": 4.9, "text": "Tại sao 90% video bị flop ngay?", "words": []},
                {"start_sec": 5.6, "end_sec": 7.3, "text": "Hãy đăng ký kênh nhé", "words": []},
            ],
            "words": [
                {"word": "Hôm", "start_sec": 0.15, "end_sec": 0.70, "confidence": 0.98},
                {"word": "nay", "start_sec": 0.75, "end_sec": 1.35, "confidence": 0.98},
                {"word": "chậm", "start_sec": 1.40, "end_sec": 2.15, "confidence": 0.98},
                {"word": "Tại", "start_sec": 3.02, "end_sec": 3.24, "confidence": 0.99},
                {"word": "sao", "start_sec": 3.25, "end_sec": 3.45, "confidence": 0.99},
                {"word": "90%", "start_sec": 3.46, "end_sec": 3.75, "confidence": 0.99},
                {"word": "video", "start_sec": 3.76, "end_sec": 4.05, "confidence": 0.99},
                {"word": "bị", "start_sec": 4.06, "end_sec": 4.28, "confidence": 0.99},
                {"word": "flop", "start_sec": 4.29, "end_sec": 4.58, "confidence": 0.99},
                {"word": "ngay?", "start_sec": 4.59, "end_sec": 4.88, "confidence": 0.99},
                {"word": "Hãy", "start_sec": 5.62, "end_sec": 5.95, "confidence": 0.97},
                {"word": "đăng", "start_sec": 5.96, "end_sec": 6.35, "confidence": 0.97},
                {"word": "ký", "start_sec": 6.36, "end_sec": 6.75, "confidence": 0.97},
                {"word": "ngay", "start_sec": 6.76, "end_sec": 7.25, "confidence": 0.97},
            ],
        },
    }

    planner = EditingPlanner(settings=Settings(ANTHROPIC_API_KEY=""))
    plan = planner.create_plan(
        job_id="test_job_01",
        input_video_path=Path("input/demo.mp4"),
        profile=profile,
        input_analysis=fake_analysis,
        target_aspect_ratio="9:16",
        use_claude=False,
    )

    assert len(plan.segments) == 3
    # Hook selected from the impactful question segment and placed first
    assert plan.segments[0].role == "hook"
    assert "90%" in plan.segments[0].text_preview or "Tại sao" in plan.segments[0].text_preview
    assert plan.segments[0].zoom_scale > 1.0

    # Slow speech segment keeps zoom_scale == 1.0 and hard_cut
    slow_segs = [s for s in plan.segments if "chậm" in s.text_preview]
    assert len(slow_segs) == 1
    assert slow_segs[0].zoom_scale == 1.0
    assert slow_segs[0].transition_in == "hard_cut"

    # Silences removed => estimated output shorter than 7.5s, and no word split mid-interval
    assert plan.estimated_output_duration_sec < 7.2
    assert plan.removed_silence_sec > 0.3

    words = fake_analysis["audio"]["words"]
    for seg in plan.segments:
        for w in words:
            assert not (w["start_sec"] < seg.start_sec < w["end_sec"])
            assert not (w["start_sec"] < seg.end_sec < w["end_sec"])


def test_editing_planner_claude_mock(tmp_path: Path) -> None:
    profile = EditingProfile(profile_name="viral_test", display_name="Viral Test")
    claude_plan_json = {
        "job_id": "ignored",
        "input_video_path": "ignored",
        "profile_name": "ignored",
        "target_aspect_ratio": "16:9",
        "segments": [
            {"segment_id": 1, "role": "hook", "start_sec": 1.0, "end_sec": 2.5, "zoom_scale": 1.12, "transition_in": "zoom_punch"},
            {"segment_id": 2, "role": "ending", "start_sec": 3.0, "end_sec": 4.8, "zoom_scale": 1.0, "transition_in": "hard_cut"},
        ],
        "bgm_mood": "upbeat",
    }

    fake_client = ClaudeClient(
        settings=Settings(ANTHROPIC_API_KEY="sk-ant-test"),
        client_factory=lambda **_kw: SimpleNamespace(
            messages=SimpleNamespace(
                create=lambda **_args: SimpleNamespace(
                    content=[SimpleNamespace(text=json.dumps(claude_plan_json))],
                    usage=SimpleNamespace(input_tokens=50, output_tokens=90),
                )
            )
        ),
    )
    planner = EditingPlanner(claude_client=fake_client)
    plan = planner.create_plan(
        job_id="claude_job",
        input_video_path=tmp_path / "in.mp4",
        profile=profile,
        input_analysis={"metadata": {"duration_sec": 5.0}, "audio": {"silence_intervals": [], "words": []}},
        target_aspect_ratio="16:9",
        use_claude=True,
    )
    assert plan.planner_mode == "claude_api"
    assert len(plan.segments) == 2
    assert plan.estimated_output_duration_sec == 3.3


def test_smart_reframe_and_multi_ratio_rough_cut_render(tmp_path: Path) -> None:
    src_video = tmp_path / "subject_right.mp4"
    _create_offcenter_subject_video(src_video, duration_sec=6.0)

    editor = VideoEditor()
    # Subject is on the right side (x ~ 470..590 out of 640); 9:16 crop should shift right (> 200)
    cw, ch, cx, cy = editor.compute_smart_crop_box(
        src_video,
        start_sec=0.5,
        end_sec=2.5,
        target_w=1080,
        target_h=1920,
        zoom_scale=1.0,
    )
    assert cw % 2 == 0 and ch % 2 == 0
    assert cx > 180

    profile = EditingProfile(profile_name="viral_test", display_name="Viral Test")
    planner = EditingPlanner(settings=Settings(ANTHROPIC_API_KEY=""))
    fake_analysis = {
        "metadata": {"duration_sec": 6.0, "width": 640, "height": 360, "has_audio": True},
        "audio": {
            "duration_sec": 6.0,
            "silence_intervals": [{"start_sec": 2.2, "end_sec": 3.2, "duration_sec": 1.0}],
            "words": [],
            "transcript_segments": [],
        },
    }

    analyzer = VideoAnalyzer()
    expected_dims = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080)}
    for ratio, (exp_w, exp_h) in expected_dims.items():
        plan = planner.create_plan(
            job_id=f"render_{ratio}",
            input_video_path=src_video,
            profile=profile,
            input_analysis=fake_analysis,
            target_aspect_ratio=ratio,  # type: ignore[arg-type]
            use_claude=False,
        )
        out_mp4 = tmp_path / f"out_{ratio.replace(':', 'x')}.mp4"
        rendered = editor.render_rough_cut(plan, profile, out_mp4, preview=False)
        assert rendered.exists()
        out_meta = analyzer.probe_metadata(rendered)
        assert (out_meta.width, out_meta.height) == (exp_w, exp_h)
        assert out_meta.aspect_ratio == ratio
        assert out_meta.has_audio is True
        # Silence removed (~1s) => output shorter than original 6.0s
        assert 4.4 <= out_meta.duration_sec <= 5.6
