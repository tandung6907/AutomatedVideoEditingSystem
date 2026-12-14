"""Media retention & TTL cleanup utility for user input/output and temporary files."""

from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


def purge_expired_media(
    directories: list[Path],
    *,
    max_age_days: int = 14,
    now_ts: float | None = None,
) -> dict[str, Any]:
    """Delete media artifacts older than `max_age_days` and orphaned `.tmp` files (preserving .gitkeep)."""
    cutoff = (now_ts if now_ts is not None else time.time()) - max(1, int(max_age_days)) * 86400.0
    deleted_files: list[str] = []
    freed_bytes = 0

    for root in directories:
        root_path = Path(root)
        if not root_path.is_dir():
            continue
        for entry in root_path.rglob("*"):
            if not entry.is_file() or entry.name == ".gitkeep":
                continue
            try:
                stat = entry.stat()
            except OSError:
                continue
            is_temp = entry.name.startswith(".") and entry.name.endswith(".tmp")
            if is_temp or stat.st_mtime < cutoff:
                try:
                    entry.unlink()
                    deleted_files.append(str(entry))
                    freed_bytes += stat.st_size
                except OSError as exc:
                    logger.debug("Skipping retention cleanup for %s: %s", entry, exc)

    return {
        "deleted_count": len(deleted_files),
        "freed_bytes": freed_bytes,
        "deleted_files": deleted_files,
        "max_age_days": max_age_days,
    }
