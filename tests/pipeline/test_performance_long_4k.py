"""Tests for 4K/Long-video adaptive OpenCV sampling, temp artifact cleanup, and benchmarking."""

from __future__ import annotations

from pathlib import Path

from core.performance import (
    benchmark_callable,
    cleanup_temp_artifacts,
    compute_adaptive_sample_fps,
)


def test_adaptive_sample_fps_scales_down_for_4k_and_30min_videos() -> None:
    fps_short_hd = compute_adaptive_sample_fps(15.0, 1920, 1080, base_fps=2.5, max_samples=120)
    fps_long_30m = compute_adaptive_sample_fps(1800.0, 1920, 1080, base_fps=2.5, max_samples=120)
    fps_long_4k = compute_adaptive_sample_fps(1800.0, 3840, 2160, base_fps=2.5, max_samples=120)

    assert fps_short_hd == 2.5
    assert fps_long_30m < 0.1
    assert fps_long_4k <= fps_long_30m
    assert fps_long_4k >= 0.05


def test_cleanup_temp_artifacts_and_benchmark_callable(tmp_path: Path) -> None:
    tmp_file = tmp_path / ".render.tmp"
    real_file = tmp_path / "final.mp4"
    tmp_file.write_text("junk", encoding="utf-8")
    real_file.write_text("keep", encoding="utf-8")

    removed = cleanup_temp_artifacts([tmp_path])
    assert tmp_file in removed
    assert not tmp_file.exists()
    assert real_file.exists()

    bench = benchmark_callable("sum_test", lambda n: sum(range(n)), 10000)
    assert bench["label"] == "sum_test"
    assert bench["result"] == 49995000
    assert bench["elapsed_ms"] >= 0.0
    assert bench["peak_memory_bytes"] >= 0
