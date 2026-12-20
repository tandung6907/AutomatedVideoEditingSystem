"""One-Time Style Learning & 5-file Editing Profile persistence (Day 4)."""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from claude_integration.claude_client import ClaudeClient, ClaudeClientError
from config.settings import Settings, get_settings
from schemas.analysis import VideoAnalysisResult
from schemas.profile import (
    AudioRules,
    ColorGradingRules,
    EditingPacing,
    EditingProfile,
    SubtitleRules,
    TransitionRules,
)

logger = logging.getLogger(__name__)

PROFILE_FILENAMES = (
    "profile.json",
    "subtitle_rules.json",
    "transition_rules.json",
    "color_grading.json",
    "audio_rules.json",
)

STYLE_LEARNING_SYSTEM_PROMPT = """Bạn là Kiến trúc sư Hậu kỳ Video AI (One-Time Style Learning Engine).
Nhiệm vụ của bạn là chuyển đổi các CHỈ SỐ KỸ THUẬT của một video mẫu thành một bộ EditingProfile tái sử dụng được cho MỌI video khác trong tương lai.

NGUYÊN TẮC BẮT BUỘC (CONTENT VS. STYLE SEPARATION):
1. TUYỆT ĐỐI KHÔNG lưu nội dung cụ thể của video mẫu: không lời thoại, không tên nhân vật/thương hiệu, không chủ đề cụ thể, không đường dẫn file cục bộ, không timestamp tuyệt đối.
2. CHỈ trích xuất QUY TẮC DỰNG TỔNG QUÁT: nhịp cắt (cuts_per_minute_target, avg/min/max shot duration), quy tắc hook/main/ending, quy tắc phụ đề (vị trí safe zone, màu sắc, max words/line, animation), quy tắc chuyển cảnh & zoom, quy tắc color grading, và quy tắc audio (target LUFS, BGM mood tags trừu tượng, ducking, fade).
3. Trả về DUY NHẤT một JSON object hợp lệ khớp hoàn toàn schema EditingProfile (không bọc markdown nếu không cần, không giải thích thừa).
"""


class ProfileNotFoundError(FileNotFoundError):
    """Raised when an Editing Profile directory or required file is missing."""


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_text_atomic(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f".{path.name}.tmp")
    tmp_path.write_text(content, encoding="utf-8")
    os.replace(tmp_path, path)


def list_profiles(profiles_dir: Path) -> list[dict[str, Any]]:
    """Discover and summarize all valid Editing Profiles on disk."""
    if not profiles_dir.exists():
        return []

    summaries: list[dict[str, Any]] = []
    for entry in sorted(profiles_dir.iterdir(), key=lambda p: p.name.lower()):
        if not entry.is_dir() or entry.name.startswith("_") or entry.name == "users":
            continue
        profile_file = entry / "profile.json"
        if not profile_file.exists():
            continue
        try:
            meta = _read_json(profile_file)
            missing_files = [name for name in PROFILE_FILENAMES if not (entry / name).exists()]
            summaries.append(
                {
                    "profile_name": meta.get("profile_name", entry.name),
                    "display_name": meta.get("display_name", entry.name),
                    "version": meta.get("version", "1.0.0"),
                    "description": meta.get("description", ""),
                    "default_aspect_ratio": meta.get("default_aspect_ratio", "9:16"),
                    "files_complete": len(missing_files) == 0,
                    "missing_files": missing_files,
                }
            )
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning("Skipping invalid profile %s: %s", entry.name, exc)
    return summaries


def load_profile(profiles_dir: Path, profile_name: str) -> EditingProfile:
    """Load a complete 5-file Editing Profile without needing the sample video."""
    safe_name = Path(profile_name).name
    profile_dir = profiles_dir / safe_name
    if not profile_dir.is_dir():
        raise ProfileNotFoundError(f"Không tìm thấy Editing Profile: {safe_name}")

    for filename in PROFILE_FILENAMES:
        if not (profile_dir / filename).exists():
            raise ProfileNotFoundError(f"Profile '{safe_name}' thiếu file bắt buộc: {filename}")

    base_meta = _read_json(profile_dir / "profile.json")
    subtitle = SubtitleRules.model_validate(_read_json(profile_dir / "subtitle_rules.json"))
    transition = TransitionRules.model_validate(_read_json(profile_dir / "transition_rules.json"))
    color = ColorGradingRules.model_validate(_read_json(profile_dir / "color_grading.json"))
    audio = AudioRules.model_validate(_read_json(profile_dir / "audio_rules.json"))

    pacing_raw = base_meta.get("pacing", {})
    pacing = EditingPacing.model_validate(pacing_raw) if pacing_raw else EditingPacing()

    return EditingProfile(
        profile_name=base_meta.get("profile_name", safe_name),
        display_name=base_meta.get("display_name", safe_name),
        version=base_meta.get("version", "1.0.0"),
        description=base_meta.get("description", ""),
        learned_from_sample_rules_only=base_meta.get("learned_from_sample_rules_only", True),
        default_aspect_ratio=base_meta.get("default_aspect_ratio", "9:16"),
        supported_aspect_ratios=base_meta.get("supported_aspect_ratios", ["9:16", "16:9", "1:1"]),
        pacing=pacing,
        structure=base_meta.get("structure", {}),
        broll_rules=base_meta.get("broll_rules", {}),
        retention_rules=base_meta.get("retention_rules", []),
        subtitle_rules=subtitle,
        transition_rules=transition,
        color_grading=color,
        audio_rules=audio,
    )


def save_profile(profiles_dir: Path, profile: EditingProfile, overwrite: bool = False) -> Path:
    """Persist an EditingProfile as 5 modular JSON files atomically with backup on overwrite."""
    safe_name = Path(profile.profile_name).name
    target_dir = profiles_dir / safe_name
    backup_dir: Path | None = None

    if target_dir.exists():
        if not overwrite:
            raise FileExistsError(f"Profile '{safe_name}' đã tồn tại. Truyền overwrite=True để cập nhật.")
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
        backup_dir = profiles_dir / "_backups" / f"{safe_name}_{stamp}"
        backup_dir.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(target_dir, backup_dir)
        logger.info("Backed up existing profile '%s' to %s", safe_name, backup_dir)

    target_dir.mkdir(parents=True, exist_ok=True)

    profile_meta = {
        "profile_name": profile.profile_name,
        "display_name": profile.display_name,
        "version": profile.version,
        "description": profile.description,
        "learned_from_sample_rules_only": True,
        "default_aspect_ratio": profile.default_aspect_ratio,
        "supported_aspect_ratios": profile.supported_aspect_ratios,
        "pacing": profile.pacing.model_dump(),
        "structure": profile.structure,
        "broll_rules": profile.broll_rules,
        "retention_rules": profile.retention_rules,
    }

    files_to_write = {
        "profile.json": profile_meta,
        "subtitle_rules.json": profile.subtitle_rules.model_dump(),
        "transition_rules.json": profile.transition_rules.model_dump(),
        "color_grading.json": profile.color_grading.model_dump(),
        "audio_rules.json": profile.audio_rules.model_dump(),
    }

    try:
        for fname, content in files_to_write.items():
            _write_text_atomic(
                target_dir / fname,
                json.dumps(content, indent=2, ensure_ascii=False),
            )
    except Exception:
        if backup_dir is not None and backup_dir.exists():
            shutil.rmtree(target_dir, ignore_errors=True)
            shutil.copytree(backup_dir, target_dir)
        raise

    logger.info("Saved Editing Profile '%s' to %s", safe_name, target_dir)
    return target_dir


def validate_profile_integrity(profiles_dir: Path, profile_name: str) -> dict[str, Any]:
    """Validate that all 5 files exist, pass Pydantic validation, and contain rules only."""
    safe_name = Path(profile_name).name
    profile_dir = profiles_dir / safe_name
    missing = [f for f in PROFILE_FILENAMES if not (profile_dir / f).exists()]
    if missing:
        return {
            "profile_name": safe_name,
            "valid": False,
            "missing_files": missing,
            "errors": [f"Thiếu file bắt buộc: {', '.join(missing)}"],
            "learned_from_sample_rules_only": False,
        }

    try:
        profile = load_profile(profiles_dir, safe_name)
    except Exception as exc:
        return {
            "profile_name": safe_name,
            "valid": False,
            "missing_files": [],
            "errors": [str(exc)],
            "learned_from_sample_rules_only": False,
        }

    return {
        "profile_name": profile.profile_name,
        "valid": True,
        "missing_files": [],
        "errors": [],
        "learned_from_sample_rules_only": bool(profile.learned_from_sample_rules_only),
        "files": list(PROFILE_FILENAMES),
    }


def list_profile_backups(profiles_dir: Path, profile_name: str) -> list[str]:
    """List available backup folder names for a profile sorted newest first."""
    safe_name = Path(profile_name).name
    backups_root = profiles_dir / "_backups"
    if not backups_root.exists():
        return []
    matches = [
        p.name
        for p in backups_root.iterdir()
        if p.is_dir() and p.name.startswith(f"{safe_name}_")
    ]
    matches.sort(reverse=True)
    return matches


def rollback_profile(profiles_dir: Path, profile_name: str, backup_name: str) -> Path:
    """Restore a saved backup snapshot into profiles/<profile_name>/ safely & atomically."""
    safe_name = Path(profile_name).name
    safe_backup = Path(backup_name).name
    if not safe_backup.startswith(f"{safe_name}_"):
        raise ValueError(
            f"Bản backup '{safe_backup}' không thuộc về profile '{safe_name}'."
        )
    backups_root = profiles_dir / "_backups"
    backup_dir = backups_root / safe_backup
    if not backup_dir.is_dir():
        raise ProfileNotFoundError(f"Không tìm thấy bản backup: {safe_backup}")

    # Validate backup integrity BEFORE touching the live profile directory
    load_profile(backups_root, safe_backup)

    target_dir = profiles_dir / safe_name
    staging_dir = profiles_dir / f".{safe_name}.rollback_tmp"
    prev_dir = profiles_dir / f".{safe_name}.rollback_prev"
    shutil.rmtree(staging_dir, ignore_errors=True)
    shutil.rmtree(prev_dir, ignore_errors=True)

    try:
        shutil.copytree(backup_dir, staging_dir)
        if target_dir.exists():
            target_dir.rename(prev_dir)
        staging_dir.rename(target_dir)
        shutil.rmtree(prev_dir, ignore_errors=True)
    except Exception:
        if not target_dir.exists() and prev_dir.exists():
            prev_dir.rename(target_dir)
        shutil.rmtree(staging_dir, ignore_errors=True)
        raise

    logger.info("Rolled back profile '%s' from backup '%s'", safe_name, safe_backup)
    return target_dir


def export_profile_yaml(profile: EditingProfile) -> str:
    """Serialize an EditingProfile to clean human-editable YAML."""
    return yaml.safe_dump(
        profile.model_dump(mode="json"),
        allow_unicode=True,
        sort_keys=False,
        default_flow_style=False,
    )


def import_profile_yaml(yaml_text: str) -> EditingProfile:
    """Parse YAML text into a validated EditingProfile."""
    parsed = yaml.safe_load(yaml_text)
    if not isinstance(parsed, dict):
        raise ValueError("Nội dung YAML phải là một mapping object hợp lệ.")
    profile = EditingProfile.model_validate(parsed)
    return sanitize_profile_rules(profile)


def _strip_sample_content_from_analysis(analysis_data: VideoAnalysisResult | dict[str, Any]) -> dict[str, Any]:
    """Remove raw sample video path, transcript text, and word-level sample dialogue."""
    if isinstance(analysis_data, VideoAnalysisResult):
        raw = analysis_data.model_dump(mode="json")
    else:
        raw = json.loads(json.dumps(analysis_data, ensure_ascii=False, default=str))

    raw.pop("video_path", None)
    audio = raw.get("audio")
    if isinstance(audio, dict):
        audio.pop("transcript_text", None)
        audio.pop("transcript_segments", None)
        audio.pop("words", None)
    editing = raw.get("editing")
    if isinstance(editing, dict):
        # Keep aggregated stats, drop per-scene absolute timestamps from sample
        editing.pop("scenes", None)
    visual = raw.get("visual")
    if isinstance(visual, dict):
        visual.pop("zoom_timestamps", None)
    return raw


def sanitize_profile_rules(
    profile: EditingProfile,
    forbidden_phrases: list[str] | None = None,
) -> EditingProfile:
    """Enforce Content vs. Style Separation across all 5 profile sections."""
    data = profile.model_dump(mode="json")
    data["learned_from_sample_rules_only"] = True

    # Ensure lut_file is null or generic basename, never a sample video/absolute local path
    lut = data.get("color_grading", {}).get("lut_file")
    if isinstance(lut, str) and (":" in lut or "/" in lut or "\\" in lut):
        data["color_grading"]["lut_file"] = Path(lut).name

    phrases = [p.strip() for p in (forbidden_phrases or []) if p and len(p.strip()) >= 4]

    def _scrub_text(val: str) -> str:
        # Remove Windows/Unix absolute file paths if leaked
        cleaned = re.sub(r"[A-Za-z]:\\[^\s\"']+|/(?:Users|home|tmp|var)/[^\s\"']+", "<local_path>", val)
        for phrase in phrases:
            if phrase.lower() in cleaned.lower():
                cleaned = re.sub(re.escape(phrase), "", cleaned, flags=re.IGNORECASE).strip()
        return cleaned

    def _walk(node: Any) -> Any:
        if isinstance(node, str):
            return _scrub_text(node)
        if isinstance(node, list):
            return [_walk(item) for item in node]
        if isinstance(node, dict):
            return {k: _walk(v) for k, v in node.items()}
        return node

    # Scrub free-text fields (description, retention_rules, structure, broll_rules)
    data["description"] = _scrub_text(str(data.get("description", "")))
    data["retention_rules"] = [r for r in _walk(data.get("retention_rules", [])) if r]
    data["structure"] = _walk(data.get("structure", {}))
    data["broll_rules"] = _walk(data.get("broll_rules", {}))
    return EditingProfile.model_validate(data)


class StyleLearner:
    """Extracts reusable editing rules from video analysis results (Day 4)."""

    def __init__(
        self,
        claude_client: ClaudeClient | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.claude_client = claude_client or ClaudeClient(settings=self.settings)

    def learn_from_analysis(
        self,
        profile_name: str,
        analysis_data: VideoAnalysisResult | dict[str, Any],
        *,
        display_name: str | None = None,
        description: str | None = None,
        use_claude: bool = True,
    ) -> EditingProfile:
        """Convert technical metrics into a reusable 5-part EditingProfile (no sample content)."""
        clean_name = re.sub(r"[^a-zA-Z0-9_-]+", "_", profile_name.strip()).strip("_") or "learned_style"
        if isinstance(analysis_data, VideoAnalysisResult):
            raw_dict = analysis_data.model_dump(mode="json")
        else:
            raw_dict = dict(analysis_data)

        forbidden: list[str] = []
        sample_path = str(raw_dict.get("video_path", "")).strip()
        if sample_path:
            forbidden.append(sample_path)
            forbidden.append(Path(sample_path).name)
        sample_transcript = str((raw_dict.get("audio") or {}).get("transcript_text", "")).strip()
        if len(sample_transcript) >= 8:
            forbidden.append(sample_transcript)

        sanitized_metrics = _strip_sample_content_from_analysis(raw_dict)

        profile: EditingProfile | None = None
        if use_claude and self.claude_client.is_configured():
            try:
                user_prompt = (
                    f"Hãy tạo EditingProfile với profile_name='{clean_name}', "
                    f"display_name='{display_name or clean_name}' từ các thông số kỹ thuật sau:\n"
                    + json.dumps(sanitized_metrics, indent=2, ensure_ascii=False)
                )
                learned_json = self.claude_client.request_structured_json(
                    STYLE_LEARNING_SYSTEM_PROMPT,
                    user_prompt,
                    max_tokens=3000,
                )
                learned_json["profile_name"] = clean_name
                if display_name:
                    learned_json["display_name"] = display_name
                if description:
                    learned_json["description"] = description
                learned_json["learned_from_sample_rules_only"] = True
                profile = EditingProfile.model_validate(learned_json)
            except (ClaudeClientError, Exception) as exc:
                logger.warning("Claude StyleLearner fallback to metric synthesis (%s).", exc)

        if profile is None:
            profile = self._synthesize_profile_from_metrics(
                profile_name=clean_name,
                display_name=display_name or clean_name.replace("_", " ").title(),
                description=description,
                metrics=sanitized_metrics,
            )

        return sanitize_profile_rules(profile, forbidden_phrases=forbidden)

    def _synthesize_profile_from_metrics(
        self,
        *,
        profile_name: str,
        display_name: str,
        description: str | None,
        metrics: dict[str, Any],
    ) -> EditingProfile:
        """Deterministic metric-to-rule synthesis when Claude API is off or unavailable."""
        meta = metrics.get("metadata") or {}
        visual = metrics.get("visual") or {}
        editing = metrics.get("editing") or {}
        audio = metrics.get("audio") or {}
        subtitle = metrics.get("subtitle") or {}

        ratio = str(meta.get("aspect_ratio") or visual.get("aspect_ratio") or "9:16")
        if ratio not in ("9:16", "16:9", "1:1"):
            ratio = "9:16" if (meta.get("height", 0) > meta.get("width", 0)) else "16:9"

        cpm = float(editing.get("cuts_per_minute") or 18.0)
        cpm_target = round(max(8.0, min(40.0, cpm if cpm > 0 else 18.0)), 1)
        avg_shot = float(editing.get("avg_shot_duration_sec") or round(60.0 / cpm_target, 2))
        avg_shot = round(max(1.0, min(8.0, avg_shot)), 2)
        min_shot = round(max(0.6, min(avg_shot * 0.5, float(editing.get("min_shot_duration_sec") or 0.9))), 2)
        max_shot = round(max(avg_shot + 1.0, min(8.0, float(editing.get("max_shot_duration_sec") or avg_shot * 1.8))), 2)

        zoom_per_min = float(visual.get("zoom_events_per_min") or 0.0)
        motion_level = str(visual.get("camera_motion_level") or "subtle")

        pacing = EditingPacing(
            cuts_per_minute_target=cpm_target,
            avg_shot_duration_sec=avg_shot,
            min_shot_duration_sec=min_shot,
            max_shot_duration_sec=max_shot,
            remove_silence=True,
            silence_threshold_db=-38.0,
            silence_min_duration_ms=280,
            silence_padding_ms=90,
        )

        # Subtitle rules
        est_pos = str(subtitle.get("estimated_position") or "lower_center_safe")
        if est_pos == "none":
            est_pos = "lower_center_safe"
        hl_colors = subtitle.get("highlight_colors") or []
        highlight_hex = hl_colors[0] if hl_colors else "#FFD400"
        wps = float(subtitle.get("estimated_wps") or 3.4)
        subtitle_rules = SubtitleRules(
            font_family="Montserrat-Bold",
            font_size_px_1080w=64 if ratio != "16:9" else 56,
            primary_color="#FFFFFF",
            highlight_color=highlight_hex if highlight_hex != "#FFFFFF" else "#FFD400",
            outline_color="#111111",
            outline_width_px=4,
            background_box=False,
            position=est_pos,
            margin_bottom_ratio=float(subtitle.get("margin_bottom_ratio") or 0.18),
            animation="pop_in_word_highlight" if cpm_target >= 15.0 else "clean_fade",
            max_words_per_line=int(subtitle.get("max_words_per_line_est") or 4),
            max_lines=2,
            highlight_keywords=True,
            reading_speed_wps_target=round(max(2.2, min(4.5, wps if wps > 0 else 3.4)), 2),
        )

        # Transition rules
        use_zoom = zoom_per_min >= 2.0 or motion_level == "dynamic"
        allowed_transitions: list[dict[str, Any]] = [
            {"type": "hard_cut", "weight": 0.65 if use_zoom else 0.85, "duration_ms": 0}
        ]
        if use_zoom:
            allowed_transitions.append(
                {"type": "zoom_punch", "weight": 0.25, "duration_ms": 180, "scale_factor": 1.12}
            )
        allowed_transitions.append({"type": "cross_dissolve", "weight": 0.10, "duration_ms": 200})

        transition_rules = TransitionRules(
            primary_cut_style="hard_cut",
            allowed_transitions=allowed_transitions,
            camera_movement={
                "dynamic_reframe": True,
                "subtle_ken_burns_zoom": motion_level != "static",
                "zoom_range": [1.0, 1.12 if use_zoom else 1.06],
            },
            cut_on_beat=bool(float(audio.get("estimated_bpm") or 0.0) >= 70.0),
        )

        # Color grading rules calibrated gently toward sample tone
        tone = str(visual.get("color_tone_label") or "neutral")
        avg_b = float(visual.get("avg_brightness") or 0.5)
        avg_c = float(visual.get("avg_contrast") or 0.45)
        avg_s = float(visual.get("avg_saturation") or 0.45)

        color_grading = ColorGradingRules(
            style_label=f"{tone}_learned",
            brightness=round(max(-0.15, min(0.15, (avg_b - 0.5) * 0.2)), 3),
            contrast=round(max(0.95, min(1.25, 1.0 + max(0.0, avg_c - 0.4) * 0.35)), 3),
            saturation=round(max(0.95, min(1.30, 1.0 + max(0.0, avg_s - 0.35) * 0.4)), 3),
            gamma=1.0,
            temperature_shift=4.0 if tone == "warm" else (-4.0 if tone == "cool" else 0.0),
            sharpen_amount=0.2,
            lut_file=None,
        )

        # Audio rules
        raw_lufs = float(audio.get("loudness_lufs") or -14.0)
        target_lufs = round(max(-18.0, min(-12.0, raw_lufs if -24.0 <= raw_lufs <= -10.0 else -14.0)), 1)
        bpm = float(audio.get("estimated_bpm") or 0.0)
        mood_tags = ["upbeat", "modern"] if bpm >= 105 else ["clean", "ambient"]

        audio_rules = AudioRules(
            target_voice_lufs=target_lufs,
            bgm_enabled=True,
            bgm_mood_tags=mood_tags,
            bgm_base_volume_db=-18.0,
            ducking={
                "enabled": True,
                "threshold_db": -30.0,
                "reduction_db": -round(max(8.0, min(14.0, float(audio.get("ducking_strength_db") or 10.0))), 1),
                "attack_ms": 80,
                "release_ms": 280,
            },
            fade_in_ms=350,
            fade_out_ms=550,
            sfx_triggers={"on_hook_start": "whoosh_impact", "on_keyword_pop": "soft_pop"},
            sync_cuts_to_beat=bool(bpm >= 70.0),
        )

        auto_desc = description or (
            f"Phong cách học từ thông số kỹ thuật (nhịp {cpm_target} cuts/phút, "
            f"tông màu {tone}, tỷ lệ {ratio}) — tách biệt hoàn toàn khỏi nội dung video mẫu."
        )

        return EditingProfile(
            profile_name=profile_name,
            display_name=display_name,
            version="1.0.0",
            description=auto_desc,
            learned_from_sample_rules_only=True,
            default_aspect_ratio=ratio,
            supported_aspect_ratios=["9:16", "16:9", "1:1"],
            pacing=pacing,
            structure={
                "hook_duration_sec": 3.0,
                "hook_strategy": "extract_highest_impact_statement_with_zoom_punch",
                "main_content_pattern_interrupt_sec": round(max(2.5, avg_shot * 1.8), 2),
                "ending_cta_duration_sec": 2.5,
            },
            broll_rules={
                "enabled": True,
                "max_coverage_ratio": 0.3,
                "trigger_on": ["concrete_object", "action_verb", "statistic_or_metric"],
            },
            retention_rules=[
                f"Không để khung hình tĩnh quá {max_shot} giây",
                "Loại bỏ khoảng lặng dài hơn 280ms nhưng giữ 90ms thở tự nhiên",
                "Tăng nhẹ zoom hoặc nhấn phụ đề tại các từ khóa quan trọng khi tốc độ nói đủ nhanh",
            ],
            subtitle_rules=subtitle_rules,
            transition_rules=transition_rules,
            color_grading=color_grading,
            audio_rules=audio_rules,
        )

    def learn_and_save_profile(
        self,
        profiles_dir: Path,
        profile_name: str,
        analysis_data: VideoAnalysisResult | dict[str, Any],
        *,
        display_name: str | None = None,
        description: str | None = None,
        overwrite: bool = False,
        use_claude: bool = True,
    ) -> tuple[EditingProfile, Path]:
        """Learn reusable rules from analysis and persist as a 5-file profile."""
        profile = self.learn_from_analysis(
            profile_name=profile_name,
            analysis_data=analysis_data,
            display_name=display_name,
            description=description,
            use_claude=use_claude,
        )
        saved_dir = save_profile(profiles_dir, profile, overwrite=overwrite)
        return profile, saved_dir
