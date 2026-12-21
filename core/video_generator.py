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
    # Remove leading command verbs
    patterns = (
        r"^(?:hay|giup toi|lam on|vui long)?\s*(?:tao|sinh|lam|dung|edit|create|generate|make)\s*(?:giup toi|cho toi)?\s*(?:1|mot)?\s*(?:video|clip)?\s*(?:moi|ngan|tiktok|youtube|shorts|reels)?\s*(?:ve|gioi thieu|chu de)?\s*[:,]?\s*",
    )
    cleaned = text
    for pat in patterns:
        cleaned = re.sub(pat, "", cleaned, flags=re.IGNORECASE).strip()

    cleaned = re.sub(r"\b\d+(?:\.\d+)?\s*(?:giây|giay|s|sec|secs)\b", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\b(?:9:16|16:9|1:1|4:5|9x16|16x9)\b", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r",?\s*(?:tông màu|tong mau)\s+[^,;]+", "", cleaned, flags=re.IGNORECASE)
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
        scenes_raw = [
            {
                "role": "hook",
                "badge": "HOOK",
                "headline": title,
                "subtext": "Điểm nhấn thu hút ngay trong 3 giây đầu tiên",
                "transition": "fade",
            },
            {
                "role": "main",
                "badge": "NỘI DUNG 1",
                "headline": f"Vì sao {title.lower()} đáng chú ý?",
                "subtext": "Truyền tải thông điệp rõ ràng, trực diện và dễ nhớ",
                "transition": "smoothleft",
            },
            {
                "role": "main",
                "badge": "NỘI DUNG 2",
                "headline": "Giá trị cốt lõi & Trải nghiệm nổi bật",
                "subtext": "Nhịp dựng gọn gàng, tối ưu cho người xem",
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
        scenes.append(
            {
                "scene_index": idx,
                "role": sc["role"],
                "badge": sc["badge"],
                "headline": sc["headline"],
                "subtext": sc["subtext"],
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

    def generate(
        self,
        prompt: str,
        output_path: str | Path,
        *,
        target_aspect_ratio: str = "9:16",
        profile_name: str = "sample_viral_tiktok",
        preview: bool = False,
        storyboard_override: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Generate a multi-scene animated MP4 with transitions & BGM from a prompt."""
        storyboard = storyboard_override or build_storyboard_from_prompt(
            prompt,
            target_aspect_ratio=target_aspect_ratio,
            default_profile=profile_name,
        )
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
        ffmpeg = resolve_ffmpeg_bin(self.settings)

        bgm_path = self._pick_default_bgm()
        trans_dur = float(storyboard.get("transition_sec") or 0.4) if len(scenes) > 1 else 0.0
        durations = [max(1.2, float(s.get("duration_sec") or 3.0)) for s in scenes]
        total_duration = round(sum(durations) - max(0, len(scenes) - 1) * trans_dur, 2)
        total_duration = max(1.0, total_duration)

        work_dir = Path(tempfile.mkdtemp(prefix="framemint_gen_"))
        try:
            cmd: list[str] = [ffmpeg, "-y"]
            for idx, (scene, dur) in enumerate(zip(scenes, durations), 1):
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
                cmd.extend(["-loop", "1", "-t", f"{dur:.2f}", "-i", str(png_path)])

            # Add BGM or silent stereo audio source
            if bgm_path is not None:
                cmd.extend(["-stream_loop", "-1", "-i", str(bgm_path)])
            else:
                cmd.extend(["-f", "lavfi", "-i", f"anullsrc=r=44100:cl=stereo:d={total_duration:.2f}"])
            audio_input_idx = len(scenes)

            filter_parts: list[str] = []
            for idx in range(len(scenes)):
                filter_parts.append(f"[{idx}:v]fps=24,format=yuv420p,setsar=1[v{idx}]")

            if len(scenes) == 1:
                base_label = "[v0]"
            else:
                prev_label = "[v0]"
                cumulative = durations[0]
                for idx in range(1, len(scenes)):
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

            # Animated accent progress bar along bottom edge
            bar_h = max(6, int(height * 0.006))
            bar_y = height - bar_h - 6
            filter_parts.append(
                f"color=c={palette['accent_hex']}:s={width}x{bar_h}:d={total_duration:.2f}[pbar]"
            )
            filter_parts.append(
                f"{base_label}[pbar]overlay=x='-W+W*(t/{total_duration:.2f})':y={bar_y}:shortest=1[vout]"
            )

            # Audio trim + fade
            fade_out_start = max(0.2, round(total_duration - 0.6, 2))
            if bgm_path is not None:
                filter_parts.append(
                    f"[{audio_input_idx}:a]atrim=0:{total_duration:.2f},asetpts=PTS-STARTPTS,"
                    f"volume=0.32,afade=t=in:st=0:d=0.35,afade=t=out:st={fade_out_start:.2f}:d=0.6[aout]"
                )
            else:
                filter_parts.append(
                    f"[{audio_input_idx}:a]atrim=0:{total_duration:.2f},asetpts=PTS-STARTPTS[aout]"
                )

            cmd.extend(
                [
                    "-filter_complex",
                    ";".join(filter_parts),
                    "-map",
                    "[vout]",
                    "-map",
                    "[aout]",
                    "-t",
                    f"{total_duration:.2f}",
                    "-c:v",
                    "libx264",
                    "-preset",
                    "veryfast",
                    "-crf",
                    "22",
                    "-pix_fmt",
                    "yuv420p",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "160k",
                    "-ar",
                    "44100",
                    "-ac",
                    "2",
                    "-movflags",
                    "+faststart",
                    str(out_file),
                ]
            )

            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
            if proc.returncode != 0 or not out_file.is_file():
                err_tail = (proc.stderr or proc.stdout or "").strip()[-600:]
                raise VideoGeneratorError(f"FFmpeg tạo video thất bại: {err_tail}")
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
        }
