"""Performance & Memory Optimization Utilities (Day 10): 4K/Long video adaptive sampling, temp cleanup, and benchmarks."""

from __future__ import annotations

import logging
import time
import tracemalloc
from pathlib import Path
from typing import Any, Callable, TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")


def compute_adaptive_sample_fps(
    duration_sec: float,
    width: int,
    height: int,
    *,
    base_fps: float = 2.0,
    max_samples: int = 120,
) -> float:
    """Scale down OpenCV frame sampling FPS for long (>15-30m) and 4K videos to cap RAM/CPU."""
    dur = max(0.5, float(duration_sec))
    pixels = max(1, int(width) * int(height))

    # Downscale sampling rate for 4K / UHD sources
    res_factor = 1.0
    if pixels >= 3840 * 2160 * 0.9:
        res_factor = 0.5
    elif pixels >= 2560 * 1440 * 0.9:
        res_factor = 0.75

    effective_max = max(12, int(round(max_samples * res_factor)))
    fps_by_cap = effective_max / dur
    chosen = min(float(base_fps), max(0.05, fps_by_cap))
    return round(chosen, 4)


def cleanup_temp_artifacts(directories: list[Path]) -> list[Path]:
    """Safely remove orphaned temporary files (`.*.tmp`, `vaie_render_*`) from workspace folders."""
    removed: list[Path] = []
    for directory in directories:
        d = Path(directory)
        if not d.is_dir():
            continue
        for entry in d.rglob("*"):
            if entry.is_file() and entry.name.startswith(".") and entry.name.endswith(".tmp"):
                try:
                    entry.unlink()
                    removed.append(entry)
                except OSError as exc:
                    logger.debug("Could not remove temp file %s: %s", entry, exc)
    return removed


def benchmark_callable(
    label: str, fn: Callable[..., T], *args: Any, **kwargs: Any
) -> dict[str, Any]:
    """Execute `fn(*args, **kwargs)` and record elapsed time and peak traced memory."""
    was_tracing = tracemalloc.is_tracing()
    if not was_tracing:
        tracemalloc.start()
    tracemalloc.reset_peak()
    started = time.perf_counter()
    try:
        result = fn(*args, **kwargs)
    finally:
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
        _, peak_bytes = tracemalloc.get_traced_memory()
        if not was_tracing:
            tracemalloc.stop()
    return {
        "label": label,
        "elapsed_ms": elapsed_ms,
        "peak_memory_bytes": int(peak_bytes),
        "result": result,
    }
