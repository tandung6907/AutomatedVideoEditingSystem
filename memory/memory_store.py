"""Persistent Memory Store (Day 4): User preferences, run history, and asset mappings."""

from __future__ import annotations

import json
import logging
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

_ASSET_EXTS = {
    "bgm": {".mp3", ".wav", ".aac", ".m4a", ".ogg", ".flac"},
    "sfx": {".mp3", ".wav", ".aac", ".ogg"},
    "broll": {".mp4", ".mov", ".mkv", ".webm"},
    "fonts": {".ttf", ".otf", ".ttc"},
}


class MemoryStore:
    """Manages persistent structured memory files inside memory/."""

    def __init__(self, memory_dir: Path, assets_dir: Path | None = None) -> None:
        self.memory_dir = Path(memory_dir)
        self.assets_dir = Path(assets_dir) if assets_dir is not None else None
        self.memory_dir.mkdir(parents=True, exist_ok=True)
        self.preferences_path = self.memory_dir / "preferences.json"
        self.run_history_path = self.memory_dir / "run_history.json"
        self.asset_mappings_path = self.memory_dir / "asset_mappings.json"

    def _read_json(self, path: Path, default: Any) -> Any:
        if not path.exists():
            return default
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning("Failed to parse memory file %s: %s", path.name, exc)
            return default

    def _write_json_atomic(self, path: Path, payload: Any) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(f".{path.name}.tmp")
        tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, path)

    # ------------------------------------------------------------------
    # Preferences (Feedback & Refined Editing Rules)
    # ------------------------------------------------------------------
    def list_preferences(self, profile_name: str | None = None) -> list[dict[str, Any]]:
        """Return stored preferences, optionally filtered to global + profile-specific rules."""
        data = self._read_json(self.preferences_path, {"preferences": []})
        items = data.get("preferences", [])
        if not isinstance(items, list):
            return []
        if profile_name is None:
            return items
        return [
            item
            for item in items
            if item.get("profile_name") in (None, "", profile_name)
        ]

    def add_preference(
        self,
        rule_text: str,
        *,
        category: str = "general",
        profile_name: str | None = None,
        source: str = "user",
    ) -> dict[str, Any]:
        """Persist a new editing preference or feedback refinement rule."""
        cleaned = rule_text.strip()
        if not cleaned:
            raise ValueError("Nội dung quy tắc preference không được để trống.")

        data = self._read_json(self.preferences_path, {"preferences": []})
        items = data.get("preferences", [])
        if not isinstance(items, list):
            items = []

        entry = {
            "id": uuid.uuid4().hex[:10],
            "rule_text": cleaned,
            "category": category.strip() or "general",
            "profile_name": profile_name.strip() if profile_name and profile_name.strip() else None,
            "source": source,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        items.insert(0, entry)
        data["preferences"] = items[:100]
        data["updated_at"] = datetime.now(timezone.utc).isoformat()
        self._write_json_atomic(self.preferences_path, data)
        return entry

    def remove_preference(self, pref_id: str) -> bool:
        """Delete a preference by ID; returns True if removed."""
        data = self._read_json(self.preferences_path, {"preferences": []})
        items = data.get("preferences", [])
        if not isinstance(items, list):
            return False
        kept = [item for item in items if item.get("id") != pref_id]
        if len(kept) == len(items):
            return False
        data["preferences"] = kept
        data["updated_at"] = datetime.now(timezone.utc).isoformat()
        self._write_json_atomic(self.preferences_path, data)
        return True

    # ------------------------------------------------------------------
    # Run History
    # ------------------------------------------------------------------
    def record_run(
        self,
        *,
        run_type: str,
        profile_name: str,
        input_name: str,
        output_path: str,
        aspect_ratio: str,
        status: str,
        metrics: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Append a completed learning/planning/render run to persistent history."""
        data = self._read_json(self.run_history_path, {"runs": []})
        runs = data.get("runs", [])
        if not isinstance(runs, list):
            runs = []

        entry = {
            "id": uuid.uuid4().hex[:10],
            "run_type": run_type,
            "profile_name": profile_name,
            "input_name": input_name,
            "output_path": output_path,
            "aspect_ratio": aspect_ratio,
            "status": status,
            "metrics": metrics or {},
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        runs.insert(0, entry)
        data["runs"] = runs[:100]
        data["updated_at"] = datetime.now(timezone.utc).isoformat()
        self._write_json_atomic(self.run_history_path, data)
        return entry

    def list_runs(self, limit: int = 20) -> list[dict[str, Any]]:
        """Return recent editing/learning runs newest first."""
        data = self._read_json(self.run_history_path, {"runs": []})
        runs = data.get("runs", [])
        return runs[:limit] if isinstance(runs, list) else []

    # ------------------------------------------------------------------
    # Asset Scanning & Semantic Mapping
    # ------------------------------------------------------------------
    def scan_local_assets(self) -> dict[str, list[dict[str, Any]]]:
        """Inventory local assets under assets/bgm, assets/sfx, assets/broll, assets/fonts."""
        inventory: dict[str, list[dict[str, Any]]] = {k: [] for k in _ASSET_EXTS}
        if self.assets_dir is None or not self.assets_dir.exists():
            return inventory

        for kind, exts in _ASSET_EXTS.items():
            folder = self.assets_dir / kind
            if not folder.is_dir():
                continue
            for entry in sorted(folder.rglob("*")):
                if not entry.is_file() or entry.name.startswith("."):
                    continue
                if entry.suffix.lower() not in exts:
                    continue
                tokens = [
                    tok
                    for tok in entry.stem.lower().replace("-", "_").split("_")
                    if tok
                ]
                inventory[kind].append(
                    {
                        "name": entry.name,
                        "relative_path": str(entry.relative_to(self.assets_dir)).replace("\\", "/"),
                        "tags": tokens,
                        "size_bytes": entry.stat().st_size,
                    }
                )
        return inventory

    def save_asset_mapping(self, tag: str, kind: str, relative_path: str) -> dict[str, Any]:
        """Save an explicit keyword/mood -> local asset mapping into memory/asset_mappings.json."""
        data = self._read_json(self.asset_mappings_path, {"mappings": []})
        mappings = data.get("mappings", [])
        if not isinstance(mappings, list):
            mappings = []

        record = {
            "tag": tag.strip().lower(),
            "kind": kind.strip().lower(),
            "relative_path": relative_path.strip(),
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        mappings = [
            m
            for m in mappings
            if not (m.get("tag") == record["tag"] and m.get("kind") == record["kind"])
        ]
        mappings.insert(0, record)
        data["mappings"] = mappings
        self._write_json_atomic(self.asset_mappings_path, data)
        return record

    def suggest_assets(
        self,
        mood_tags: list[str] | None = None,
        broll_keywords: list[str] | None = None,
    ) -> dict[str, list[dict[str, Any]]]:
        """Match local BGM/SFX/B-roll assets against mood tags and B-roll keywords."""
        inventory = self.scan_local_assets()
        saved = self._read_json(self.asset_mappings_path, {"mappings": []}).get("mappings", [])
        mood_set = {m.strip().lower() for m in (mood_tags or []) if m.strip()}
        kw_set = {k.strip().lower() for k in (broll_keywords or []) if k.strip()}

        def _score(item: dict[str, Any], targets: set[str], kind: str) -> int:
            tags = set(item.get("tags", []))
            score = len(tags & targets) * 2
            for t in targets:
                if t in item["name"].lower():
                    score += 1
            for m in saved:
                if m.get("kind") == kind and m.get("relative_path") == item["relative_path"] and m.get("tag") in targets:
                    score += 5
            return score

        bgm_ranked = sorted(
            inventory["bgm"],
            key=lambda it: _score(it, mood_set, "bgm"),
            reverse=True,
        )
        broll_ranked = sorted(
            inventory["broll"],
            key=lambda it: _score(it, kw_set, "broll"),
            reverse=True,
        )
        return {
            "bgm": bgm_ranked[:5],
            "sfx": inventory["sfx"][:10],
            "broll": broll_ranked[:8],
            "fonts": inventory["fonts"][:10],
        }
