"""Tests for SubtitleEngine: ASS colors, timestamps, Windows escaping, grouping, animations, and FFmpeg burn-in."""

from __future__ import annotations

import subprocess
from pathlib import Path

from core.media_tools import resolve_ffmpeg_bin
from core.subtitle_engine import (
    SubtitleEngine,
    escape_ffmpeg_filter_path,
    format_ass_timestamp,
    hex_to_ass_color,
)
from schemas.editing import EditingPlan, TimelineSegment
from schemas.profile import SubtitleRules


def test_ass_color_timestamp_and_windows_path_escaping(tmp_path: Path) -> None:
    assert hex_to_ass_color("#FFFFFF") == "&H00FFFFFF"
    assert hex_to_ass_color("#FFD400") == "&H0000D4FF"
    assert hex_to_ass_color("#123456", alpha=128) == "&H80563412"
    assert hex_to_ass_color("invalid") == "&H00FFFFFF"

    assert format_ass_timestamp(-1.0) == "0:00:00.00"
    assert format_ass_timestamp(65.432) == "0:01:05.43"

    sub_file = tmp_path / "sub's [demo].ass"
    sub_file.write_text("dummy", encoding="utf-8")
    escaped = escape_ffmpeg_filter_path(sub_file)
    assert "\\" not in escaped.replace(r"\:", "").replace(r"\'", "").replace(r"\[", "").replace(r"\]", "")
    assert r"\'" in escaped
    assert r"\[" in escaped


def test_group_words_and_generate_ass_variants(tmp_path: Path) -> None:
    engine = SubtitleEngine()
    words = [
        {"word": "Bí", "start_sec": 0.1, "end_sec": 0.3},
        {"word": "quyết", "start_sec": 0.31, "end_sec": 0.6},
        {"word": "dựng", "start_sec": 0.62, "end_sec": 0.9},
        {"word": "video", "start_sec": 0.92, "end_sec": 1.2},
        {"word": "nhanh", "start_sec": 1.25, "end_sec": 1.55},
        {"word": "chuẩn", "start_sec": 2.4, "end_sec": 2.7},  # > 0.65s gap splits cue
        {"word": "TikTok", "start_sec": 2.75, "end_sec": 3.1},
    ]

    for anim in ("pop_in_word_highlight", "karaoke", "fade"):
        rules = SubtitleRules(
            animation=anim,
            max_words_per_line=3,
            max_lines=2,
            position="lower_center_safe",
        )
        ass_path = tmp_path / f"test_{anim}.ass"
        out = engine.generate_ass(
            words,
            rules,
            ass_path,
            highlight_keywords=["quyết", "TikTok"],
            target_width=1080,
            target_height=1920,
        )
        assert out.is_file()
        content = out.read_text(encoding="utf-8")
        assert "[Script Info]" in content
        assert "[V4+ Styles]" in content
        assert "[Events]" in content
        assert "Dialogue:" in content
        assert "&H0000D4FF" in content  # highlight color applied
        if anim == "karaoke":
            assert r"\k" in content
        elif anim == "fade":
            assert r"\fad(120,120)" in content
        else:
            assert r"\fscx88" in content


def test_remap_words_accounts_for_hook_order_and_xfade_overlap(tmp_path: Path) -> None:
    engine = SubtitleEngine()
    plan = EditingPlan(
        job_id="j1",
        input_video_path="demo.mp4",
        profile_name="sample_viral_tiktok",
        target_aspect_ratio="9:16",
        segments=[
            TimelineSegment(segment_id=1, role="hook", start_sec=4.0, end_sec=6.0, text_preview="Hook line"),
            TimelineSegment(segment_id=2, role="main", start_sec=0.5, end_sec=2.5, text_preview="Main line"),
        ],
    )
    raw_words = [
        {"word": "MainOne", "start_sec": 0.7, "end_sec": 1.1},
        {"word": "HookOne", "start_sec": 4.2, "end_sec": 4.6},
    ]
    remapped = engine.remap_words_to_plan(raw_words, plan, transition_overlaps=[0.2])
    assert len(remapped) == 2
    assert remapped[0]["word"] == "HookOne"
    assert abs(remapped[0]["start_sec"] - 0.2) < 0.02
    assert remapped[1]["word"] == "MainOne"
    # Segment 2 starts at 2.0 - 0.2 overlap = 1.8; word offset 0.2 -> 2.0
    assert abs(remapped[1]["start_sec"] - 2.0) < 0.02

    # Fallback to text_preview when words is empty
    fallback = engine.remap_words_to_plan([], plan)
    assert [w["word"] for w in fallback] == ["Hook", "line", "Main", "line"]


def test_ffmpeg_ass_filter_renders_cleanly_on_windows(tmp_path: Path) -> None:
    ffmpeg = resolve_ffmpeg_bin()
    engine = SubtitleEngine()
    ass_path = tmp_path / "burn_test.ass"
    engine.generate_ass(
        [{"word": "Hello", "start_sec": 0.1, "end_sec": 0.8}],
        SubtitleRules(),
        ass_path,
        target_width=320,
        target_height=240,
    )
    sub_filter = engine.build_ffmpeg_subtitle_filter(ass_path)
    out_mp4 = tmp_path / "burned.mp4"
    proc = subprocess.run(
        [
            ffmpeg,
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=navy:s=320x240:r=20:d=1.0",
            "-vf",
            sub_filter,
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(out_mp4),
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 0, f"FFmpeg ASS burn failed: {proc.stderr}"
    assert out_mp4.is_file() and out_mp4.stat().st_size > 1000
