"""Tests for TransitionEngine: xfade/audio-crossfade sync, slow-speech anti-spam, and real FFmpeg render."""

from __future__ import annotations

import subprocess
from pathlib import Path

from core.media_tools import resolve_ffmpeg_bin
from core.transition_engine import TransitionEngine
from schemas.profile import TransitionRules


def test_slow_speech_anti_spam_forces_hard_cut() -> None:
    engine = TransitionEngine()
    rules = TransitionRules(
        allowed_transitions=[{"type": "whip_pan", "duration_ms": 220}]
    )
    t_slow, dur_slow = engine.resolve_transition_type("whip_pan", rules, speech_wps=1.5)
    assert t_slow == "hard_cut" and dur_slow == 0.0

    t_fast, dur_fast = engine.resolve_transition_type("whip_pan", rules, speech_wps=3.4)
    assert t_fast == "whip_pan" and dur_fast == 0.22


def test_transition_chain_xfade_and_acrossfade_render(tmp_path: Path) -> None:
    ffmpeg = resolve_ffmpeg_bin()
    engine = TransitionEngine()
    rules = TransitionRules(
        allowed_transitions=[
            {"type": "whip_pan", "duration_ms": 200},
            {"type": "zoom_punch", "duration_ms": 180},
        ]
    )

    chain = engine.build_chain(
        video_labels=["[v0]", "[v1]"],
        audio_labels=["[a0]", "[a1]"],
        durations_sec=[1.2, 1.2],
        transition_types=["hard_cut", "whip_pan"],
        rules=rules,
        speech_wps_list=[3.2, 3.2],
        video_out_label="[outv]",
        audio_out_label="[outa]",
    )
    assert chain.overlaps_sec == [0.2]
    assert abs(chain.total_duration_sec - 2.2) < 0.02
    assert any("xfade=transition=slideleft" in p for p in chain.filter_parts)
    # Audio crossfade is built from afade + adelay + amix (robust on FFmpeg 6.x/7.x)
    assert any("afade=t=out" in p for p in chain.filter_parts)
    assert any("adelay=1000:all=1" in p for p in chain.filter_parts)
    assert any("amix=inputs=2:duration=longest" in p for p in chain.filter_parts)

    # Render real FFmpeg output with xfade + audio crossfade
    clip = tmp_path / "clip.mp4"
    proc_gen = subprocess.run(
        [
            ffmpeg,
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc=size=320x240:rate=25:duration=1.2",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:sample_rate=44100:duration=1.2",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            str(clip),
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc_gen.returncode == 0

    prep = "[0:v]settb=AVTB[v0];[1:v]settb=AVTB[v1];[0:a]anull[a0];[1:a]anull[a1];"
    fc = prep + ";".join(chain.filter_parts)
    out_mp4 = tmp_path / "xfade_out.mp4"
    proc_xf = subprocess.run(
        [
            ffmpeg,
            "-y",
            "-i",
            str(clip),
            "-i",
            str(clip),
            "-filter_complex",
            fc,
            "-map",
            "[outv]",
            "-map",
            "[outa]",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            str(out_mp4),
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc_xf.returncode == 0, f"FFmpeg xfade failed: {proc_xf.stderr}"
    assert out_mp4.is_file() and out_mp4.stat().st_size > 1000
