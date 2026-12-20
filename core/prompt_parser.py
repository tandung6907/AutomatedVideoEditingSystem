"""Local smart Vietnamese/English prompt parser for zero-dependency AI video editing & auto-render."""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path
from typing import Any


def _strip_accents(text: str) -> str:
    """Return lowercased ASCII-folded text for accent-insensitive Vietnamese keyword matching."""
    nfd = unicodedata.normalize("NFD", text.lower().replace("đ", "d").replace("Đ", "d"))
    return "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")


def _parse_time_token(token: str) -> float | None:
    """Parse `HH:MM:SS`, `MM:SS`, `12.5s`, `12 giây`, or bare numeric seconds into float seconds."""
    cleaned = token.strip().lower()
    if not cleaned:
        return None

    hms = re.fullmatch(r"(\d+):(\d{1,2})(?::(\d{1,2}(?:\.\d+)?))?", cleaned)
    if hms:
        first = int(hms.group(1))
        second = int(hms.group(2))
        third = hms.group(3)
        if third is not None:
            return first * 3600.0 + second * 60.0 + float(third)
        return first * 60.0 + float(second)

    sec_match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(?:s|sec|secs|giay|giây)?", cleaned)
    if sec_match:
        return float(sec_match.group(1))
    return None


def _pick_bgm_track(prompt_folded: str, available_bgm: list[str] | tuple[str, ...]) -> str | None:
    """Choose the best matching BGM filename from `assets/bgm/`."""
    tracks = [str(t) for t in available_bgm if str(t).strip()]
    if not tracks:
        return None
    for track in tracks:
        stem_folded = _strip_accents(Path(track).stem).replace("_", " ").replace("-", " ")
        tokens = [tok for tok in stem_folded.split() if len(tok) >= 3]
        if any(tok in prompt_folded for tok in tokens):
            return track
    return tracks[0]


def _detect_aspect_ratio(prompt_folded: str) -> tuple[str | None, str]:
    """Detect explicit aspect ratio/preset and resize mode (`crop` or `pad`) from prompt."""
    mode = "pad" if any(k in prompt_folded for k in ("vien den", "pad", "khong cat", "letterbox")) else "crop"
    if "9:16" in prompt_folded or "9x16" in prompt_folded or any(
        k in prompt_folded for k in ("khung doc", "video doc", "sang doc", "chuyen doc", "tiktok", "shorts", "reels")
    ):
        return "9:16", mode
    if "16:9" in prompt_folded or "16x9" in prompt_folded or any(
        k in prompt_folded for k in ("khung ngang", "video ngang", "sang ngang", "chuyen ngang", "youtube")
    ):
        return "16:9", mode
    if "1:1" in prompt_folded or "1x1" in prompt_folded or any(k in prompt_folded for k in ("khung vuong", "hinh vuong", "vuong")):
        return "1:1", mode
    if "4:5" in prompt_folded or "4x5" in prompt_folded or "instagram" in prompt_folded:
        return "4:5", mode
    if "720p" in prompt_folded:
        return "720p", mode
    if "1080p" in prompt_folded:
        return "1080p", mode
    return None, mode


def _detect_cut_params(prompt_folded: str, duration_sec: float) -> dict[str, Any] | None:
    """Detect cut range or drop-start / drop-end instructions."""
    time_pat = r"(\d+:\d{1,2}(?::\d{1,2}(?:\.\d+)?)?|\d+(?:\.\d+)?\s*(?:s|sec|giay)?)"

    range_match = re.search(
        rf"(?:cat|lay|giu|cut|tu)\s*(?:doan\s*)?(?:tu\s*)?{time_pat}\s*(?:den|toi|-|->|to)\s*{time_pat}",
        prompt_folded,
    )
    if range_match:
        start_val = _parse_time_token(range_match.group(1))
        end_val = _parse_time_token(range_match.group(2))
        if start_val is not None and end_val is not None and end_val > start_val:
            if duration_sec > 0.5:
                if start_val >= duration_sec:
                    return None
                end_val = min(end_val, duration_sec)
                if end_val <= start_val:
                    return None
            return {"start": round(start_val, 2), "end": round(end_val, 2)}

    drop_start = re.search(
        rf"(?:cat\s*bo|bo\s*qua|bo)\s*{time_pat}\s*(?:dau|mo\s*dau)",
        prompt_folded,
    )
    if drop_start:
        sec = _parse_time_token(drop_start.group(1))
        if sec is not None and sec > 0 and (duration_sec <= 0.5 or sec < duration_sec - 0.1):
            return {"start": round(sec, 2), "end": None}

    drop_end = re.search(
        rf"(?:cat\s*bo|bo\s*qua|bo)\s*{time_pat}\s*(?:cuoi|ket\s*thuc)",
        prompt_folded,
    )
    if drop_end:
        sec = _parse_time_token(drop_end.group(1))
        if sec is not None and sec > 0 and duration_sec > 0.5:
            return {"start": 0.0, "end": round(max(0.5, duration_sec - sec), 2)}

    keep_start = re.search(
        rf"(?:cat|lay|giu)\s*{time_pat}\s*(?:dau|dau\s*tien)",
        prompt_folded,
    )
    if keep_start:
        sec = _parse_time_token(keep_start.group(1))
        if sec is not None and sec > 0:
            return {"start": 0.0, "end": round(sec, 2)}

    return None


def _detect_speed_params(prompt_folded: str) -> dict[str, Any] | None:
    """Detect playback speed adjustment.

    Bare words like 'nhanh'/'chậm' are too common in Vietnamese (vd. 'làm nhanh')
    so they only count when paired with speed-specific phrasing.
    """
    x_match = re.search(r"\b(\d+(?:\.\d+)?)\s*x\b", prompt_folded)
    if x_match:
        factor = max(0.25, min(4.0, float(x_match.group(1))))
        if abs(factor - 1.0) > 0.01:
            return {"factor": round(factor, 2)}

    has_speed_intent = any(
        k in prompt_folded
        for k in (
            "toc do",
            "speed",
            "tang toc",
            "giam toc",
            "tua nhanh",
            "tua cham",
            "slow motion",
            "slow-mo",
            "cham lai",
        )
    )
    if has_speed_intent:
        if any(k in prompt_folded for k in ("cham", "slow", "giam toc")):
            return {"factor": 0.75}
        return {"factor": 1.25}
    return None


def _detect_text_params(raw_prompt: str, prompt_folded: str) -> dict[str, Any] | None:
    """Detect overlay text content, position, size, and color."""
    text_val: str | None = None
    quote_match = re.search(r"""["'“]([^"'”]{1,120})["'”]""", raw_prompt)
    if quote_match:
        text_val = quote_match.group(1).strip()
    else:
        raw_kw = re.search(
            r"(?:chèn\s*chữ|chen\s*chu|thêm\s*chữ|them\s*chu|ghi\s*chữ|ghi\s*chu|tiêu\s*đề|tieu\s*de|add\s*text|overlay\s*text)\s+(.+)$",
            raw_prompt,
            flags=re.IGNORECASE,
        )
        if raw_kw:
            tail = raw_kw.group(1).strip()
            tail = re.split(
                r"\s*(?:,|(?:ở|o)\s*(?:trên|tren|giữa|giua|dưới|duoi)|(?:bên|ben|phía|phia)\s*(?:trên|tren|dưới|duoi)|(?:màu|mau)\s+|(?:cỡ\s*chữ|co\s*chu)\s*|font\s+)\s*",
                tail,
                maxsplit=1,
                flags=re.IGNORECASE,
            )[0].strip(" .,:;")
            if tail:
                text_val = tail

    if not text_val:
        return None

    position = "bottom"
    if any(k in prompt_folded for k in ("o tren", "ben tren", "phia tren", "top")):
        position = "top"
    elif any(k in prompt_folded for k in ("o giua", "chinh giua", "center")):
        position = "center"

    color = "white"
    if any(k in prompt_folded for k in ("mau vang", "chu vang", "yellow")):
        color = "yellow"
    elif any(k in prompt_folded for k in ("mau do", "chu do", "red")):
        color = "red"
    elif any(k in prompt_folded for k in ("mau den", "chu den", "black")):
        color = "black"
    elif any(k in prompt_folded for k in ("xanh", "cyan")):
        color = "cyan"

    size = 44
    size_match = re.search(r"(?:co chu|size)\s*(\d{2,3})", prompt_folded)
    if size_match:
        size = max(16, min(120, int(size_match.group(1))))

    return {
        "text": text_val,
        "position": position,
        "size": size,
        "color": color,
    }


def _detect_music_params(
    prompt_folded: str, available_bgm: list[str] | tuple[str, ...]
) -> tuple[dict[str, Any] | None, str | None]:
    """Detect background music request and resolve track from `assets/bgm/`."""
    wants_music = any(
        k in prompt_folded
        for k in ("nhac nen", "bgm", "them nhac", "long nhac", "ghep nhac", "background music")
    )
    if not wants_music:
        return None, None

    track = _pick_bgm_track(prompt_folded, available_bgm)
    if not track:
        return None, "Thư mục assets/bgm/ chưa có file nhạc nền nên đã bỏ qua bước chèn nhạc."

    volume = 0.2
    vol_pct = re.search(r"(?:am luong|volume|nho|muc)\s*(\d{1,3})\s*%", prompt_folded)
    if vol_pct:
        volume = max(0.05, min(1.0, int(vol_pct.group(1)) / 100.0))
    else:
        vol_flt = re.search(r"(?:am luong|volume)\s*(0?\.\d+|1(?:\.0)?)", prompt_folded)
        if vol_flt:
            volume = max(0.05, min(1.0, float(vol_flt.group(1))))

    return {"audio": track, "volume": round(volume, 2)}, None


def _detect_subtitle_steps(prompt_folded: str) -> list[dict[str, Any]]:
    """Detect transcribe / burn-subtitle intents."""
    wants_sub = any(
        k in prompt_folded
        for k in ("phu de", "vietsub", "caption", "chep loi", "subtitle", "subtitles", "srt")
    )
    if not wants_sub:
        return []

    lang = "en" if any(k in prompt_folded for k in ("tieng anh", "english")) else "vi"
    steps: list[dict[str, Any]] = [
        {"operation": "transcribe", "params": {"lang": lang, "model": "small"}}
    ]

    only_transcribe = (
        any(k in prompt_folded for k in ("chep loi", "xuat srt", "tao srt", "file srt"))
        and not any(k in prompt_folded for k in ("gan", "chen", "them", "vao video", "vietsub", "burn"))
    )
    if not only_transcribe:
        steps.append({"operation": "subtitles", "params": {"srt": "__PREV_SRT__", "size": 22}})
    return steps


def parse_prompt_locally(
    prompt: str,
    video_info: dict[str, Any],
    *,
    available_bgm: list[str] | tuple[str, ...] = (),
    target_aspect_ratio: str = "9:16",
    default_profile: str = "sample_viral_tiktok",
) -> dict[str, Any]:
    """Translate any Vietnamese/English prompt into executable edit steps or full style pipeline.

    Guarantees a concrete, actionable render plan (`execute` or `style_pipeline`) without
    requiring an external Claude API key or `claude auth login`.
    """
    raw = (prompt or "").strip()
    folded = _strip_accents(raw)
    duration_sec = float(video_info.get("duration_sec") or 0.0)
    assumptions: list[str] = []

    steps: list[dict[str, Any]] = []

    cut_params = _detect_cut_params(folded, duration_sec)
    if cut_params:
        steps.append({"operation": "cut", "params": cut_params})

    if any(
        k in folded
        for k in ("im lang", "khoang lang", "cat gon", "bo doan trong", "remove silence", "silence")
    ):
        steps.append(
            {
                "operation": "remove-silence",
                "params": {"noise": -30.0, "min_silence": 0.6, "pad": 0.15},
            }
        )

    speed_params = _detect_speed_params(folded)
    if speed_params:
        steps.append({"operation": "speed", "params": speed_params})

    detected_ratio, resize_mode = _detect_aspect_ratio(folded)
    text_params = _detect_text_params(raw, folded)
    music_params, music_note = _detect_music_params(folded, available_bgm)
    if music_note:
        assumptions.append(music_note)

    sub_steps = _detect_subtitle_steps(folded)

    folded_no_bgm = folded.replace("nhac nen", "")
    wants_compress = bool(
        re.search(r"\b(?:nen|compress|crf)\b", folded_no_bgm)
        or any(k in folded_no_bgm for k in ("giam dung luong", "nhe hon"))
    )
    crf_match = re.search(r"\bcrf\s*(\d{2})\b", folded)
    compress_crf = max(18, min(38, int(crf_match.group(1)))) if crf_match else 28

    wants_extract_audio = (
        any(
            k in folded
            for k in ("tach am thanh", "tach nhac", "xuat mp3", "tach tieng", "extract audio", "lay mp3")
        )
        and music_params is None
    )

    wants_style_pipeline = any(
        k in folded
        for k in (
            "dung tu dong",
            "edit tu dong",
            "theo phong cach",
            "phong cach",
            "viral",
            "chinh mau",
            "color grading",
            "hook",
            "lam dep hon",
            "hap dan hon",
            "chuyen canh",
            "tu dung",
            "podcast",
        )
    )

    has_explicit_quick_ops = bool(
        steps or text_params or music_params or sub_steps or wants_compress or wants_extract_audio
    )

    # Full AI Style Pipeline when user asks for auto/creative/style editing without conflicting quick-only ops
    if (wants_style_pipeline and not has_explicit_quick_ops) or (
        not has_explicit_quick_ops and detected_ratio is None
    ):
        chosen_profile = default_profile or "sample_viral_tiktok"
        if "podcast" in folded:
            chosen_profile = "podcast_clip"
        elif "youtube" in folded:
            chosen_profile = "youtube_longform"
        elif "tiktok" in folded or "viral" in folded or "shorts" in folded:
            chosen_profile = "sample_viral_tiktok"

        chosen_ratio = detected_ratio if detected_ratio in ("9:16", "16:9", "1:1") else target_aspect_ratio
        if chosen_ratio not in ("9:16", "16:9", "1:1"):
            chosen_ratio = "9:16"

        assumptions.append(f"Áp dụng quy trình dựng tự động theo mẫu '{chosen_profile}' ({chosen_ratio}).")
        return {
            "mode": "style_pipeline",
            "reply": (
                f"Tự động phân tích & dựng video hoàn chỉnh theo phong cách '{chosen_profile}' "
                f"({chosen_ratio}) kèm phụ đề, cân bằng âm thanh và chuyển cảnh."
            ),
            "assumptions": assumptions,
            "steps": [
                {
                    "operation": "style_pipeline",
                    "params": {
                        "profile_name": chosen_profile,
                        "target_aspect_ratio": chosen_ratio,
                    },
                }
            ],
            "style_config": {
                "profile_name": chosen_profile,
                "target_aspect_ratio": chosen_ratio,
                "preview": False,
            },
        }

    # Assemble ordered quick-edit FFmpeg steps
    if detected_ratio:
        steps.append({"operation": "resize", "params": {"preset": detected_ratio, "mode": resize_mode}})

    if text_params:
        steps.append({"operation": "text", "params": text_params})

    if music_params:
        steps.append({"operation": "music", "params": music_params})

    if sub_steps:
        steps.extend(sub_steps)

    if wants_compress:
        steps.append({"operation": "compress", "params": {"crf": compress_crf}})

    if wants_extract_audio:
        steps.append({"operation": "audio", "params": {}})

    summary_ops = ", ".join(s["operation"] for s in steps)
    return {
        "mode": "execute",
        "reply": f"Đã phân tích yêu cầu và thực thi {len(steps)} bước: {summary_ops}.",
        "assumptions": assumptions,
        "steps": steps,
    }
