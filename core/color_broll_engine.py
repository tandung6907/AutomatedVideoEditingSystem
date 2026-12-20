"""Color Grading & B-roll Overlay Engine (Day 6): FFmpeg eq/colorbalance/unsharp/lut3d and B-roll overlays."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from core.subtitle_engine import escape_ffmpeg_filter_path
from schemas.profile import ColorGradingRules

logger = logging.getLogger(__name__)

_VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm"}


@dataclass
class BrollFilterResult:
    """Resolved B-roll extra inputs and FFmpeg overlay filtergraph fragments."""

    extra_inputs: list[Path] = field(default_factory=list)
    filter_parts: list[str] = field(default_factory=list)
    output_label: str = "[v_broll]"
    applied_brolls: list[dict[str, Any]] = field(default_factory=list)


class ColorBrollEngine:
    """Builds FFmpeg color grading filters and timestamped B-roll video overlays."""

    def build_color_filter(
        self,
        rules: ColorGradingRules,
        *,
        assets_dir: Path | None = None,
    ) -> str:
        """Build FFmpeg video filter chain from ColorGradingRules."""
        brightness = max(-0.5, min(0.5, float(rules.brightness)))
        contrast = max(0.3, min(2.0, float(rules.contrast)))
        saturation = max(0.0, min(3.0, float(rules.saturation)))
        gamma = max(0.2, min(3.0, float(rules.gamma)))

        filters: list[str] = [
            f"eq=brightness={brightness:.3f}:contrast={contrast:.3f}:"
            f"saturation={saturation:.3f}:gamma={gamma:.3f}"
        ]

        temp = float(rules.temperature_shift)
        if abs(temp) >= 0.5:
            shift = max(-0.35, min(0.35, temp / 100.0))
            filters.append(f"colorbalance=rs={shift:.3f}:bs={-shift:.3f}")

        sharpen = max(0.0, min(1.5, float(rules.sharpen_amount)))
        if sharpen >= 0.05:
            filters.append(f"unsharp=5:5:{sharpen:.2f}:5:5:0.0")

        if rules.lut_file:
            lut_candidate = Path(str(rules.lut_file))
            if not lut_candidate.is_absolute() and assets_dir is not None:
                lut_candidate = assets_dir / lut_candidate
            if lut_candidate.is_file():
                escaped_lut = escape_ffmpeg_filter_path(lut_candidate)
                filters.append(f"lut3d=file='{escaped_lut}'")
            else:
                logger.warning("Configured LUT file not found (%s); skipping lut3d.", rules.lut_file)

        return ",".join(filters)

    def resolve_broll_clip(
        self,
        query: str,
        assets_dir: Path | None,
    ) -> Path | None:
        """Match a semantic broll_query against video files under assets/broll/."""
        if assets_dir is None or not query.strip():
            return None
        broll_dir = assets_dir / "broll"
        if not broll_dir.is_dir():
            return None

        candidates = [
            p
            for p in sorted(broll_dir.rglob("*"))
            if p.is_file() and not p.name.startswith(".") and p.suffix.lower() in _VIDEO_EXTENSIONS
        ]
        if not candidates:
            return None

        query_tokens = {
            tok for tok in re.split(r"[^a-zA-Z0-9\u00C0-\u024F\u1E00-\u1EFF]+", query.lower()) if tok
        }
        if not query_tokens:
            return candidates[0]

        scored: list[tuple[int, Path]] = []
        for cand in candidates:
            name_tokens = {
                tok
                for tok in re.split(r"[^a-zA-Z0-9\u00C0-\u024F\u1E00-\u1EFF]+", cand.stem.lower())
                if tok
            }
            overlap = len(query_tokens & name_tokens) * 3
            substr = sum(1 for qt in query_tokens if qt in cand.stem.lower())
            scored.append((overlap + substr, cand))

        scored.sort(key=lambda item: item[0], reverse=True)
        best_score, best_path = scored[0]
        return best_path if best_score > 0 else candidates[0]

    def build_broll_overlays(
        self,
        base_video_label: str,
        broll_placements: list[dict[str, Any]],
        *,
        target_w: int,
        target_h: int,
        fps: float = 30.0,
        start_input_idx: int = 1,
        output_label: str = "[v_broll]",
    ) -> BrollFilterResult:
        """Overlay B-roll video clips at target timestamps while keeping main voice audio intact."""
        valid = [
            p
            for p in (broll_placements or [])
            if p.get("path") is not None and Path(p["path"]).is_file() and float(p.get("duration_sec", 0)) >= 0.2
        ]
        if not valid:
            return BrollFilterResult(
                extra_inputs=[],
                filter_parts=[f"{base_video_label}null{output_label}"],
                output_label=output_label,
                applied_brolls=[],
            )

        extra_inputs: list[Path] = []
        parts: list[str] = []
        applied: list[dict[str, Any]] = []
        cur_v = base_video_label
        cur_idx = int(start_input_idx)
        safe_fps = max(15.0, min(60.0, float(fps or 30.0)))

        for i, item in enumerate(valid):
            clip_path = Path(item["path"])
            start_sec = max(0.0, float(item["start_sec"]))
            dur_sec = max(0.2, float(item["duration_sec"]))
            end_sec = start_sec + dur_sec

            extra_inputs.append(clip_path)
            br_label = f"[br_{i}]"
            is_last = i == len(valid) - 1
            next_v = output_label if is_last else f"[vb_{i}]"

            parts.append(
                f"[{cur_idx}:v]tpad=stop_mode=clone:stop_duration={dur_sec:.3f},"
                f"trim=start=0:end={dur_sec:.3f},setpts=PTS-STARTPTS+{start_sec:.3f}/TB,"
                f"scale={target_w}:{target_h}:force_original_aspect_ratio=increase,"
                f"crop={target_w}:{target_h},fps={safe_fps:.2f},format=yuv420p,setsar=1{br_label}"
            )
            parts.append(
                f"{cur_v}{br_label}overlay=x=0:y=0:enable='between(t,{start_sec:.3f},{end_sec:.3f})':eof_action=pass{next_v}"
            )
            applied.append(
                {
                    "path": str(clip_path),
                    "query": item.get("query", ""),
                    "start_sec": round(start_sec, 3),
                    "end_sec": round(end_sec, 3),
                }
            )
            cur_v = next_v
            cur_idx += 1

        return BrollFilterResult(
            extra_inputs=extra_inputs,
            filter_parts=parts,
            output_label=output_label,
            applied_brolls=applied,
        )
