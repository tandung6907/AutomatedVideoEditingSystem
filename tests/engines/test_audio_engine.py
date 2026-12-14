"""Tests for AudioEngine: loudnorm, BGM sidechain ducking, SFX delay, limiter, beat snap, and FFmpeg execution."""

from __future__ import annotations

import subprocess
from pathlib import Path

from core.audio_engine import AudioEngine
from core.media_tools import resolve_ffmpeg_bin
from schemas.editing import TimelineSegment
from schemas.profile import AudioRules


def test_audio_beat_snapping_keeps_hook_and_prevents_overlap() -> None:
    engine = AudioEngine()
    segs = [
        TimelineSegment(segment_id=1, role="hook", start_sec=3.0, end_sec=5.0),
        TimelineSegment(segment_id=2, role="main", start_sec=0.12, end_sec=2.05),
    ]
    snapped = engine.snap_segments_to_beats(segs, [0.0, 0.5, 1.0, 2.0, 3.1], max_shift_sec=0.18)
    assert snapped[0].start_sec == 3.0  # hook untouched
    assert snapped[1].start_sec == 0.0  # snapped from 0.12 -> 0.0
    assert snapped[1].end_sec == 2.0  # snapped from 2.05 -> 2.0


def test_audio_asset_resolution_and_filtergraph_syntax(tmp_path: Path) -> None:
    ffmpeg = resolve_ffmpeg_bin()
    assets = tmp_path / "assets"
    (assets / "bgm").mkdir(parents=True)
    (assets / "sfx").mkdir(parents=True)

    voice_wav = tmp_path / "voice.wav"
    bgm_wav = assets / "bgm" / "upbeat_modern.wav"
    sfx_wav = assets / "sfx" / "whoosh_impact.wav"

    for src_freq, out_p in ((440, voice_wav), (220, bgm_wav), (880, sfx_wav)):
        proc = subprocess.run(
            [
                ffmpeg,
                "-y",
                "-f",
                "lavfi",
                "-i",
                f"sine=frequency={src_freq}:sample_rate=44100:duration=1.5",
                str(out_p),
            ],
            capture_output=True,
            text=True,
            timeout=20,
        )
        assert proc.returncode == 0

    rules = AudioRules(
        target_voice_lufs=-14.0,
        bgm_enabled=True,
        bgm_mood_tags=["upbeat"],
        bgm_base_volume_db=-18.0,
        ducking={"enabled": True, "threshold_db": -30.0, "reduction_db": -10.0, "attack_ms": 60, "release_ms": 200},
        fade_in_ms=150,
        fade_out_ms=200,
        sfx_triggers={"on_hook_start": "whoosh_impact"},
    )
    engine = AudioEngine()
    assert engine.resolve_bgm_file(rules, assets) == bgm_wav
    assert engine.resolve_sfx_file("on_hook_start", rules, assets) == sfx_wav

    graph = engine.build_audio_graph(
        rules,
        voice_label="[0:a]",
        total_duration_sec=1.5,
        bgm_path=bgm_wav,
        sfx_events=[(0.1, sfx_wav, -10.0)],
        start_input_idx=1,
        enable_limiter=True,
        output_label="[outa]",
    )
    assert "sidechaincompress=" in graph.filter_complex
    assert "loudnorm=" in graph.filter_complex
    assert "alimiter=" in graph.filter_complex
    assert "adelay=100|100" in graph.filter_complex

    # Execute actual FFmpeg mix
    mixed_m4a = tmp_path / "mixed.m4a"
    cmd = [ffmpeg, "-y", "-i", str(voice_wav)]
    for extra in graph.extra_inputs:
        cmd.extend(["-i", str(extra)])
    cmd.extend(["-filter_complex", graph.filter_complex, "-map", "[outa]", "-c:a", "aac", str(mixed_m4a)])
    proc_mix = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    assert proc_mix.returncode == 0, f"FFmpeg audio mix failed: {proc_mix.stderr}"
    assert mixed_m4a.is_file() and mixed_m4a.stat().st_size > 1000
