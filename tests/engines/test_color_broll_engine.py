"""Tests for ColorBrollEngine: color grading filter syntax, missing LUT safety, and B-roll overlay."""

from __future__ import annotations

import subprocess
from pathlib import Path

from core.color_broll_engine import ColorBrollEngine
from core.media_tools import resolve_ffmpeg_bin
from schemas.profile import ColorGradingRules


def test_color_filter_and_missing_lut_fallback(tmp_path: Path) -> None:
    engine = ColorBrollEngine()
    rules = ColorGradingRules(
        brightness=0.05,
        contrast=1.15,
        saturation=1.2,
        gamma=1.05,
        temperature_shift=6.0,
        sharpen_amount=0.3,
        lut_file="nonexistent.cube",
    )
    expr = engine.build_color_filter(rules, assets_dir=tmp_path)
    assert "eq=" in expr
    assert "colorbalance=" in expr
    assert "unsharp=" in expr
    assert "lut3d" not in expr


def test_broll_overlay_renders_cleanly_in_ffmpeg(tmp_path: Path) -> None:
    ffmpeg = resolve_ffmpeg_bin()
    assets = tmp_path / "assets"
    (assets / "broll").mkdir(parents=True)
    main_vid = tmp_path / "main.mp4"
    broll_vid = assets / "broll" / "laptop_typing_demo.mp4"

    for color_name, out_p in (("blue", main_vid), ("red", broll_vid)):
        proc = subprocess.run(
            [
                ffmpeg,
                "-y",
                "-f",
                "lavfi",
                "-i",
                f"color=c={color_name}:s=320x240:r=20:duration=2.0",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                str(out_p),
            ],
            capture_output=True,
            text=True,
            timeout=20,
        )
        assert proc.returncode == 0

    engine = ColorBrollEngine()
    matched = engine.resolve_broll_clip("typing on laptop", assets)
    assert matched == broll_vid

    color_expr = engine.build_color_filter(ColorGradingRules(brightness=0.04, contrast=1.1))
    broll_res = engine.build_broll_overlays(
        "[vc]",
        [{"path": matched, "start_sec": 0.4, "duration_sec": 0.8, "query": "laptop"}],
        target_w=320,
        target_h=240,
        fps=20.0,
        start_input_idx=1,
        output_label="[outv]",
    )
    fc = f"[0:v]{color_expr}[vc];" + ";".join(broll_res.filter_parts)
    out_mp4 = tmp_path / "color_broll.mp4"
    proc_run = subprocess.run(
        [
            ffmpeg,
            "-y",
            "-i",
            str(main_vid),
            "-i",
            str(broll_vid),
            "-filter_complex",
            fc,
            "-map",
            "[outv]",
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
    assert proc_run.returncode == 0, f"FFmpeg color+broll failed: {proc_run.stderr}"
    assert out_mp4.is_file() and out_mp4.stat().st_size > 1000
