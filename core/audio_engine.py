"""Audio Engine (Day 6): Voice normalization, BGM sidechain ducking, SFX triggers, fade, limiter, and beat sync."""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from schemas.editing import TimelineSegment
from schemas.profile import AudioRules

logger = logging.getLogger(__name__)

_AUDIO_EXTENSIONS = {".mp3", ".wav", ".aac", ".m4a", ".ogg", ".flac"}
_MIX_SAMPLE_RATE = 48000


@dataclass
class AudioFilterPlan:
    """Resolved extra audio inputs and FFmpeg filter_complex graph for audio mixing."""

    extra_inputs: list[Path] = field(default_factory=list)
    filter_complex: str = ""
    output_label: str = "[outa]"
    bgm_used: Path | None = None
    sfx_used: list[dict[str, Any]] = field(default_factory=list)


def _db_to_linear(db_value: float, minimum: float = 0.001, maximum: float = 1.0) -> float:
    linear = math.pow(10.0, float(db_value) / 20.0)
    return max(minimum, min(maximum, linear))


class AudioEngine:
    """Builds FFmpeg audio filtergraphs for voice normalization, ducking, SFX, and beat sync."""

    def resolve_bgm_file(
        self,
        rules: AudioRules,
        assets_dir: Path | None,
        explicit_bgm: Path | None = None,
    ) -> Path | None:
        """Pick explicit BGM file if valid, else best tag match inside assets/bgm/."""
        if explicit_bgm is not None and explicit_bgm.is_file():
            return explicit_bgm
        if not rules.bgm_enabled or assets_dir is None:
            return None
        bgm_dir = assets_dir / "bgm"
        if not bgm_dir.is_dir():
            return None

        candidates = [
            p
            for p in sorted(bgm_dir.rglob("*"))
            if p.is_file() and not p.name.startswith(".") and p.suffix.lower() in _AUDIO_EXTENSIONS
        ]
        if not candidates:
            return None

        tags = {t.strip().lower() for t in rules.bgm_mood_tags if t.strip()}
        if not tags:
            return candidates[0]

        def _score(path: Path) -> int:
            name = path.stem.lower()
            return sum(2 for t in tags if t in name)

        candidates.sort(key=_score, reverse=True)
        return candidates[0]

    def resolve_sfx_file(
        self,
        trigger_name: str,
        rules: AudioRules,
        assets_dir: Path | None,
    ) -> Path | None:
        """Find matching SFX audio clip under assets/sfx/ for a rule trigger."""
        if assets_dir is None:
            return None
        sfx_dir = assets_dir / "sfx"
        if not sfx_dir.is_dir():
            return None

        mapped_keyword = (rules.sfx_triggers.get(trigger_name) or trigger_name).strip().lower()
        if not mapped_keyword:
            return None

        candidates = [
            p
            for p in sorted(sfx_dir.rglob("*"))
            if p.is_file() and not p.name.startswith(".") and p.suffix.lower() in _AUDIO_EXTENSIONS
        ]
        for cand in candidates:
            if mapped_keyword in cand.stem.lower() or trigger_name.lower() in cand.stem.lower():
                return cand
        return None

    def snap_segments_to_beats(
        self,
        segments: list[TimelineSegment],
        beat_timestamps: list[float],
        *,
        max_shift_sec: float = 0.18,
        min_duration_sec: float = 0.5,
    ) -> list[TimelineSegment]:
        """Nudge non-hook segment boundaries toward nearby music beats without overlaps."""
        if not segments or not beat_timestamps:
            return segments

        beats = sorted(float(b) for b in beat_timestamps if b >= 0.0)
        snapped: list[TimelineSegment] = []

        for seg in segments:
            if seg.role == "hook":
                snapped.append(seg)
                continue

            new_start = seg.start_sec
            new_end = seg.end_sec

            nearest_start = min(beats, key=lambda b: abs(b - seg.start_sec))
            if abs(nearest_start - seg.start_sec) <= max_shift_sec:
                if (new_end - nearest_start) >= min_duration_sec and nearest_start >= 0.0:
                    new_start = round(nearest_start, 3)

            nearest_end = min(beats, key=lambda b: abs(b - seg.end_sec))
            if abs(nearest_end - seg.end_sec) <= max_shift_sec:
                if (nearest_end - new_start) >= min_duration_sec:
                    new_end = round(nearest_end, 3)

            snapped.append(seg.model_copy(update={"start_sec": new_start, "end_sec": new_end}))
        return snapped

    def build_audio_graph(
        self,
        rules: AudioRules,
        *,
        voice_label: str = "[voice_raw]",
        total_duration_sec: float = 10.0,
        bgm_path: Path | None = None,
        sfx_events: list[tuple[float, Path, float]] | None = None,
        start_input_idx: int = 1,
        bgm_gain_adjust_db: float = 0.0,
        enable_limiter: bool = False,
        output_label: str = "[outa]",
    ) -> AudioFilterPlan:
        """Construct FFmpeg audio filter_complex snippet for voice, BGM ducking, SFX, fade & limiter."""
        dur = max(0.2, float(total_duration_sec))
        target_lufs = max(-24.0, min(-5.0, float(rules.target_voice_lufs)))
        parts: list[str] = []
        extra_inputs: list[Path] = []
        sfx_used: list[dict[str, Any]] = []

        # loudnorm internally upsamples to 192 kHz; normalize sample format, sample rate,
        # and stereo channel layout so mono voice + stereo BGM/SFX never fail in
        # sidechaincompress or amix on any FFmpeg build.
        a_norm_fmt = f"aresample={_MIX_SAMPLE_RATE},aformat=sample_fmts=fltp:sample_rates={_MIX_SAMPLE_RATE}:channel_layouts=stereo"
        parts.append(
            f"{voice_label}loudnorm=I={target_lufs:.1f}:TP=-1.5:LRA=11,{a_norm_fmt}[v_norm]"
        )
        mix_labels: list[str] = []

        use_bgm = bgm_path is not None and rules.bgm_enabled and Path(bgm_path).is_file()
        next_idx = int(start_input_idx)
        bgm_used: Path | None = None

        if use_bgm and bgm_path is not None:
            bgm_used = Path(bgm_path)
            bgm_input_idx = next_idx
            next_idx += 1
            extra_inputs.append(bgm_used)

            bgm_vol_db = max(-42.0, min(0.0, float(rules.bgm_base_volume_db) + float(bgm_gain_adjust_db)))
            parts.append(
                f"[{bgm_input_idx}:a]aloop=loop=-1:size=2000000000,"
                f"atrim=start=0:end={dur:.3f},asetpts=PTS-STARTPTS,"
                f"volume={bgm_vol_db:.2f}dB,{a_norm_fmt}[bgm_base]"
            )

            duck_cfg = rules.ducking if isinstance(rules.ducking, dict) else {}
            if duck_cfg.get("enabled", True):
                thresh_db = float(duck_cfg.get("threshold_db", -30.0))
                thresh_lin = _db_to_linear(thresh_db, minimum=0.001, maximum=0.9)
                reduction_db = abs(float(duck_cfg.get("reduction_db", -10.0)))
                ratio = max(2.0, min(20.0, round(2.0 + reduction_db / 2.0, 2)))
                attack_ms = max(5, min(2000, int(duck_cfg.get("attack_ms", 80))))
                release_ms = max(20, min(4000, int(duck_cfg.get("release_ms", 280))))

                parts.append("[v_norm]asplit=2[v_main][v_sc]")
                parts.append(
                    f"[bgm_base][v_sc]sidechaincompress="
                    f"threshold={thresh_lin:.4f}:ratio={ratio:.2f}:"
                    f"attack={attack_ms}:release={release_ms}[bgm_ducked]"
                )
                mix_labels.extend(["[v_main]", "[bgm_ducked]"])
            else:
                mix_labels.extend(["[v_norm]", "[bgm_base]"])
        else:
            mix_labels.append("[v_norm]")

        for idx_sfx, item in enumerate(sfx_events or []):
            ts_sec, sfx_path, sfx_db = item
            resolved_sfx = Path(sfx_path)
            if not resolved_sfx.is_file():
                continue
            if ts_sec < 0.0 or ts_sec >= dur:
                continue
            sfx_input_idx = next_idx
            next_idx += 1
            extra_inputs.append(resolved_sfx)
            delay_ms = max(0, int(round(ts_sec * 1000.0)))
            vol_db = max(-36.0, min(0.0, float(sfx_db)))
            lbl = f"[sfx_{idx_sfx}]"
            parts.append(
                f"[{sfx_input_idx}:a]atrim=start=0:end={max(0.1, dur - ts_sec):.3f},"
                f"asetpts=PTS-STARTPTS,adelay={delay_ms}:all=1,volume={vol_db:.2f}dB,"
                f"{a_norm_fmt}{lbl}"
            )
            mix_labels.append(lbl)
            sfx_used.append({"path": str(resolved_sfx), "timestamp_sec": round(ts_sec, 3)})

        if len(mix_labels) == 1:
            pre_fade_label = mix_labels[0]
        else:
            pre_fade_label = "[a_mixed]"
            parts.append(
                f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:dropout_transition=2:normalize=0{pre_fade_label}"
            )

        fade_in_sec = min(dur * 0.35, max(0.0, float(rules.fade_in_ms) / 1000.0))
        fade_out_sec = min(dur * 0.35, max(0.0, float(rules.fade_out_ms) / 1000.0))
        post_filters: list[str] = []
        if fade_in_sec >= 0.01:
            post_filters.append(f"afade=t=in:st=0:d={fade_in_sec:.3f}")
        if fade_out_sec >= 0.01 and dur > fade_out_sec:
            fade_out_st = max(0.0, dur - fade_out_sec)
            post_filters.append(f"afade=t=out:st={fade_out_st:.3f}:d={fade_out_sec:.3f}")
        if enable_limiter:
            post_filters.append("alimiter=limit=0.92:attack=5:release=50")

        if post_filters:
            parts.append(f"{pre_fade_label}{','.join(post_filters)}{output_label}")
        else:
            parts.append(f"{pre_fade_label}anull{output_label}")

        return AudioFilterPlan(
            extra_inputs=extra_inputs,
            filter_complex=";".join(parts),
            output_label=output_label,
            bgm_used=bgm_used,
            sfx_used=sfx_used,
        )

    def build_mix_filter(
        self,
        rules: AudioRules,
        bgm_path: Path | None = None,
        *,
        total_duration_sec: float = 10.0,
        bgm_gain_adjust_db: float = 0.0,
        enable_limiter: bool = False,
    ) -> str:
        """Construct FFmpeg audio filter_complex snippet (backward-compatible helper)."""
        plan = self.build_audio_graph(
            rules,
            voice_label="[0:a]",
            total_duration_sec=total_duration_sec,
            bgm_path=bgm_path,
            start_input_idx=1,
            bgm_gain_adjust_db=bgm_gain_adjust_db,
            enable_limiter=enable_limiter,
            output_label="[outa]",
        )
        return plan.filter_complex
