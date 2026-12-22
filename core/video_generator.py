"""Prompt-to-Video Storyboard Builder & Motion-Graphics FFmpeg Generator."""

from __future__ import annotations

import logging
import re
import shutil
import subprocess
import tempfile
import unicodedata
import uuid
from pathlib import Path
from typing import Any

from config.settings import Settings, get_settings
from core.ai_media_providers import (
    _orientation_for_ratio,
    enhance_storyboard_with_gemini,
    fetch_hf_flux_image,
    fetch_pexels_video,
    fetch_pixabay_video,
    fetch_pollinations_image,
    fetch_veo_video,
    synthesize_edge_tts,
    translate_topic_to_visual_en,
)
from core.media_tools import resolve_ffmpeg_bin
from schemas.editing import EditingPlan, TimelineSegment

logger = logging.getLogger(__name__)

_RES_FULL: dict[str, tuple[int, int]] = {
    "9:16": (1080, 1920),
    "16:9": (1920, 1080),
    "1:1": (1080, 1080),
    "4:5": (1080, 1350),
}
_RES_PREVIEW: dict[str, tuple[int, int]] = {
    "9:16": (540, 960),
    "16:9": (960, 540),
    "1:1": (720, 720),
    "4:5": (540, 675),
}

_PALETTES: dict[str, dict[str, Any]] = {
    "warm": {
        "bg_top": (48, 22, 18),
        "bg_bottom": (146, 74, 42),
        "orb_a": (251, 146, 60, 72),
        "orb_b": (244, 114, 182, 52),
        "accent": (251, 191, 36),
        "accent_hex": "0xFBBF24",
        "pill_bg": (251, 191, 36),
        "pill_text": (38, 20, 12),
        "card_bg": (28, 16, 14, 170),
        "text_main": (255, 250, 245),
        "text_sub": (245, 228, 214),
    },
    "tech": {
        "bg_top": (13, 19, 38),
        "bg_bottom": (37, 52, 112),
        "orb_a": (56, 189, 248, 70),
        "orb_b": (129, 140, 248, 60),
        "accent": (56, 189, 248),
        "accent_hex": "0x38BDF8",
        "pill_bg": (56, 189, 248),
        "pill_text": (10, 18, 36),
        "card_bg": (15, 23, 48, 175),
        "text_main": (248, 250, 252),
        "text_sub": (203, 213, 225),
    },
    "nature": {
        "bg_top": (12, 42, 34),
        "bg_bottom": (32, 102, 82),
        "orb_a": (74, 222, 128, 65),
        "orb_b": (45, 212, 191, 55),
        "accent": (74, 222, 128),
        "accent_hex": "0x4ADE80",
        "pill_bg": (74, 222, 128),
        "pill_text": (12, 36, 28),
        "card_bg": (12, 36, 30, 172),
        "text_main": (245, 253, 249),
        "text_sub": (209, 240, 226),
    },
    "viral": {
        "bg_top": (22, 16, 46),
        "bg_bottom": (88, 56, 168),
        "orb_a": (167, 139, 250, 75),
        "orb_b": (244, 114, 182, 58),
        "accent": (250, 204, 21),
        "accent_hex": "0xFACC15",
        "pill_bg": (250, 204, 21),
        "pill_text": (24, 16, 44),
        "card_bg": (22, 18, 46, 175),
        "text_main": (255, 255, 255),
        "text_sub": (232, 226, 252),
    },
}


class VideoGeneratorError(RuntimeError):
    """Raised when prompt-to-video generation fails."""


def _fold_text(text: str) -> str:
    nfd = unicodedata.normalize("NFD", text.lower().replace("đ", "d").replace("Đ", "d"))
    return "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")


def is_create_new_video_prompt(prompt: str) -> bool:
    """Return True when the user explicitly asks to create/generate a brand-new video from scratch."""
    folded = _fold_text((prompt or "").strip())
    if not folded:
        return False

    explicit_create_phrases = (
        "tao video",
        "tao 1 video",
        "tao mot video",
        "tao clip",
        "tao 1 clip",
        "tao mot clip",
        "sinh video",
        "lam video moi",
        "tao video moi",
        "dung video moi",
        "generate video",
        "generate a video",
        "create video",
        "create a video",
        "make a video",
    )
    return any(p in folded for p in explicit_create_phrases)


def _detect_ratio_and_duration(folded: str, default_ratio: str) -> tuple[str, float]:
    ratio = default_ratio if default_ratio in _RES_FULL else "9:16"
    if "16:9" in folded or "16x9" in folded or any(k in folded for k in ("khung ngang", "video ngang", "youtube")):
        ratio = "16:9"
    elif "1:1" in folded or "1x1" in folded or "vuong" in folded:
        ratio = "1:1"
    elif "4:5" in folded or "4x5" in folded or "instagram" in folded:
        ratio = "4:5"
    elif "9:16" in folded or "9x16" in folded or any(k in folded for k in ("khung doc", "video doc", "tiktok", "shorts", "reels")):
        ratio = "9:16"

    duration_sec = 12.0
    dur_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:giay|s|sec|secs)\b", folded)
    if dur_match:
        duration_sec = max(4.0, min(60.0, float(dur_match.group(1))))
    return ratio, duration_sec


def _detect_theme(folded: str) -> str:
    if any(
        k in folded
        for k in ("ca phe", "coffee", "am thuc", "do an", "du lich", "da lat", "hoang hon", "am ap", "sunset", "food", "travel", "quan ")
    ):
        return "warm"
    if any(
        k in folded
        for k in ("lap trinh", "cong nghe", "code", "phan mem", "tai chinh", "kinh doanh", "tu dong", "tech", "coding", " ai ")
    ):
        return "tech"
    if any(
        k in folded
        for k in ("thien nhien", "suc khoe", "nhe nhang", "podcast", "xanh", "yoga", "calm", "nature", "thu gian")
    ):
        return "nature"
    return "viral"


def _extract_topic_title(raw_prompt: str) -> str:
    text = (raw_prompt or "").strip()
    if not text:
        return "Video AI Framemint"

    # Match leading command verbs accent-insensitively, then slice the original accented string
    folded = _fold_text(text)
    lead_pat = re.compile(
        r"^(?:hay|giup toi|lam on|vui long)?\s*"
        r"(?:tao|sinh|lam|dung|edit|create|generate|make)\s*"
        r"(?:giup toi|cho toi)?\s*"
        r"(?:1|mot|a|an)?\s*"
        r"(?:video|clip)?\s*"
        r"(?:moi|ngan|tiktok|youtube|shorts|reels)?\s*"
        r"(?:ve|gioi thieu|chu de|about)?\s*[:,]?\s*"
    )
    m = lead_pat.match(folded)
    cleaned = text[m.end():].strip() if m and m.end() < len(text) else text

    # Also drop a repeated leading "gioi thieu" / "ve" if present after "tao video 12 giay"
    folded_c = _fold_text(cleaned)
    m2 = re.match(r"^(?:gioi thieu|ve|chu de|review)\s+", folded_c)
    if m2 and m2.end() < len(cleaned):
        cleaned = cleaned[m2.end():].strip()

    cleaned = re.sub(r"\b\d+(?:\.\d+)?\s*(?:giây|giay|s|sec|secs)\b", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\b(?:9:16|16:9|1:1|4:5|9x16|16x9)\b", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r",?\s*(?:tông màu|tong mau|phong cách|phong cach)\s+[^,;]+", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .,:;-")
    if len(cleaned) < 3:
        return "Video AI Framemint"
    if len(cleaned) > 72:
        cleaned = cleaned[:69].rstrip() + "..."
    return cleaned[0].upper() + cleaned[1:]


def _split_explicit_points(raw_prompt: str) -> list[str]:
    # Numbered items: "1. ... 2. ... 3. ..." or "cảnh 1: ... cảnh 2: ..."
    numbered = re.findall(
        r"(?:cảnh\s*\d+[:.)]|scene\s*\d+[:.)]|\b\d+[.)])\s*([^;\n]+?)(?=(?:\s*(?:cảnh\s*\d+[:.)]|scene\s*\d+[:.)]|\b\d+[.)]|$)))",
        raw_prompt,
        flags=re.IGNORECASE,
    )
    pts = [p.strip(" .,:;-") for p in numbered if len(p.strip()) >= 3]
    if len(pts) >= 2:
        return pts[:4]

    if ";" in raw_prompt:
        semi_pts = [p.strip(" .,:;-") for p in raw_prompt.split(";") if len(p.strip()) >= 4]
        if len(semi_pts) >= 2:
            return semi_pts[:4]
    return []


def build_storyboard_from_prompt(
    prompt: str,
    *,
    target_aspect_ratio: str = "9:16",
    default_profile: str = "sample_viral_tiktok",
) -> dict[str, Any]:
    """Convert any natural Vietnamese/English prompt into a structured Hook–Main–Ending storyboard."""
    raw = (prompt or "").strip()
    folded = _fold_text(raw)
    ratio, total_dur = _detect_ratio_and_duration(folded, target_aspect_ratio)
    theme = _detect_theme(folded)
    title = _extract_topic_title(raw)

    explicit_points = _split_explicit_points(raw)
    n_tips_match = re.search(r"\b([2-4])\s*(?:meo|bi quyet|buoc|ly do|cach|tips|steps|reasons)\b", folded)

    scenes_raw: list[dict[str, Any]] = []
    if explicit_points:
        scenes_raw.append(
            {
                "role": "hook",
                "badge": "HOOK",
                "headline": title,
                "subtext": "Khám phá ngay những điểm nổi bật nhất hôm nay",
                "transition": "fade",
            }
        )
        for i, pt in enumerate(explicit_points, 1):
            scenes_raw.append(
                {
                    "role": "main",
                    "badge": f"PHẦN {i}",
                    "headline": pt[0].upper() + pt[1:],
                    "subtext": f"Điểm nhấn #{i} trong '{title}'",
                    "transition": "smoothleft" if i % 2 == 1 else "slideup",
                }
            )
        scenes_raw.append(
            {
                "role": "ending",
                "badge": "KẾT THÚC",
                "headline": "Lưu lại & Theo dõi ngay!",
                "subtext": f"Tạo tự động bằng Framemint AI · {ratio}",
                "transition": "fade",
            }
        )
    elif n_tips_match:
        count = int(n_tips_match.group(1))
        scenes_raw.append(
            {
                "role": "hook",
                "badge": "HOOK",
                "headline": title,
                "subtext": f"Đừng bỏ lỡ {count} bí quyết quan trọng ngay sau đây",
                "transition": "fade",
            }
        )
        for i in range(1, count + 1):
            scenes_raw.append(
                {
                    "role": "main",
                    "badge": f"MẸO #{i}",
                    "headline": f"Bước {i}: Tập trung vào trọng tâm",
                    "subtext": f"Áp dụng hiệu quả cho {title.lower()}",
                    "transition": "smoothleft" if i % 2 == 1 else "slideup",
                }
            )
        scenes_raw.append(
            {
                "role": "ending",
                "badge": "KẾT THÚC",
                "headline": "Thử áp dụng ngay hôm nay!",
                "subtext": "Nhấn lưu video và chia sẻ nếu thấy hữu ích",
                "transition": "fade",
            }
        )
    else:
        title_lower = title.lower()
        if theme == "warm":
            scenes_raw = [
                {
                    "role": "hook",
                    "badge": "HOOK",
                    "headline": title,
                    "subtext": f"Khám phá không gian & cảm xúc tại {title_lower}",
                    "transition": "fade",
                },
                {
                    "role": "main",
                    "badge": "KHÔNG GIAN",
                    "headline": "Thiết kế tinh tế, ấm áp từng chi tiết",
                    "subtext": "Ánh sáng hài hòa, góc nhìn cực cuốn hút",
                    "transition": "smoothleft",
                },
                {
                    "role": "main",
                    "badge": "TRẢI NGHIỆM",
                    "headline": "Hương vị & khoảnh khắc khó quên",
                    "subtext": f"Điểm hẹn lý tưởng cùng {title_lower}",
                    "transition": "slideup",
                },
                {
                    "role": "ending",
                    "badge": "GHÉ NGAY",
                    "headline": "Lưu lại & trải nghiệm hôm nay!",
                    "subtext": f"{title} · Sẵn sàng đón bạn",
                    "transition": "fade",
                },
            ]
        else:
            scenes_raw = [
                {
                    "role": "hook",
                    "badge": "HOOK",
                    "headline": title,
                    "subtext": f"Những điều thú vị về {title_lower}",
                    "transition": "fade",
                },
                {
                    "role": "main",
                    "badge": "NỘI DUNG 1",
                    "headline": f"Điểm khác biệt của {title_lower}",
                    "subtext": "Hình ảnh sắc nét, thông điệp ngắn gọn dễ nhớ",
                    "transition": "smoothleft",
                },
                {
                    "role": "main",
                    "badge": "NỘI DUNG 2",
                    "headline": "Giá trị cốt lõi & Trải nghiệm nổi bật",
                    "subtext": "Nhịp dựng hiện đại, tối ưu cho người xem",
                    "transition": "slideup",
                },
                {
                    "role": "ending",
                    "badge": "KẾT THÚC",
                    "headline": "Lưu lại & Theo dõi thêm!",
                    "subtext": "Sẵn sàng để chỉnh sửa hoặc xuất bản ngay",
                    "transition": "fade",
                },
            ]

    num_scenes = len(scenes_raw)
    trans_dur = 0.4 if num_scenes > 1 else 0.0
    # Total duration with xfade overlap: sum(d_i) - (n - 1) * trans_dur == total_dur
    total_raw_dur = total_dur + max(0, num_scenes - 1) * trans_dur
    base_dur = max(1.4, round(total_raw_dur / num_scenes, 2))

    scenes: list[dict[str, Any]] = []
    for idx, sc in enumerate(scenes_raw, 1):
        words = [w.strip(".,!?:;\"'") for w in sc["headline"].split() if len(w.strip(".,!?:;\"'")) >= 3]
        visual_prompt, stock_query = translate_topic_to_visual_en(
            f"{raw} {title}", theme, idx, sc["role"]
        )
        narration = f"{sc['headline']}. {sc['subtext']}." if sc.get("subtext") else sc["headline"]
        scenes.append(
            {
                "scene_index": idx,
                "role": sc["role"],
                "badge": sc["badge"],
                "headline": sc["headline"],
                "subtext": sc["subtext"],
                "narration": narration,
                "visual_prompt": visual_prompt,
                "stock_query": stock_query,
                "highlight_words": words[:3],
                "duration_sec": base_dur,
                "transition": sc["transition"],
            }
        )

    effective_total = round(sum(s["duration_sec"] for s in scenes) - max(0, num_scenes - 1) * trans_dur, 2)
    return {
        "title": title,
        "theme": theme,
        "target_aspect_ratio": ratio,
        "profile_name": default_profile or "sample_viral_tiktok",
        "transition_sec": trans_dur,
        "total_duration_sec": effective_total,
        "assumptions": [
            f"Tự động tạo {num_scenes} phân đoạn (Hook → Main → Ending) theo phong cách '{theme}' ({ratio})."
        ],
        "scenes": scenes,
    }


def _slugify(text: str) -> str:
    folded = _fold_text(text)
    slug = re.sub(r"[^a-z0-9]+", "_", folded).strip("_")
    return slug[:36] or "ai_story"


def _even(val: float) -> int:
    iv = max(2, round(val))
    return iv if iv % 2 == 0 else iv + 1


_THEME_VIDEO_POLISH: dict[str, str] = {
    "warm": "colorbalance=rs=0.05:gs=0.01:bs=-0.05,eq=contrast=1.06:saturation=1.10",
    "tech": "colorbalance=rs=-0.04:gs=0.01:bs=0.06,eq=contrast=1.08:saturation=1.05",
    "nature": "colorbalance=rs=-0.02:gs=0.04:bs=-0.01,eq=contrast=1.05:saturation=1.12",
    "viral": "eq=contrast=1.08:saturation=1.16:brightness=0.01",
}


class PromptVideoGenerator:
    """Renders multi-scene animated MP4 videos with BGM directly from text prompts."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def _find_font_path(self, *, bold: bool = False) -> str | None:
        candidates: list[Path] = []
        fonts_dir = self.settings.assets_dir / "fonts"
        if fonts_dir.is_dir():
            for ext in ("*.ttf", "*.otf"):
                candidates.extend(sorted(fonts_dir.glob(ext)))

        if bold:
            candidates.extend(
                [
                    Path("C:/Windows/Fonts/segoeuib.ttf"),
                    Path("C:/Windows/Fonts/arialbd.ttf"),
                    Path("C:/Windows/Fonts/tahomabd.ttf"),
                    Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
                    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
                ]
            )
        candidates.extend(
            [
                Path("C:/Windows/Fonts/segoeui.ttf"),
                Path("C:/Windows/Fonts/arial.ttf"),
                Path("C:/Windows/Fonts/tahoma.ttf"),
                Path("/System/Library/Fonts/Supplemental/Arial.ttf"),
                Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
            ]
        )
        for cand in candidates:
            if cand.is_file():
                return str(cand)
        return None

    def _load_font(self, size: int, *, bold: bool = False) -> Any:
        try:
            from PIL import ImageFont
        except ImportError as exc:
            raise VideoGeneratorError(
                "Thiếu thư viện Pillow để tạo video từ prompt. Hãy cài đặt: pip install Pillow"
            ) from exc
        path = self._find_font_path(bold=bold)
        if path:
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                pass
        return ImageFont.load_default()

    @staticmethod
    def _wrap_text(
        draw: Any,
        text: str,
        font: Any,
        max_width: int,
    ) -> list[str]:
        words = (text or "").split()
        if not words:
            return []
        lines: list[str] = []
        current = words[0]
        for word in words[1:]:
            candidate = f"{current} {word}"
            bbox = draw.textbbox((0, 0), candidate, font=font)
            if (bbox[2] - bbox[0]) <= max_width:
                current = candidate
            else:
                lines.append(current)
                current = word
        lines.append(current)
        return lines

    def _render_scene_card(
        self,
        scene: dict[str, Any],
        *,
        width: int,
        height: int,
        palette: dict[str, Any],
        scene_idx: int,
        total_scenes: int,
        out_png: Path,
    ) -> None:
        try:
            import numpy as np
            from PIL import Image, ImageDraw
        except ImportError as exc:
            raise VideoGeneratorError(
                "Thiếu thư viện numpy hoặc Pillow để tạo video từ prompt. Hãy cài đặt: pip install numpy Pillow"
            ) from exc

        # Smooth vertical + diagonal gradient background via numpy
        y_grid = np.linspace(0.0, 1.0, height, dtype=np.float32)[:, None]
        x_grid = np.linspace(0.0, 1.0, width, dtype=np.float32)[None, :]
        mix = np.clip(0.72 * y_grid + 0.28 * x_grid, 0.0, 1.0)[..., None]

        top_rgb = np.array(palette["bg_top"], dtype=np.float32)
        bot_rgb = np.array(palette["bg_bottom"], dtype=np.float32)
        grad = (top_rgb * (1.0 - mix) + bot_rgb * mix).astype(np.uint8)

        img = Image.fromarray(grad).convert("RGBA")
        overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        odraw = ImageDraw.Draw(overlay)

        # Soft decorative glowing orbs shifted subtly per scene
        shift = (scene_idx % 3) * 0.08
        r1 = int(min(width, height) * 0.42)
        cx1 = int(width * (0.2 + shift))
        cy1 = int(height * 0.22)
        odraw.ellipse((cx1 - r1, cy1 - r1, cx1 + r1, cy1 + r1), fill=palette["orb_a"])

        r2 = int(min(width, height) * 0.36)
        cx2 = int(width * (0.82 - shift))
        cy2 = int(height * 0.78)
        odraw.ellipse((cx2 - r2, cy2 - r2, cx2 + r2, cy2 + r2), fill=palette["orb_b"])

        img = Image.alpha_composite(img, overlay)
        draw = ImageDraw.Draw(img)

        pad_x = int(width * 0.085)
        content_w = width - 2 * pad_x

        # Pill badge near top
        pill_size = max(18, int(min(width, height) * 0.032))
        pill_font = self._load_font(pill_size, bold=True)
        badge_text = str(scene.get("badge") or "AI SCENE").upper()
        pbox = draw.textbbox((0, 0), badge_text, font=pill_font)
        pw = (pbox[2] - pbox[0]) + int(pill_size * 1.6)
        ph = (pbox[3] - pbox[1]) + int(pill_size * 0.85)
        px = (width - pw) // 2
        py = int(height * 0.16)
        draw.rounded_rectangle(
            (px, py, px + pw, py + ph),
            radius=ph // 2,
            fill=palette["pill_bg"],
        )
        draw.text(
            (px + (pw - (pbox[2] - pbox[0])) // 2, py + (ph - (pbox[3] - pbox[1])) // 2 - pbox[1]),
            badge_text,
            font=pill_font,
            fill=palette["pill_text"],
        )

        # Auto-scaled wrapped bold headline
        headline = str(scene.get("headline") or "").strip()
        head_size = max(28, int(min(width, height) * 0.068))
        head_font = self._load_font(head_size, bold=True)
        head_lines = self._wrap_text(draw, headline, head_font, content_w)
        while len(head_lines) > 4 and head_size > 22:
            head_size = int(head_size * 0.88)
            head_font = self._load_font(head_size, bold=True)
            head_lines = self._wrap_text(draw, headline, head_font, content_w)

        line_gap = int(head_size * 1.28)
        head_y = int(height * 0.30)
        for line in head_lines:
            lbox = draw.textbbox((0, 0), line, font=head_font)
            lx = (width - (lbox[2] - lbox[0])) // 2
            draw.text((lx, head_y), line, font=head_font, fill=palette["text_main"])
            head_y += line_gap

        # Glassmorphism subtext card
        subtext = str(scene.get("subtext") or "").strip()
        if subtext:
            sub_size = max(18, int(min(width, height) * 0.036))
            sub_font = self._load_font(sub_size, bold=False)
            card_pad = int(width * 0.05)
            sub_lines = self._wrap_text(draw, subtext, sub_font, content_w - 2 * card_pad)
            sub_gap = int(sub_size * 1.35)
            card_h = max(int(sub_size * 2.4), len(sub_lines) * sub_gap + card_pad * 2)
            card_y = min(height - card_h - int(height * 0.16), max(head_y + int(height * 0.04), int(height * 0.54)))

            card_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
            cdraw = ImageDraw.Draw(card_layer)
            cdraw.rounded_rectangle(
                (pad_x, card_y, width - pad_x, card_y + card_h),
                radius=24,
                fill=palette["card_bg"],
                outline=(*palette["accent"], 120),
                width=2,
            )
            img = Image.alpha_composite(img, card_layer)
            draw = ImageDraw.Draw(img)

            ty = card_y + (card_h - len(sub_lines) * sub_gap) // 2
            for sline in sub_lines:
                sbox = draw.textbbox((0, 0), sline, font=sub_font)
                sx = (width - (sbox[2] - sbox[0])) // 2
                draw.text((sx, ty), sline, font=sub_font, fill=palette["text_sub"])
                ty += sub_gap

        # Bottom scene progress dots
        dot_r = max(5, int(min(width, height) * 0.008))
        dot_gap = dot_r * 4
        dots_w = total_scenes * dot_r * 2 + max(0, total_scenes - 1) * (dot_gap - dot_r * 2)
        dx = (width - dots_w) // 2
        dy = int(height * 0.90)
        for i in range(1, total_scenes + 1):
            fill = palette["accent"] if i == scene_idx else (255, 255, 255, 95)
            draw.ellipse((dx, dy, dx + dot_r * 2, dy + dot_r * 2), fill=fill)
            dx += dot_gap

        img.convert("RGB").save(out_png, format="PNG")

    def _pick_default_bgm(self) -> Path | None:
        bgm_dir = self.settings.assets_dir / "bgm"
        if not bgm_dir.is_dir():
            return None
        for ext in ("*.wav", "*.mp3", "*.m4a", "*.aac"):
            found = sorted(bgm_dir.glob(ext))
            if found:
                return found[0]
        return None

    def _render_caption_overlay_png(
        self,
        scene: dict[str, Any],
        *,
        width: int,
        height: int,
        palette: dict[str, Any],
        scene_idx: int,
        total_scenes: int,
        out_png: Path,
    ) -> None:
        """Render a transparent RGBA lower-third Vietnamese caption overlay for real video/AI images."""
        try:
            import numpy as np
            from PIL import Image, ImageDraw
        except ImportError as exc:
            raise VideoGeneratorError("Thiếu thư viện numpy hoặc Pillow.") from exc

        img = Image.new("RGBA", (width, height), (0, 0, 0, 0))

        # Subtle bottom dark gradient scrim so white text pops without hiding the main visual
        scrim_start = int(height * 0.56)
        scrim_h = max(1, height - scrim_start)
        alpha_ramp = np.linspace(0.0, 1.0, scrim_h, dtype=np.float32) ** 1.35
        scrim_arr = np.zeros((scrim_h, width, 4), dtype=np.uint8)
        scrim_arr[:, :, 3] = np.clip(alpha_ramp[:, None] * 195.0, 0, 200).astype(np.uint8)
        scrim_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        scrim_layer.paste(Image.fromarray(scrim_arr), (0, scrim_start))
        img = Image.alpha_composite(img, scrim_layer)

        draw = ImageDraw.Draw(img)
        pad_x = int(width * 0.065)
        content_w = width - 2 * pad_x

        # Subtle top-left badge pill
        pill_size = max(14, int(min(width, height) * 0.026))
        pill_font = self._load_font(pill_size, bold=True)
        badge_text = str(scene.get("badge") or f"CẢNH {scene_idx}").upper()
        pbox = draw.textbbox((0, 0), badge_text, font=pill_font)
        pw = (pbox[2] - pbox[0]) + int(pill_size * 1.4)
        ph = (pbox[3] - pbox[1]) + int(pill_size * 0.72)
        px = pad_x
        py = int(height * 0.055)
        draw.rounded_rectangle((px, py, px + pw, py + ph), radius=ph // 2, fill=(*palette["pill_bg"], 235))
        draw.text(
            (px + (pw - (pbox[2] - pbox[0])) // 2, py + (ph - (pbox[3] - pbox[1])) // 2 - pbox[1]),
            badge_text,
            font=pill_font,
            fill=palette["pill_text"],
        )

        # Lower-third crisp headline + subtext
        headline = str(scene.get("headline") or "").strip()
        subtext = str(scene.get("subtext") or "").strip()
        head_size = max(22, int(min(width, height) * 0.052))
        head_font = self._load_font(head_size, bold=True)
        head_lines = self._wrap_text(draw, headline, head_font, content_w)
        while len(head_lines) > 3 and head_size > 18:
            head_size = int(head_size * 0.88)
            head_font = self._load_font(head_size, bold=True)
            head_lines = self._wrap_text(draw, headline, head_font, content_w)

        head_gap = int(head_size * 1.24)
        sub_size = max(14, int(min(width, height) * 0.029))
        sub_font = self._load_font(sub_size, bold=False)
        sub_lines = self._wrap_text(draw, subtext, sub_font, content_w) if subtext else []
        sub_gap = int(sub_size * 1.32)

        block_h = len(head_lines) * head_gap + (int(sub_size * 0.5) + len(sub_lines) * sub_gap if sub_lines else 0)
        bottom_margin = int(height * 0.11)
        cur_y = max(int(height * 0.58), height - bottom_margin - block_h)

        # Accent bar above headline
        draw.rounded_rectangle(
            (pad_x, cur_y - int(head_size * 0.35), pad_x + max(36, int(width * 0.11)), cur_y - int(head_size * 0.24)),
            radius=4,
            fill=(*palette["accent"], 240),
        )

        for line in head_lines:
            lbox = draw.textbbox((0, 0), line, font=head_font)
            lx = pad_x
            draw.text((lx + 2, cur_y + 2), line, font=head_font, fill=(0, 0, 0, 175))
            draw.text((lx, cur_y), line, font=head_font, fill=(255, 255, 255, 255))
            cur_y += head_gap
            _ = lbox

        if sub_lines:
            cur_y += int(sub_size * 0.35)
            for sline in sub_lines:
                draw.text((pad_x + 1, cur_y + 1), sline, font=sub_font, fill=(0, 0, 0, 165))
                draw.text((pad_x, cur_y), sline, font=sub_font, fill=(242, 240, 236, 240))
                cur_y += sub_gap

        # Subtle bottom scene dots
        dot_r = max(4, int(min(width, height) * 0.007))
        dot_gap = dot_r * 3.6
        dots_w = total_scenes * dot_r * 2 + max(0, total_scenes - 1) * (dot_gap - dot_r * 2)
        dx = int((width - dots_w) // 2)
        dy = int(height * 0.94)
        for i in range(1, total_scenes + 1):
            fill = (*palette["accent"], 240) if i == scene_idx else (255, 255, 255, 115)
            draw.ellipse((dx, dy, dx + dot_r * 2, dy + dot_r * 2), fill=fill)
            dx += int(dot_gap)

        img.save(out_png, format="PNG")

    def _run_ffmpeg_cmd(self, args: list[str], *, timeout: int = 120) -> None:
        ffmpeg = resolve_ffmpeg_bin(self.settings)
        cmd = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", *args]
        proc = subprocess.run(
            cmd,
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
        if proc.returncode != 0:
            err_tail = (proc.stderr or proc.stdout or "").strip()[-600:]
            raise VideoGeneratorError(f"FFmpeg tạo video thất bại: {err_tail or 'unknown error'}")

    def _build_ken_burns_scene_mp4(
        self,
        img_path: Path,
        overlay_png: Path,
        *,
        dur: float,
        width: int,
        height: int,
        scene_idx: int,
        theme: str,
        out_mp4: Path,
    ) -> None:
        """Animate a static AI image with smooth Ken Burns crop motion and caption overlay."""
        zw = _even(width * 1.14)
        zh = _even(height * 1.14)
        max_dx = max(2, zw - width)
        max_dy = max(2, zh - height)
        safe_d = max(0.5, float(dur))
        mode = scene_idx % 4
        if mode == 1:
            x_expr = f"'{int(max_dx * 0.15)}+{int(max_dx * 0.70)}*(t/{safe_d:.3f})'"
            y_expr = f"'{int(max_dy * 0.50)}'"
        elif mode == 2:
            x_expr = f"'{int(max_dx * 0.85)}-{int(max_dx * 0.70)}*(t/{safe_d:.3f})'"
            y_expr = f"'{int(max_dy * 0.45)}'"
        elif mode == 3:
            x_expr = f"'{int(max_dx * 0.50)}'"
            y_expr = f"'{int(max_dy * 0.12)}+{int(max_dy * 0.76)}*(t/{safe_d:.3f})'"
        else:
            x_expr = f"'{int(max_dx * 0.50)}'"
            y_expr = f"'{int(max_dy * 0.85)}-{int(max_dy * 0.70)}*(t/{safe_d:.3f})'"

        polish = _THEME_VIDEO_POLISH.get(theme, "")
        polish_part = f",{polish}" if polish else ""
        fc = (
            f"[0:v]fps=24,scale={zw}:{zh}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height}:x={x_expr}:y={y_expr}{polish_part},format=rgba[bg];"
            f"[1:v]scale={width}:{height},format=rgba[ov];"
            f"[bg][ov]overlay=0:0,fps=24,setsar=1,format=yuv420p[vout]"
        )
        self._run_ffmpeg_cmd([
            "-loop", "1", "-t", f"{safe_d:.2f}", "-i", str(img_path),
            "-loop", "1", "-t", f"{safe_d:.2f}", "-i", str(overlay_png),
            "-filter_complex", fc,
            "-map", "[vout]",
            "-t", f"{safe_d:.2f}",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "20", "-pix_fmt", "yuv420p",
            str(out_mp4),
        ])

    def _build_stock_video_scene_mp4(
        self,
        clip_path: Path,
        overlay_png: Path,
        *,
        dur: float,
        width: int,
        height: int,
        theme: str,
        out_mp4: Path,
    ) -> None:
        """Fit a real stock/Veo video clip to frame, polish color, and composite caption overlay."""
        safe_d = max(0.5, float(dur))
        polish = _THEME_VIDEO_POLISH.get(theme, "")
        polish_part = f",{polish}" if polish else ""
        fc = (
            f"[0:v]fps=24,scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height}{polish_part},format=rgba[bg];"
            f"[1:v]scale={width}:{height},format=rgba[ov];"
            f"[bg][ov]overlay=0:0,fps=24,setsar=1,format=yuv420p[vout]"
        )
        self._run_ffmpeg_cmd([
            "-stream_loop", "-1", "-t", f"{safe_d:.2f}", "-i", str(clip_path),
            "-loop", "1", "-t", f"{safe_d:.2f}", "-i", str(overlay_png),
            "-filter_complex", fc,
            "-map", "[vout]",
            "-t", f"{safe_d:.2f}",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "20", "-pix_fmt", "yuv420p",
            str(out_mp4),
        ])

    def _acquire_scene_visual(
        self,
        scene: dict[str, Any],
        *,
        visual_mode: str,
        width: int,
        height: int,
        ratio: str,
        dur: float,
        scene_idx: int,
        work_dir: Path,
        used_urls: set[str],
    ) -> tuple[str, Path | None, str]:
        """Try free/configured visual providers in priority order; never raise on provider failure."""
        mode = (visual_mode or "auto").strip().lower()
        if mode == "motion_graphics" or not self.settings.ai_media_network_enabled:
            return "card", None, "motion_graphics"

        vis_prompt = str(scene.get("visual_prompt") or scene.get("headline") or "").strip()
        stock_q = str(scene.get("stock_query") or scene.get("headline") or "").strip()
        orient = _orientation_for_ratio(ratio)
        seed = abs(hash(f"{vis_prompt}:{scene_idx}")) % 999999

        raw_vid = work_dir / f"raw_vid_{scene_idx}.mp4"
        raw_img = work_dir / f"raw_img_{scene_idx}.png"

        if mode == "ai_video":
            src = fetch_veo_video(vis_prompt, ratio, dur, raw_vid, self.settings)
            if src:
                return "video", raw_vid, src
            # Fallback to free AI image + Ken Burns
            src = fetch_hf_flux_image(vis_prompt, raw_img, self.settings)
            if src:
                return "image", raw_img, src
            src = fetch_pollinations_image(vis_prompt, width, height, seed, raw_img, self.settings)
            if src:
                return "image", raw_img, src
            return "card", None, "motion_graphics"

        if mode == "stock_video":
            src = fetch_pexels_video(stock_q, orient, raw_vid, self.settings, used_urls=used_urls)
            if src:
                return "video", raw_vid, src
            src = fetch_pixabay_video(stock_q, raw_vid, self.settings, used_urls=used_urls)
            if src:
                return "video", raw_vid, src
            src = fetch_pollinations_image(vis_prompt, width, height, seed, raw_img, self.settings)
            if src:
                return "image", raw_img, src
            return "card", None, "motion_graphics"

        if mode == "ai_image":
            src = fetch_hf_flux_image(vis_prompt, raw_img, self.settings)
            if src:
                return "image", raw_img, src
            src = fetch_pollinations_image(vis_prompt, width, height, seed, raw_img, self.settings)
            if src:
                return "image", raw_img, src
            return "card", None, "motion_graphics"

        # Default "auto": Stock HD (if key) -> HF FLUX (if token) -> Pollinations Free -> Motion Card
        src = fetch_pexels_video(stock_q, orient, raw_vid, self.settings, used_urls=used_urls)
        if src:
            return "video", raw_vid, src
        src = fetch_pixabay_video(stock_q, raw_vid, self.settings, used_urls=used_urls)
        if src:
            return "video", raw_vid, src
        src = fetch_hf_flux_image(vis_prompt, raw_img, self.settings)
        if src:
            return "image", raw_img, src
        src = fetch_pollinations_image(vis_prompt, width, height, seed, raw_img, self.settings)
        if src:
            return "image", raw_img, src
        return "card", None, "motion_graphics"

    def generate(
        self,
        prompt: str,
        output_path: str | Path,
        *,
        target_aspect_ratio: str = "9:16",
        profile_name: str = "sample_viral_tiktok",
        preview: bool = False,
        storyboard_override: dict[str, Any] | None = None,
        visual_mode: str = "auto",
        enable_voiceover: bool = True,
    ) -> dict[str, Any]:
        """Generate a multi-scene MP4 using free stock/AI visuals, Ken Burns motion, TTS & BGM."""
        storyboard = storyboard_override or build_storyboard_from_prompt(
            prompt,
            target_aspect_ratio=target_aspect_ratio,
            default_profile=profile_name,
        )
        script_engine = "local_storyboard"
        if storyboard_override is None and self.settings.ai_media_network_enabled and (self.settings.gemini_api_key or "").strip():
            enhanced = enhance_storyboard_with_gemini(prompt, storyboard, self.settings)
            if enhanced is not None:
                storyboard = enhanced
                script_engine = "gemini_script"

        ratio = storyboard.get("target_aspect_ratio") or target_aspect_ratio or "9:16"
        res_map = _RES_PREVIEW if preview else _RES_FULL
        width, height = res_map.get(ratio, res_map["9:16"])

        theme = str(storyboard.get("theme") or "viral")
        palette = _PALETTES.get(theme, _PALETTES["viral"])
        scenes: list[dict[str, Any]] = list(storyboard.get("scenes") or [])
        if not scenes:
            raise VideoGeneratorError("Storyboard không có cảnh nào để render.")

        out_file = Path(output_path)
        out_file.parent.mkdir(parents=True, exist_ok=True)

        bgm_path = self._pick_default_bgm()
        trans_dur = float(storyboard.get("transition_sec") or 0.4) if len(scenes) > 1 else 0.0
        durations = [max(1.2, float(s.get("duration_sec") or 3.0)) for s in scenes]
        total_duration = round(sum(durations) - max(0, len(scenes) - 1) * trans_dur, 2)
        total_duration = max(1.0, total_duration)

        visual_sources_used: list[str] = []
        voiceover_used = False
        used_urls: set[str] = set()
        work_dir = Path(tempfile.mkdtemp(prefix="framemint_gen_"))
        try:
            scene_mp4s: list[Path] = []
            for idx, (scene, dur) in enumerate(zip(scenes, durations), 1):
                kind, media_path, src_label = self._acquire_scene_visual(
                    scene,
                    visual_mode=visual_mode,
                    width=width,
                    height=height,
                    ratio=ratio,
                    dur=dur,
                    scene_idx=idx,
                    work_dir=work_dir,
                    used_urls=used_urls,
                )
                visual_sources_used.append(src_label)
                scene_mp4 = work_dir / f"scene_norm_{idx}.mp4"

                if kind == "video" and media_path is not None and media_path.is_file():
                    ov_png = work_dir / f"ov_{idx}.png"
                    self._render_caption_overlay_png(
                        scene,
                        width=width,
                        height=height,
                        palette=palette,
                        scene_idx=idx,
                        total_scenes=len(scenes),
                        out_png=ov_png,
                    )
                    try:
                        self._build_stock_video_scene_mp4(
                            media_path, ov_png, dur=dur, width=width, height=height, theme=theme, out_mp4=scene_mp4
                        )
                        scene_mp4s.append(scene_mp4)
                        continue
                    except VideoGeneratorError as exc:
                        logger.warning("Stock video composite failed, falling back to card: %s", exc)
                        visual_sources_used[-1] = "motion_graphics"

                if kind == "image" and media_path is not None and media_path.is_file():
                    ov_png = work_dir / f"ov_{idx}.png"
                    self._render_caption_overlay_png(
                        scene,
                        width=width,
                        height=height,
                        palette=palette,
                        scene_idx=idx,
                        total_scenes=len(scenes),
                        out_png=ov_png,
                    )
                    try:
                        self._build_ken_burns_scene_mp4(
                            media_path, ov_png, dur=dur, width=width, height=height, scene_idx=idx, theme=theme, out_mp4=scene_mp4
                        )
                        scene_mp4s.append(scene_mp4)
                        continue
                    except VideoGeneratorError as exc:
                        logger.warning("AI image Ken Burns failed, falling back to card: %s", exc)
                        visual_sources_used[-1] = "motion_graphics"

                # Clean offline motion-graphics fallback card
                png_path = work_dir / f"scene_{idx}.png"
                self._render_scene_card(
                    scene,
                    width=width,
                    height=height,
                    palette=palette,
                    scene_idx=idx,
                    total_scenes=len(scenes),
                    out_png=png_path,
                )
                self._run_ffmpeg_cmd([
                    "-loop", "1", "-t", f"{dur:.2f}", "-i", str(png_path),
                    "-vf", "fps=24,format=yuv420p,setsar=1",
                    "-t", f"{dur:.2f}",
                    "-c:v", "libx264", "-preset", "ultrafast", "-crf", "20", "-pix_fmt", "yuv420p",
                    str(scene_mp4),
                ])
                scene_mp4s.append(scene_mp4)

            # Optional free Edge-TTS Vietnamese/English voiceover
            voiceover_path: Path | None = None
            if enable_voiceover and self.settings.ai_media_network_enabled and self.settings.tts_enabled:
                narration_full = " ".join(
                    str(sc.get("narration") or sc.get("headline") or "").strip()
                    for sc in scenes
                ).strip()
                cand_vo = work_dir / "voiceover.mp3"
                if narration_full and synthesize_edge_tts(narration_full, cand_vo, self.settings, lang="vi"):
                    voiceover_path = cand_vo
                    voiceover_used = True

            # Assemble normalized scenes with xfade transitions + progress bar + audio mix
            args: list[str] = []
            for mp4 in scene_mp4s:
                args.extend(["-i", str(mp4)])

            next_idx = len(scene_mp4s)
            bgm_idx: int | None = None
            vo_idx: int | None = None
            if bgm_path is not None:
                args.extend(["-stream_loop", "-1", "-i", str(bgm_path)])
                bgm_idx = next_idx
                next_idx += 1
            if voiceover_path is not None:
                args.extend(["-i", str(voiceover_path)])
                vo_idx = next_idx
                next_idx += 1
            if bgm_idx is None and vo_idx is None:
                args.extend(["-f", "lavfi", "-i", f"anullsrc=r=44100:cl=stereo:d={total_duration:.2f}"])
                bgm_idx = next_idx

            filter_parts: list[str] = []
            for idx in range(len(scene_mp4s)):
                filter_parts.append(f"[{idx}:v]fps=24,format=yuv420p,setsar=1[v{idx}]")

            if len(scene_mp4s) == 1:
                base_label = "[v0]"
            else:
                prev_label = "[v0]"
                cumulative = durations[0]
                for idx in range(1, len(scene_mp4s)):
                    offset = max(0.2, round(cumulative - trans_dur, 2))
                    trans_name = str(scenes[idx].get("transition") or "fade")
                    if trans_name not in ("fade", "smoothleft", "slideup", "wipeleft", "dissolve"):
                        trans_name = "fade"
                    out_label = f"[vx{idx}]"
                    filter_parts.append(
                        f"{prev_label}[v{idx}]xfade=transition={trans_name}:duration={trans_dur:.2f}:offset={offset:.2f}{out_label}"
                    )
                    prev_label = out_label
                    cumulative = offset + durations[idx]
                base_label = prev_label

            bar_h = max(6, int(height * 0.006))
            bar_y = height - bar_h - 6
            filter_parts.append(
                f"color=c={palette['accent_hex']}:s={width}x{bar_h}:d={total_duration:.2f}[pbar]"
            )
            filter_parts.append(
                f"{base_label}[pbar]overlay=x='-W+W*(t/{total_duration:.2f})':y={bar_y}:shortest=1[vout]"
            )

            fade_out_start = max(0.2, round(total_duration - 0.6, 2))
            if vo_idx is not None and bgm_idx is not None and bgm_path is not None:
                filter_parts.append(
                    f"[{bgm_idx}:a]atrim=0:{total_duration:.2f},asetpts=PTS-STARTPTS,"
                    f"aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,"
                    f"volume=0.16,afade=t=in:st=0:d=0.35,afade=t=out:st={fade_out_start:.2f}:d=0.6[abgm]"
                )
                filter_parts.append(
                    f"[{vo_idx}:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,"
                    f"apad=whole_dur={total_duration:.2f},atrim=0:{total_duration:.2f},asetpts=PTS-STARTPTS,volume=1.0[avo]"
                )
                filter_parts.append(
                    "[abgm][avo]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,alimiter=limit=0.95[aout]"
                )
            elif vo_idx is not None:
                filter_parts.append(
                    f"[{vo_idx}:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,"
                    f"apad=whole_dur={total_duration:.2f},atrim=0:{total_duration:.2f},asetpts=PTS-STARTPTS[aout]"
                )
            elif bgm_path is not None and bgm_idx is not None:
                filter_parts.append(
                    f"[{bgm_idx}:a]atrim=0:{total_duration:.2f},asetpts=PTS-STARTPTS,"
                    f"volume=0.32,afade=t=in:st=0:d=0.35,afade=t=out:st={fade_out_start:.2f}:d=0.6[aout]"
                )
            else:
                filter_parts.append(
                    f"[{bgm_idx}:a]atrim=0:{total_duration:.2f},asetpts=PTS-STARTPTS[aout]"
                )

            args.extend([
                "-filter_complex", ";".join(filter_parts),
                "-map", "[vout]",
                "-map", "[aout]",
                "-t", f"{total_duration:.2f}",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-ac", "2",
                "-movflags", "+faststart",
                str(out_file),
            ])
            self._run_ffmpeg_cmd(args, timeout=180)
            if not out_file.is_file():
                raise VideoGeneratorError("Không xuất được file video đầu ra.")
        finally:
            shutil.rmtree(work_dir, ignore_errors=True)

        # Build matching EditingPlan segments for immediate Studio Timeline display
        plan_segments: list[TimelineSegment] = []
        cursor = 0.0
        for idx, (sc, dur) in enumerate(zip(scenes, durations), 1):
            seg_len = dur if idx == 1 else max(0.8, dur - trans_dur)
            end_t = min(total_duration, round(cursor + seg_len, 2))
            if idx == len(scenes):
                end_t = total_duration
            if end_t <= cursor:
                end_t = round(cursor + 0.5, 2)
            plan_segments.append(
                TimelineSegment(
                    segment_id=idx,
                    role=sc["role"] if sc["role"] in ("hook", "main", "broll", "ending") else "main",
                    start_sec=round(cursor, 2),
                    end_sec=end_t,
                    zoom_scale=1.0,
                    transition_in=sc.get("transition") or "fade",
                    highlight_words=sc.get("highlight_words") or [],
                    text_preview=f"{sc.get('badge', '')}: {sc.get('headline', '')}".strip(": "),
                    reason=sc.get("subtext") or "",
                )
            )
            cursor = end_t

        plan_ratio = ratio if ratio in ("9:16", "16:9", "1:1") else "9:16"
        plan = EditingPlan(
            job_id=f"gen_{uuid.uuid4().hex[:8]}",
            input_video_path=str(out_file),
            profile_name=str(storyboard.get("profile_name") or profile_name),
            target_aspect_ratio=plan_ratio,
            segments=plan_segments,
            bgm_mood=theme,
            notes=f"Generated from prompt: {storyboard['title']}",
            estimated_output_duration_sec=total_duration,
            removed_silence_sec=0.0,
            hook_segment_id=1 if plan_segments else None,
            planner_mode="heuristic_fallback",
            structure_summary={
                "source_duration_sec": total_duration,
                "generated_from_prompt": True,
                "theme": theme,
                "visual_sources": visual_sources_used,
                "voiceover_used": voiceover_used,
            },
        )

        return {
            "output_path": str(out_file),
            "storyboard": storyboard,
            "plan": plan,
            "width": width,
            "height": height,
            "duration_sec": total_duration,
            "bgm_used": bgm_path.name if bgm_path else None,
            "size_bytes": out_file.stat().st_size,
            "slug": _slugify(storyboard["title"]),
            "visual_mode": visual_mode,
            "visual_sources_used": visual_sources_used,
            "voiceover_used": voiceover_used,
            "script_engine": script_engine,
        }
