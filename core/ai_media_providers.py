"""Free-first hybrid AI media providers (Stock Video, AI Image, Gemini Script, Veo, Edge-TTS)."""

from __future__ import annotations

import asyncio
import importlib.util
import io
import json
import logging
import re
import threading
import time
import unicodedata
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx

from config.settings import Settings

logger = logging.getLogger(__name__)

_TOPIC_VISUAL_RULES: tuple[tuple[tuple[str, ...], str, str], ...] = (
    (
        ("ca phe", "coffee", "cafe", "espresso", "latte", "barista", "tra sua"),
        "modern cozy specialty coffee shop interior, warm sunlight streaming through glass windows, artisan barista pouring latte art, bokeh coffee beans",
        "coffee shop barista latte",
    ),
    (
        ("am thuc", "do an", "mon an", "nha hang", "banh", "cooking", "food", "restaurant", "pho"),
        "appetizing gourmet food photography, warm restaurant lighting, shallow depth of field, steam rising from fresh dish",
        "gourmet food restaurant cooking",
    ),
    (
        ("da lat", "du lich", "phuot", "resort", "khach san", "bien", "travel", "beach", "mountain"),
        "breathtaking scenic travel destination, golden hour sunlight, misty pine forest mountains, cinematic aerial view",
        "scenic travel nature sunset",
    ),
    (
        ("lap trinh", "code", "coding", "phan mem", "developer", "python", "javascript", "web"),
        "modern minimalist software developer desk setup, glowing monitors with code, ambient blue neon lighting, mechanical keyboard",
        "coding developer laptop desk",
    ),
    (
        ("cong nghe", " ai ", "tri tue nhan tao", "robot", "tech", "gadget", "tu dong"),
        "futuristic sleek technology workspace, abstract glowing neural network light trails, clean studio aesthetic",
        "futuristic technology workspace",
    ),
    (
        ("lam viec", "hieu qua", "nang suat", "productivity", "hoc tap", "study", "sach", "van phong"),
        "clean aesthetic modern workspace with laptop, notebook, morning coffee, soft natural window light, focused productive atmosphere",
        "modern workspace laptop productivity",
    ),
    (
        ("the thao", "gym", "tap luyen", "fitness", "chay bo", "yoga", "workout", "suc khoe"),
        "athletic fitness training in bright modern studio, energetic motion, healthy lifestyle, crisp cinematic lighting",
        "fitness workout healthy lifestyle",
    ),
    (
        ("thien nhien", "rung", "cay", "xanh", "nature", "relax", "thu gian", "podcast"),
        "serene lush green nature landscape, soft morning mist, calm sunlight filtering through trees, peaceful atmosphere",
        "calm green nature forest",
    ),
    (
        ("my pham", "skincare", "lam dep", "beauty", "spa", "trang diem"),
        "luxury minimalist skincare product photography, soft pastel lighting, water droplets, clean marble surface",
        "skincare beauty studio aesthetic",
    ),
    (
        ("thoi trang", "quan ao", "fashion", "outfit", "streetwear", "shop"),
        "editorial fashion lookbook photography, clean urban backdrop, natural daylight, stylish modern outfit",
        "modern fashion street style",
    ),
    (
        ("kinh doanh", "tai chinh", "dau tu", "marketing", "ban hang", "business", "startup"),
        "modern glass office cityscape, creative team collaborating with laptop, confident bright natural lighting",
        "modern business office team",
    ),
    (
        ("game", "gaming", "esport", "choi game"),
        "dramatic neon rgb gaming setup, ultrawide monitor, sleek mechanical keyboard, dark studio cyber aesthetic",
        "gaming setup neon lights",
    ),
    (
        ("thu cung", "meo", "cho", "pet", "dog", "cat"),
        "adorable happy pet portrait in sunlit living room, soft warm bokeh, crisp fur detail",
        "cute cat dog sunlit home",
    ),
    (
        ("thanh pho", "duong pho", "dem", "city", "urban", "street", "night"),
        "vibrant cinematic city street skyline at dusk, glowing warm bokeh lights, reflections on pavement",
        "cinematic city street lights",
    ),
)

_THEME_MOOD_EN: dict[str, str] = {
    "warm": "warm golden hour color grading, rich amber highlights, cozy atmosphere",
    "tech": "sleek cool blue and indigo cinema lighting, crisp modern contrast",
    "nature": "fresh natural emerald and soft daylight tones, organic airy look",
    "viral": "vibrant high-contrast cinematic colors, crisp dynamic editorial look",
}

_SHOT_VARIETY_EN: tuple[str, ...] = (
    "wide establishing cinematic shot, ultra detailed, photorealistic, 8k",
    "close-up macro detail shot, shallow depth of field, photorealistic, 8k",
    "dynamic medium angle shot, smooth natural motion feel, photorealistic, 8k",
    "inviting atmospheric hero shot, balanced composition, photorealistic, 8k",
    "warm closing wide shot, soft bokeh background, photorealistic, 8k",
)


def _fold(text: str) -> str:
    nfd = unicodedata.normalize("NFD", (text or "").lower().replace("đ", "d").replace("Đ", "d"))
    return "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")


def is_edge_tts_available() -> bool:
    """Return True if the optional `edge_tts` package is installed in the current environment."""
    return importlib.util.find_spec("edge_tts") is not None


def get_media_providers_status(settings: Settings) -> dict[str, Any]:
    """Summarize availability of free and optional AI video/image/voiceover providers."""
    net = bool(settings.ai_media_network_enabled)
    pollinations_free = net and bool(settings.pollinations_enabled)
    edge_tts_free = net and bool(settings.tts_enabled) and is_edge_tts_available()
    pexels_stock = net and bool((settings.pexels_api_key or "").strip())
    pixabay_stock = net and bool((settings.pixabay_api_key or "").strip())
    hf_flux = net and bool((settings.hf_api_token or "").strip())
    gemini_script = net and bool((settings.gemini_api_key or "").strip())
    gemini_veo = net and bool((settings.gemini_api_key or "").strip())

    free_engines: list[str] = []
    if pexels_stock:
        free_engines.append("Pexels Stock Video")
    if pixabay_stock:
        free_engines.append("Pixabay Stock Video")
    if hf_flux:
        free_engines.append("FLUX.1-schnell (HF)")
    if pollinations_free:
        free_engines.append("Pollinations AI")
    if edge_tts_free:
        free_engines.append("Edge-TTS")

    return {
        "network_enabled": net,
        "pollinations_free": pollinations_free,
        "edge_tts_free": edge_tts_free,
        "pexels_stock": pexels_stock,
        "pixabay_stock": pixabay_stock,
        "huggingface_flux": hf_flux,
        "gemini_script": gemini_script,
        "gemini_veo": gemini_veo,
        "free_engines": free_engines,
    }


def translate_topic_to_visual_en(
    topic: str,
    theme: str,
    scene_index: int,
    role: str,
) -> tuple[str, str]:
    """Build an English cinematic visual prompt and concise stock search query from a topic."""
    folded = f" {_fold(topic)} "
    base_visual = ""
    base_query = ""
    for keywords, vis_en, q_en in _TOPIC_VISUAL_RULES:
        if any(kw in folded for kw in keywords):
            base_visual = vis_en
            base_query = q_en
            break

    if not base_visual:
        # Clean ascii words if user wrote English terms, else fall back to tasteful theme visuals
        ascii_words = [w for w in re.findall(r"[a-zA-Z]{3,}", folded) if w not in {"video", "clip", "tao", "lam", "dung", "cho", "moi", "hay", "cua", "voi", "trong", "mot", "nhung", "cac", "gioi", "thieu", "mau", "tong", "giay", "ngan", "tiktok", "shorts", "reels", "youtube"}]
        if ascii_words:
            short_topic = " ".join(ascii_words[:5])
            base_visual = f"cinematic photorealistic scene depicting {short_topic}, clean modern composition, editorial photography"
            base_query = " ".join(ascii_words[:3])
        else:
            base_visual = "cinematic modern lifestyle visual scene, clean aesthetic composition, crisp lighting"
            base_query = "modern aesthetic lifestyle"

    mood_en = _THEME_MOOD_EN.get(theme, _THEME_MOOD_EN["viral"])
    shot_idx = 0 if role == "hook" else (len(_SHOT_VARIETY_EN) - 1 if role == "ending" else scene_index % len(_SHOT_VARIETY_EN))
    shot_en = _SHOT_VARIETY_EN[shot_idx]
    visual_prompt = f"{base_visual}, {shot_en}, {mood_en}, no text, no watermark, no logo"
    return visual_prompt, base_query


def _extract_json_dict(raw_text: str) -> dict[str, Any] | None:
    text = (raw_text or "").strip()
    if not text:
        return None
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.DOTALL).strip()
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if not match:
            return None
        try:
            parsed = json.loads(match.group(0))
            return parsed if isinstance(parsed, dict) else None
        except json.JSONDecodeError:
            return None


def enhance_storyboard_with_gemini(
    prompt: str,
    base_storyboard: dict[str, Any],
    settings: Settings,
) -> dict[str, Any] | None:
    """Optionally enrich storyboard copy, narration & English visual prompts via Gemini free tier."""
    api_key = (settings.gemini_api_key or "").strip()
    if not settings.ai_media_network_enabled or not api_key:
        return None

    num_scenes = len(base_storyboard.get("scenes") or []) or 4
    model = (settings.gemini_model or "gemini-2.5-flash").strip()
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

    instruction = (
        f"Bạn là đạo diễn video ngắn. Hãy viết kịch bản JSON cho yêu cầu: '{prompt}'.\n"
        f"Tạo đúng {num_scenes} cảnh (hook -> main -> ending) bằng tiếng Việt tự nhiên, hấp dẫn.\n"
        "Trả về DUY NHẤT JSON theo cấu trúc:\n"
        '{"title": "tên chủ đề ngắn gọn", "scenes": ['
        '{"badge": "HOOK", "headline": "tiêu đề ngắn tối đa 9 từ", '
        '"subtext": "phụ đề ngắn tối đa 12 từ", '
        '"narration": "lời đọc tự nhiên 1 câu ngắn khớp thời lượng", '
        '"visual_prompt": "detailed English cinematic image prompt, no text, no watermark", '
        '"stock_query": "2-4 English keywords for stock video search"}]}'
    )

    payload = {
        "contents": [{"parts": [{"text": instruction}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.7},
    }

    try:
        with httpx.Client(timeout=httpx.Timeout(12.0, connect=4.0)) as client:
            resp = client.post(url, params={"key": api_key}, json=payload)
            if resp.status_code != 200:
                logger.warning("Gemini script enhance HTTP %s", resp.status_code)
                return None
            data = resp.json()
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        logger.warning("Gemini script enhance failed: %s", exc)
        return None

    try:
        raw_text = data["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError, TypeError):
        return None

    parsed = _extract_json_dict(raw_text)
    if not parsed or not isinstance(parsed.get("scenes"), list):
        return None

    merged = dict(base_storyboard)
    if isinstance(parsed.get("title"), str) and len(parsed["title"].strip()) >= 3:
        merged["title"] = parsed["title"].strip()[:72]

    new_scenes: list[dict[str, Any]] = []
    base_scenes = list(base_storyboard.get("scenes") or [])
    for idx, base_sc in enumerate(base_scenes):
        sc_copy = dict(base_sc)
        if idx < len(parsed["scenes"]) and isinstance(parsed["scenes"][idx], dict):
            g_sc = parsed["scenes"][idx]
            for key in ("badge", "headline", "subtext", "narration", "visual_prompt", "stock_query"):
                val = g_sc.get(key)
                if isinstance(val, str) and val.strip():
                    sc_copy[key] = val.strip()[:280]
        new_scenes.append(sc_copy)

    merged["scenes"] = new_scenes
    return merged


def _orientation_for_ratio(ratio: str) -> str:
    if ratio in ("9:16", "4:5"):
        return "portrait"
    if ratio == "16:9":
        return "landscape"
    return "square"


def fetch_pexels_video(
    query: str,
    orientation: str,
    out_path: Path,
    settings: Settings,
    *,
    used_urls: set[str] | None = None,
) -> str | None:
    """Download a royalty-free HD stock MP4 clip from Pexels matching `query`."""
    api_key = (settings.pexels_api_key or "").strip()
    if not settings.ai_media_network_enabled or not api_key or not query.strip():
        return None

    used = used_urls if used_urls is not None else set()
    params = {
        "query": query.strip(),
        "orientation": orientation if orientation in ("portrait", "landscape", "square") else "portrait",
        "per_page": 8,
    }
    try:
        with httpx.Client(timeout=httpx.Timeout(15.0, connect=5.0), follow_redirects=True) as client:
            resp = client.get(
                "https://api.pexels.com/v1/videos/search",
                headers={"Authorization": api_key},
                params=params,
            )
            if resp.status_code != 200:
                logger.warning("Pexels search HTTP %s", resp.status_code)
                return None
            videos = resp.json().get("videos") or []

            chosen_url: str | None = None
            for vid in videos:
                files = [
                    f for f in (vid.get("video_files") or [])
                    if isinstance(f, dict)
                    and str(f.get("file_type") or "").lower() == "video/mp4"
                    and f.get("link")
                ]
                # Prefer crisp 720p..1080p clips
                files.sort(key=lambda f: abs(min(int(f.get("width") or 0), int(f.get("height") or 0)) - 720))
                for f in files:
                    link = str(f["link"])
                    if link not in used:
                        chosen_url = link
                        break
                if chosen_url:
                    break

            if not chosen_url:
                return None

            dl = client.get(chosen_url, timeout=httpx.Timeout(30.0, connect=5.0))
            if dl.status_code != 200 or len(dl.content) < 10_000:
                return None
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_bytes(dl.content)
            used.add(chosen_url)
            return "pexels_stock"
    except (httpx.HTTPError, OSError, ValueError) as exc:
        logger.warning("Pexels fetch failed for '%s': %s", query, exc)
        return None


def fetch_pixabay_video(
    query: str,
    out_path: Path,
    settings: Settings,
    *,
    used_urls: set[str] | None = None,
) -> str | None:
    """Download a royalty-free stock MP4 clip from Pixabay matching `query`."""
    api_key = (settings.pixabay_api_key or "").strip()
    if not settings.ai_media_network_enabled or not api_key or not query.strip():
        return None

    used = used_urls if used_urls is not None else set()
    params = {"key": api_key, "q": query.strip(), "video_type": "film", "per_page": 8}
    try:
        with httpx.Client(timeout=httpx.Timeout(15.0, connect=5.0), follow_redirects=True) as client:
            resp = client.get("https://pixabay.com/api/videos/", params=params)
            if resp.status_code != 200:
                logger.warning("Pixabay search HTTP %s", resp.status_code)
                return None
            hits = resp.json().get("hits") or []
            chosen_url: str | None = None
            for hit in hits:
                vids = hit.get("videos") or {}
                for tier in ("medium", "large", "small"):
                    url = str((vids.get(tier) or {}).get("url") or "").strip()
                    if url and url not in used:
                        chosen_url = url
                        break
                if chosen_url:
                    break
            if not chosen_url:
                return None

            dl = client.get(chosen_url, timeout=httpx.Timeout(30.0, connect=5.0))
            if dl.status_code != 200 or len(dl.content) < 10_000:
                return None
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_bytes(dl.content)
            used.add(chosen_url)
            return "pixabay_stock"
    except (httpx.HTTPError, OSError, ValueError) as exc:
        logger.warning("Pixabay fetch failed for '%s': %s", query, exc)
        return None


def _save_validated_image_bytes(content: bytes, out_path: Path) -> bool:
    if not content or len(content) < 1024:
        return False
    try:
        from PIL import Image

        with Image.open(io.BytesIO(content)) as img:
            if img.width < 256 or img.height < 256:
                return False
            out_path.parent.mkdir(parents=True, exist_ok=True)
            img.convert("RGB").save(out_path, format="PNG")
        return out_path.is_file() and out_path.stat().st_size > 1024
    except Exception as exc:
        logger.warning("Invalid AI image payload rejected: %s", exc)
        return False


def fetch_hf_flux_image(
    visual_prompt: str,
    out_path: Path,
    settings: Settings,
) -> str | None:
    """Generate an AI image via HuggingFace Inference API (free tier FLUX.1-schnell)."""
    token = (settings.hf_api_token or "").strip()
    if not settings.ai_media_network_enabled or not token or not visual_prompt.strip():
        return None

    model = (settings.hf_image_model or "black-forest-labs/FLUX.1-schnell").strip()
    url = f"https://api-inference.huggingface.co/models/{model}"
    try:
        with httpx.Client(timeout=httpx.Timeout(25.0, connect=5.0), follow_redirects=True) as client:
            resp = client.post(
                url,
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                json={"inputs": visual_prompt.strip()},
            )
            if resp.status_code != 200:
                logger.warning("HF FLUX HTTP %s", resp.status_code)
                return None
            if _save_validated_image_bytes(resp.content, out_path):
                return "huggingface_flux"
    except (httpx.HTTPError, OSError, ValueError) as exc:
        logger.warning("HF FLUX failed: %s", exc)
    return None


def _compute_gen_size(width: int, height: int, max_side: int = 960) -> tuple[int, int]:
    scale = min(1.0, max_side / max(width, height, 1))
    gw = max(256, round(width * scale / 16.0) * 16)
    gh = max(256, round(height * scale / 16.0) * 16)
    return gw, gh


def fetch_pollinations_image(
    visual_prompt: str,
    width: int,
    height: int,
    seed: int,
    out_path: Path,
    settings: Settings,
) -> str | None:
    """Generate a free AI image with zero API key via Pollinations.ai."""
    if not settings.ai_media_network_enabled or not settings.pollinations_enabled or not visual_prompt.strip():
        return None

    gw, gh = _compute_gen_size(width, height, max_side=960)
    encoded = quote(visual_prompt.strip(), safe="")
    url = f"https://image.pollinations.ai/prompt/{encoded}"
    params = {"width": gw, "height": gh, "seed": int(seed), "nologo": "true", "enhance": "true"}
    try:
        with httpx.Client(timeout=httpx.Timeout(22.0, connect=5.0), follow_redirects=True) as client:
            resp = client.get(url, params=params)
            if resp.status_code != 200:
                logger.warning("Pollinations HTTP %s", resp.status_code)
                return None
            if _save_validated_image_bytes(resp.content, out_path):
                return "pollinations_ai"
    except (httpx.HTTPError, OSError, ValueError) as exc:
        logger.warning("Pollinations fetch failed: %s", exc)
    return None


def fetch_veo_video(
    visual_prompt: str,
    aspect_ratio: str,
    duration_sec: float,
    out_path: Path,
    settings: Settings,
) -> str | None:
    """Generate a short AI video clip via Google Gemini Veo (`predictLongRunning`)."""
    api_key = (settings.gemini_api_key or "").strip()
    if not settings.ai_media_network_enabled or not api_key or not visual_prompt.strip():
        return None

    model = (settings.gemini_veo_model or "veo-3.1-generate-preview").strip()
    veo_ratio = "16:9" if aspect_ratio == "16:9" else "9:16"
    veo_dur = max(5, min(8, round(duration_sec)))
    start_url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:predictLongRunning"
    headers = {"x-goog-api-key": api_key, "Content-Type": "application/json"}
    body = {
        "instances": [{"prompt": visual_prompt.strip()}],
        "parameters": {
            "sampleCount": 1,
            "resolution": "720p",
            "aspectRatio": veo_ratio,
            "durationSeconds": veo_dur,
        },
    }

    try:
        with httpx.Client(timeout=httpx.Timeout(20.0, connect=5.0), follow_redirects=True) as client:
            start_resp = client.post(start_url, headers=headers, json=body)
            if start_resp.status_code != 200:
                logger.warning("Veo start HTTP %s", start_resp.status_code)
                return None
            op_name = str(start_resp.json().get("name") or "").strip()
            if not op_name:
                return None

            poll_url = f"https://generativelanguage.googleapis.com/v1beta/{op_name.lstrip('/')}"
            deadline = time.monotonic() + 90.0
            video_uri: str | None = None
            while time.monotonic() < deadline:
                time.sleep(5.0)
                poll_resp = client.get(poll_url, headers={"x-goog-api-key": api_key})
                if poll_resp.status_code != 200:
                    continue
                pdata = poll_resp.json()
                if not pdata.get("done"):
                    continue
                resp_obj = pdata.get("response") or {}
                samples = (resp_obj.get("generateVideoResponse") or {}).get("generatedSamples") or []
                if samples and isinstance(samples[0], dict):
                    video_uri = str((samples[0].get("video") or {}).get("uri") or "").strip() or None
                if not video_uri:
                    preds = resp_obj.get("predictions") or []
                    if preds and isinstance(preds[0], dict):
                        video_uri = str(preds[0].get("uri") or "").strip() or None
                break

            if not video_uri:
                return None

            dl = client.get(video_uri, headers={"x-goog-api-key": api_key}, timeout=httpx.Timeout(45.0, connect=5.0))
            if dl.status_code != 200 or len(dl.content) < 10_000:
                return None
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_bytes(dl.content)
            return "gemini_veo"
    except (httpx.HTTPError, OSError, ValueError) as exc:
        logger.warning("Veo generation failed: %s", exc)
        return None


def synthesize_edge_tts(
    text: str,
    out_mp3: Path,
    settings: Settings,
    *,
    lang: str = "vi",
    timeout_sec: float = 15.0,
) -> bool:
    """Synthesize natural Vietnamese/English neural speech via free Microsoft Edge-TTS."""
    cleaned = (text or "").strip()
    if not settings.ai_media_network_enabled or not settings.tts_enabled or not cleaned:
        return False
    if not is_edge_tts_available():
        return False

    voice = settings.tts_voice_en if lang == "en" else settings.tts_voice_vi
    err_holder: list[BaseException] = []

    def _worker() -> None:
        try:
            import edge_tts

            async def _save() -> None:
                out_mp3.parent.mkdir(parents=True, exist_ok=True)
                comm = edge_tts.Communicate(cleaned, voice)
                await comm.save(str(out_mp3))

            asyncio.run(_save())
        except BaseException as exc:  # pragma: no cover - defensive thread guard
            err_holder.append(exc)

    thread = threading.Thread(target=_worker, daemon=True)
    thread.start()
    thread.join(timeout=timeout_sec)
    if thread.is_alive():
        logger.warning("Edge-TTS timed out after %.1fs", timeout_sec)
        return False
    if err_holder:
        logger.warning("Edge-TTS failed: %s", err_holder[0])
        return False
    return out_mp3.is_file() and out_mp3.stat().st_size > 200


__all__ = [
    "_orientation_for_ratio",
    "enhance_storyboard_with_gemini",
    "fetch_hf_flux_image",
    "fetch_pexels_video",
    "fetch_pixabay_video",
    "fetch_pollinations_image",
    "fetch_veo_video",
    "get_media_providers_status",
    "is_edge_tts_available",
    "synthesize_edge_tts",
    "translate_topic_to_visual_en",
]
