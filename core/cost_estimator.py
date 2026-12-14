"""Pre-flight AI & compute cost estimator per video."""

from __future__ import annotations

from typing import Any


def estimate_video_processing_cost(
    duration_sec: float,
    *,
    target_aspect_ratio: str = "9:16",
    enable_asr: bool = True,
    use_claude: bool = True,
    preview: bool = False,
) -> dict[str, Any]:
    """Estimate Whisper ASR, Claude API, compute cost (USD), and expected render duration."""
    dur_min = max(0.05, float(duration_sec) / 60.0)
    # Local faster-whisper incurs compute-equivalent ~$0.002/min; API Whisper ~$0.006/min
    asr_cost = round(dur_min * 0.002, 5) if enable_asr else 0.0
    # Claude Sonnet structured plan (~2k in + ~1k out tokens per video)
    claude_cost = round(0.015 + dur_min * 0.003, 5) if use_claude else 0.0
    ratio_mult = 1.0 if target_aspect_ratio == "16:9" else 1.15
    quality_mult = 0.45 if preview else 1.0
    compute_cost = round(dur_min * 0.004 * ratio_mult * quality_mult, 5)
    total_usd = round(asr_cost + claude_cost + compute_cost, 5)

    est_render_sec = round(max(2.0, float(duration_sec) * (0.45 if preview else 1.2) * ratio_mult), 1)
    return {
        "duration_sec": round(float(duration_sec), 2),
        "target_aspect_ratio": target_aspect_ratio,
        "preview": preview,
        "breakdown_usd": {
            "whisper_asr": asr_cost,
            "claude_api": claude_cost,
            "ffmpeg_compute": compute_cost,
        },
        "total_estimated_usd": total_usd,
        "estimated_render_sec": est_render_sec,
    }
