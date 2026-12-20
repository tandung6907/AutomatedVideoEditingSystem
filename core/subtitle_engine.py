"""Subtitle Engine (Day 6): Word-level timeline remapping, line splitting, keyword highlight, and ASS generation."""

from __future__ import annotations

import logging
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from schemas.editing import EditingPlan
from schemas.profile import SubtitleRules

logger = logging.getLogger(__name__)

_FONT_EXTENSIONS = {".ttf", ".otf", ".ttc"}


@dataclass
class SubtitleCue:
    """Single formatted ASS subtitle cue with overflow diagnostics."""

    start_sec: float
    end_sec: float
    text: str
    words: list[dict[str, Any]] = field(default_factory=list)
    highlighted_words: list[str] = field(default_factory=list)
    overflow_risk: bool = False


def escape_ffmpeg_filter_path(path: Path) -> str:
    """Normalize and escape a filesystem path for FFmpeg filtergraph arguments (Windows-safe)."""
    posix_path = str(path.resolve()).replace("\\", "/")
    escaped = (
        posix_path.replace(":", r"\:")
        .replace("'", r"\'")
        .replace("[", r"\[")
        .replace("]", r"\]")
        .replace(",", r"\,")
        .replace(";", r"\;")
    )
    return escaped


def hex_to_ass_color(hex_color: str, alpha: int = 0) -> str:
    """Convert #RRGGBB (or #RGB) hex color to ASS &HAABBGGRR format."""
    cleaned = str(hex_color or "#FFFFFF").strip().lstrip("#")
    if len(cleaned) == 3:
        cleaned = "".join(ch * 2 for ch in cleaned)
    if len(cleaned) != 6 or not re.fullmatch(r"[0-9a-fA-F]{6}", cleaned):
        cleaned = "FFFFFF"
    r = cleaned[0:2].upper()
    g = cleaned[2:4].upper()
    b = cleaned[4:6].upper()
    a = max(0, min(255, int(alpha)))
    return f"&H{a:02X}{b}{g}{r}"


def format_ass_timestamp(seconds: float) -> str:
    """Format seconds into ASS timestamp H:MM:SS.cc."""
    clamped = max(0.0, float(seconds))
    total_cs = int(round(clamped * 100.0))
    cs = total_cs % 100
    total_sec = total_cs // 100
    sec = total_sec % 60
    total_min = total_sec // 60
    minutes = total_min % 60
    hours = total_min // 60
    return f"{hours}:{minutes:02d}:{sec:02d}.{cs:02d}"


def _escape_ass_text(text: str) -> str:
    """Escape ASS override braces inside spoken words."""
    return str(text).replace("{", "(").replace("}", ")").strip()


def _normalize_word_token(word: str) -> str:
    return re.sub(r"[^\w\u00C0-\u024F\u1E00-\u1EFF]+", "", word.lower())


class SubtitleEngine:
    """Generates styled ASS subtitles aligned to voice-over word timestamps."""

    def remap_words_to_plan(
        self,
        words: list[dict[str, Any] | Any],
        plan: EditingPlan,
        *,
        transition_overlaps: list[float] | None = None,
        offset_sec: float = 0.0,
    ) -> list[dict[str, Any]]:
        """Map source-video word timestamps onto the output timeline of `plan.segments`."""
        normalized_words: list[dict[str, Any]] = []
        for item in words or []:
            if hasattr(item, "model_dump"):
                d = item.model_dump()
            elif isinstance(item, dict):
                d = dict(item)
            else:
                continue
            token = str(d.get("word", "")).strip()
            if not token:
                continue
            s = float(d.get("start_sec", 0.0))
            e = float(d.get("end_sec", s + 0.1))
            if e > s:
                normalized_words.append({"word": token, "start_sec": s, "end_sec": e})

        overlaps = transition_overlaps or [0.0] * max(0, len(plan.segments) - 1)
        remapped: list[dict[str, Any]] = []
        cursor_out = 0.0

        for idx, seg in enumerate(plan.segments):
            if idx > 0 and (idx - 1) < len(overlaps):
                cursor_out = max(0.0, cursor_out - max(0.0, float(overlaps[idx - 1])))

            seg_s = float(seg.start_sec)
            seg_e = float(seg.end_sec)
            seg_dur = max(0.1, seg_e - seg_s)

            seg_words: list[dict[str, Any]] = []
            for w in normalized_words:
                mid = (w["start_sec"] + w["end_sec"]) / 2.0
                if seg_s - 0.06 <= mid <= seg_e + 0.06:
                    rel_s = max(0.0, w["start_sec"] - seg_s)
                    rel_e = min(seg_dur, max(rel_s + 0.06, w["end_sec"] - seg_s))
                    out_s = max(0.0, cursor_out + rel_s + offset_sec)
                    out_e = max(out_s + 0.06, cursor_out + rel_e + offset_sec)
                    seg_words.append(
                        {
                            "word": w["word"],
                            "start_sec": round(out_s, 3),
                            "end_sec": round(out_e, 3),
                            "segment_id": seg.segment_id,
                        }
                    )

            if not seg_words and seg.text_preview.strip():
                tokens = [t for t in seg.text_preview.strip().split() if t]
                if tokens:
                    step = seg_dur / len(tokens)
                    for t_idx, tok in enumerate(tokens):
                        out_s = max(0.0, cursor_out + t_idx * step + offset_sec)
                        out_e = max(out_s + 0.06, cursor_out + (t_idx + 1) * step + offset_sec)
                        seg_words.append(
                            {
                                "word": tok,
                                "start_sec": round(out_s, 3),
                                "end_sec": round(out_e, 3),
                                "segment_id": seg.segment_id,
                            }
                        )

            remapped.extend(seg_words)
            cursor_out += seg_dur

        remapped.sort(key=lambda w: (w["start_sec"], w["end_sec"]))
        return remapped

    def group_words_into_cues(
        self,
        word_timestamps: list[dict[str, Any] | Any],
        rules: SubtitleRules,
        *,
        highlight_keywords: list[str] | None = None,
        max_words_override: int | None = None,
        offset_sec: float = 0.0,
    ) -> list[SubtitleCue]:
        """Split word timestamps into readable multi-line ASS cues with keyword detection."""
        normalized: list[dict[str, Any]] = []
        for item in word_timestamps or []:
            if hasattr(item, "model_dump"):
                d = item.model_dump()
            elif isinstance(item, dict):
                d = dict(item)
            else:
                continue
            word = _escape_ass_text(str(d.get("word", "")))
            if not word:
                continue
            s = max(0.0, float(d.get("start_sec", 0.0)) + offset_sec)
            e = max(s + 0.08, float(d.get("end_sec", s + 0.25)) + offset_sec)
            normalized.append({"word": word, "start_sec": s, "end_sec": e})

        if not normalized:
            return []

        normalized.sort(key=lambda w: (w["start_sec"], w["end_sec"]))
        max_per_line = max(1, int(max_words_override or rules.max_words_per_line or 4))
        max_lines = max(1, int(rules.max_lines or 2))
        max_per_cue = max_per_line * max_lines

        kw_set = {_normalize_word_token(k) for k in (highlight_keywords or []) if _normalize_word_token(k)}

        groups: list[list[dict[str, Any]]] = []
        current: list[dict[str, Any]] = []
        for w in normalized:
            if current:
                gap = w["start_sec"] - current[-1]["end_sec"]
                prev_word = current[-1]["word"]
                ends_sentence = prev_word.endswith((".", "!", "?", "…"))
                if len(current) >= max_per_cue or gap > 0.65 or (ends_sentence and len(current) >= 2):
                    groups.append(current)
                    current = []
            current.append(w)
        if current:
            groups.append(current)

        cues: list[SubtitleCue] = []
        prev_end = 0.0
        for grp in groups:
            start_sec = max(prev_end, float(grp[0]["start_sec"]))
            end_sec = max(start_sec + 0.12, float(grp[-1]["end_sec"]))
            prev_end = end_sec

            lines: list[list[str]] = []
            for idx in range(0, len(grp), max_per_line):
                chunk = [item["word"] for item in grp[idx : idx + max_per_line]]
                lines.append(chunk)
            lines = lines[:max_lines]

            formatted_text = r"\N".join(" ".join(line) for line in lines)
            matched_kw: list[str] = []
            for item in grp:
                norm_tok = _normalize_word_token(item["word"])
                if norm_tok and norm_tok in kw_set:
                    matched_kw.append(item["word"])

            longest_line_chars = max((len(" ".join(line)) for line in lines), default=0)
            overflow = longest_line_chars > max(28, max_per_line * 10)
            cues.append(
                SubtitleCue(
                    start_sec=round(start_sec, 3),
                    end_sec=round(end_sec, 3),
                    text=formatted_text,
                    words=grp,
                    highlighted_words=matched_kw,
                    overflow_risk=overflow,
                )
            )
        return cues

    def _format_dialogue_text(
        self,
        cue: SubtitleCue,
        rules: SubtitleRules,
        kw_set: set[str],
    ) -> str:
        primary_ass = hex_to_ass_color(rules.primary_color)
        highlight_ass = hex_to_ass_color(rules.highlight_color)
        max_per_line = max(1, int(rules.max_words_per_line or 4))
        anim = (rules.animation or "").strip().lower()

        lines: list[str] = []
        words = cue.words
        for line_idx in range(0, len(words), max_per_line):
            chunk = words[line_idx : line_idx + max_per_line]
            rendered_tokens: list[str] = []
            for item in chunk:
                tok = item["word"]
                norm_tok = _normalize_word_token(tok)
                is_kw = bool(rules.highlight_keywords and norm_tok and norm_tok in kw_set)
                dur_cs = max(8, int(round((float(item["end_sec"]) - float(item["start_sec"])) * 100.0)))

                if anim == "karaoke":
                    prefix = rf"{{\k{dur_cs}}}"
                else:
                    prefix = ""

                if is_kw:
                    rendered_tokens.append(f"{prefix}{{\\c{highlight_ass}}}{tok}{{\\c{primary_ass}}}")
                else:
                    rendered_tokens.append(f"{prefix}{tok}")
            lines.append(" ".join(rendered_tokens))

        body = r"\N".join(lines[: max(1, int(rules.max_lines or 2))])
        if anim == "pop_in_word_highlight":
            return rf"{{\fscx88\fscy88\t(0,90,\fscx104\fscy104)\t(90,170,\fscx100\fscy100)}}{body}"
        if anim == "fade":
            return rf"{{\fad(120,120)}}{body}"
        return body

    def generate_ass(
        self,
        word_timestamps: list[dict[str, Any]],
        rules: SubtitleRules,
        output_ass_path: Path,
        highlight_keywords: list[str] | None = None,
        *,
        target_width: int = 1080,
        target_height: int = 1920,
        font_scale: float = 1.0,
        max_words_override: int | None = None,
        offset_sec: float = 0.0,
    ) -> Path:
        """Generate a styled ASS subtitle file matching the profile rules atomically."""
        dest = Path(output_ass_path)
        dest.parent.mkdir(parents=True, exist_ok=True)

        w = max(320, int(target_width))
        h = max(240, int(target_height))
        scaled_font = max(16, int(round(rules.font_size_px_1080w * (w / 1080.0) * max(0.5, font_scale))))
        outline_px = max(1, int(round(rules.outline_width_px * (w / 1080.0))))

        pos = (rules.position or "lower_center_safe").strip().lower()
        if pos == "top":
            alignment = 8
            margin_v = max(24, int(round(h * 0.10)))
        elif pos == "middle":
            alignment = 5
            margin_v = 20
        else:
            alignment = 2
            margin_v = max(36, int(round(h * max(0.05, min(0.40, float(rules.margin_bottom_ratio))))))
        margin_lr = max(32, int(round(w * 0.06)))

        border_style = 3 if rules.background_box else 1
        primary_ass = hex_to_ass_color(rules.primary_color)
        secondary_ass = hex_to_ass_color(rules.highlight_color)
        outline_ass = hex_to_ass_color(rules.outline_color)
        back_ass = "&H80000000" if rules.background_box else "&H64000000"

        effective_rules = rules
        if max_words_override is not None and max_words_override > 0:
            effective_rules = rules.model_copy(update={"max_words_per_line": int(max_words_override)})

        cues = self.group_words_into_cues(
            word_timestamps,
            effective_rules,
            highlight_keywords=highlight_keywords,
            max_words_override=max_words_override,
            offset_sec=offset_sec,
        )
        kw_set = {_normalize_word_token(k) for k in (highlight_keywords or []) if _normalize_word_token(k)}

        header = [
            "[Script Info]",
            "Title: VideoAI Studio Auto Subtitles",
            "ScriptType: v4.00+",
            f"PlayResX: {w}",
            f"PlayResY: {h}",
            "ScaledBorderAndShadow: yes",
            "WrapStyle: 2",
            "",
            "[V4+ Styles]",
            (
                "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
                "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
                "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
                "Alignment, MarginL, MarginR, MarginV, Encoding"
            ),
            (
                f"Style: Default,{effective_rules.font_family},{scaled_font},"
                f"{primary_ass},{secondary_ass},{outline_ass},{back_ass},"
                f"-1,0,0,0,100,100,0,0,{border_style},{outline_px},1,"
                f"{alignment},{margin_lr},{margin_lr},{margin_v},1"
            ),
            "",
            "[Events]",
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        ]

        events: list[str] = []
        for cue in cues:
            s_str = format_ass_timestamp(cue.start_sec)
            e_str = format_ass_timestamp(cue.end_sec)
            text_payload = self._format_dialogue_text(cue, effective_rules, kw_set)
            events.append(f"Dialogue: 0,{s_str},{e_str},Default,,0,0,0,,{text_payload}")

        ass_content = "\n".join(header + events) + "\n"
        tmp_path = dest.with_name(f".{dest.name}.tmp")
        tmp_path.write_text(ass_content, encoding="utf-8")
        os.replace(tmp_path, dest)
        logger.info("Generated ASS subtitles at %s (%d cues)", dest, len(events))
        return dest

    def build_ffmpeg_subtitle_filter(
        self,
        ass_path: Path,
        fonts_dir: Path | None = None,
    ) -> str:
        """Build Windows/macOS-safe FFmpeg `ass` burn-in filter string."""
        escaped_ass = escape_ffmpeg_filter_path(ass_path)
        filter_str = f"ass=filename='{escaped_ass}'"
        if fonts_dir is not None and fonts_dir.is_dir():
            has_fonts = any(
                p.is_file() and p.suffix.lower() in _FONT_EXTENSIONS for p in fonts_dir.rglob("*")
            )
            if has_fonts:
                escaped_fonts = escape_ffmpeg_filter_path(fonts_dir)
                filter_str += f":fontsdir='{escaped_fonts}'"
        return filter_str
