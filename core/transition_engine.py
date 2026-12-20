"""Transition Engine (Day 6): Hard cuts, FFmpeg xfade transitions, zoom punches, and anti-spam pacing."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from schemas.profile import TransitionRules

logger = logging.getLogger(__name__)

_XFADE_MAP: dict[str, str] = {
    "whip_pan": "slideleft",
    "flash": "fadewhite",
    "zoom_punch": "smoothup",
    "crossfade": "fade",
    "dissolve": "dissolve",
}


@dataclass
class TransitionFilterResult:
    """Result of chaining video/audio segment transitions via concat or xfade + audio crossfade."""

    filter_parts: list[str] = field(default_factory=list)
    video_output_label: str = "[outv_trans]"
    audio_output_label: str | None = None
    overlaps_sec: list[float] = field(default_factory=list)
    effective_transitions: list[str] = field(default_factory=list)
    total_duration_sec: float = 0.0


class TransitionEngine:
    """Selects and renders transitions based on profile rules and adaptive pacing context."""

    def resolve_transition_type(
        self,
        requested: str,
        rules: TransitionRules,
        *,
        speech_wps: float = 0.0,
    ) -> tuple[str, float]:
        """Resolve effective transition style and duration in seconds (with slow-speech anti-spam)."""
        req = (requested or rules.primary_cut_style or "hard_cut").strip().lower()
        if 0.0 < speech_wps < 2.2:
            return "hard_cut", 0.0

        allowed_by_type: dict[str, float] = {}
        for item in rules.allowed_transitions or []:
            t_name = str(item.get("type", "")).strip().lower()
            if not t_name:
                continue
            dur_ms = float(item.get("duration_ms", 0.0))
            allowed_by_type[t_name] = max(0.0, dur_ms / 1000.0)

        if req == "hard_cut":
            return "hard_cut", 0.0

        if req in allowed_by_type:
            dur = allowed_by_type[req]
            if dur <= 0.0 and req in _XFADE_MAP:
                dur = 0.20
            return req, dur

        if req in _XFADE_MAP:
            return req, 0.20

        return "hard_cut", 0.0

    def build_transition_filter(
        self,
        rules: TransitionRules,
        transition_type: str,
        *,
        offset_sec: float = 1.0,
        duration_sec: float | None = None,
    ) -> str:
        """Build an FFmpeg transition filter expression for a single boundary."""
        t_style, rule_dur = self.resolve_transition_type(transition_type, rules)
        dur = rule_dur if duration_sec is None else max(0.0, float(duration_sec))
        if t_style == "hard_cut" or dur < 0.05:
            return "concat=n=2:v=1:a=0"

        xfade_name = _XFADE_MAP.get(t_style, "fade")
        safe_offset = max(0.05, float(offset_sec))
        return f"xfade=transition={xfade_name}:duration={dur:.3f}:offset={safe_offset:.3f}"

    def build_chain(
        self,
        video_labels: list[str],
        audio_labels: list[str] | None,
        durations_sec: list[float],
        transition_types: list[str],
        rules: TransitionRules,
        *,
        speech_wps_list: list[float] | None = None,
        video_out_label: str = "[v_trans]",
        audio_out_label: str = "[a_trans]",
    ) -> TransitionFilterResult:
        """Chain N normalized segment streams using concat (hard cuts) or synchronized xfade + audio crossfade (afade/adelay/amix)."""
        n_segs = len(video_labels)
        if n_segs == 0:
            raise ValueError("Cannot build transition chain for zero segments.")
        has_audio = bool(audio_labels and len(audio_labels) == n_segs)

        if n_segs == 1:
            parts = [f"{video_labels[0]}null{video_out_label}"]
            a_out = None
            if has_audio and audio_labels:
                parts.append(f"{audio_labels[0]}anull{audio_out_label}")
                a_out = audio_out_label
            return TransitionFilterResult(
                filter_parts=parts,
                video_output_label=video_out_label,
                audio_output_label=a_out,
                overlaps_sec=[],
                effective_transitions=["hard_cut"],
                total_duration_sec=round(max(0.1, durations_sec[0]), 3),
            )

        effective_types: list[str] = ["hard_cut"]
        raw_durs: list[float] = []
        for idx in range(1, n_segs):
            req = transition_types[idx] if idx < len(transition_types) else "hard_cut"
            wps = speech_wps_list[idx] if speech_wps_list and idx < len(speech_wps_list) else 0.0
            eff_t, dur_s = self.resolve_transition_type(req, rules, speech_wps=wps)
            effective_types.append(eff_t)
            raw_durs.append(dur_s)

        # Fast path: all hard cuts -> single concat
        if all(t == "hard_cut" or d < 0.05 for t, d in zip(effective_types[1:], raw_durs)):
            if has_audio and audio_labels:
                interleaved = "".join(f"{v}{a}" for v, a in zip(video_labels, audio_labels))
                parts = [f"{interleaved}concat=n={n_segs}:v=1:a=1{video_out_label}{audio_out_label}"]
                a_out: str | None = audio_out_label
            else:
                parts = [f"{''.join(video_labels)}concat=n={n_segs}:v=1:a=0{video_out_label}"]
                a_out = None
            return TransitionFilterResult(
                filter_parts=parts,
                video_output_label=video_out_label,
                audio_output_label=a_out,
                overlaps_sec=[0.0] * (n_segs - 1),
                effective_transitions=["hard_cut"] * n_segs,
                total_duration_sec=round(sum(max(0.1, d) for d in durations_sec), 3),
            )

        # Pairwise chaining so mixed hard_cut + xfade + audio crossfade stay frame-accurate
        parts = []
        overlaps: list[float] = []
        cur_v = video_labels[0]
        cur_a = audio_labels[0] if (has_audio and audio_labels) else None
        cum_dur = max(0.1, float(durations_sec[0]))

        for idx in range(1, n_segs):
            next_v = video_labels[idx]
            next_a = audio_labels[idx] if (has_audio and audio_labels) else None
            next_dur = max(0.1, float(durations_sec[idx]))
            t_style = effective_types[idx]
            req_overlap = raw_durs[idx - 1]

            is_last = idx == (n_segs - 1)
            out_v = video_out_label if is_last else f"[vt_{idx}]"
            out_a = (audio_out_label if is_last else f"[at_{idx}]") if has_audio else None

            max_safe_overlap = max(0.0, min(cum_dur, next_dur) * 0.30)
            overlap = min(req_overlap, max_safe_overlap) if t_style != "hard_cut" else 0.0

            if overlap >= 0.05:
                xfade_name = _XFADE_MAP.get(t_style, "fade")
                offset = max(0.01, cum_dur - overlap)
                parts.append(
                    f"{cur_v}{next_v}xfade=transition={xfade_name}:duration={overlap:.3f}:offset={offset:.3f}{out_v}"
                )
                if has_audio and cur_a and next_a and out_a:
                    # Equal-length audio crossfade built from afade + adelay + amix instead of
                    # `acrossfade`: on FFmpeg 6.x `acrossfade` emits an empty stream when both
                    # segments are trimmed from the same input out of chronological order
                    # (the normal case for a Hook pulled from later in the video).
                    delay_ms = max(0, int(round(offset * 1000.0)))
                    a_prev, a_next = f"[axf_{idx}a]", f"[axf_{idx}b]"
                    parts.append(f"{cur_a}afade=t=out:st={offset:.3f}:d={overlap:.3f}:curve=tri{a_prev}")
                    parts.append(
                        f"{next_a}afade=t=in:st=0:d={overlap:.3f}:curve=tri,"
                        f"adelay={delay_ms}:all=1{a_next}"
                    )
                    parts.append(
                        f"{a_prev}{a_next}amix=inputs=2:duration=longest:dropout_transition=0:normalize=0{out_a}"
                    )
                cum_dur = max(0.1, cum_dur + next_dur - overlap)
                overlaps.append(round(overlap, 3))
            else:
                effective_types[idx] = "hard_cut"
                if has_audio and cur_a and next_a and out_a:
                    parts.append(f"{cur_v}{cur_a}{next_v}{next_a}concat=n=2:v=1:a=1{out_v}{out_a}")
                else:
                    parts.append(f"{cur_v}{next_v}concat=n=2:v=1:a=0{out_v}")
                cum_dur = cum_dur + next_dur
                overlaps.append(0.0)

            cur_v = out_v
            cur_a = out_a

        return TransitionFilterResult(
            filter_parts=parts,
            video_output_label=video_out_label,
            audio_output_label=audio_out_label if has_audio else None,
            overlaps_sec=overlaps,
            effective_transitions=effective_types,
            total_duration_sec=round(cum_dur, 3),
        )
