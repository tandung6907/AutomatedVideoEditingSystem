"""One-Time Style Learning & 5-file Editing Profile persistence."""

from __future__ import annotations

import json
import logging
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from core.schemas import (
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


class ProfileNotFoundError(FileNotFoundError):
    """Raised when an Editing Profile directory or required file is missing."""


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def list_profiles(profiles_dir: Path) -> list[dict[str, Any]]:
    """Discover and summarize all valid Editing Profiles on disk."""
    if not profiles_dir.exists():
        return []

    summaries: list[dict[str, Any]] = []
    for entry in sorted(profiles_dir.iterdir(), key=lambda p: p.name.lower()):
        if not entry.is_dir():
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
    """Persist an EditingProfile as 5 modular JSON files with backup on overwrite."""
    safe_name = Path(profile.profile_name).name
    target_dir = profiles_dir / safe_name

    if target_dir.exists():
        if not overwrite:
            raise FileExistsError(f"Profile '{safe_name}' đã tồn tại. Truyền overwrite=True để cập nhật.")
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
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

    for fname, content in files_to_write.items():
        (target_dir / fname).write_text(
            json.dumps(content, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    logger.info("Saved Editing Profile '%s' to %s", safe_name, target_dir)
    return target_dir


class StyleLearner:
    """Extracts reusable editing rules from video analysis results (Phase 3)."""

    def learn_from_analysis(self, profile_name: str, analysis_data: dict[str, Any]) -> EditingProfile:
        """Convert technical metrics into a reusable EditingProfile (Phase 3 implementation)."""
        raise NotImplementedError("Phase 3: StyleLearner.learn_from_analysis will call Claude API.")
