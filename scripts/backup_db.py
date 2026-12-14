"""Automated SQLite / PostgreSQL database backup script with retention rotation."""

from __future__ import annotations

import argparse
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from config.settings import get_settings  # noqa: E402


def backup_database(output_dir: Path | None = None, *, keep_last: int = 10) -> Path:
    """Create a timestamped backup of the configured SQLite or PostgreSQL database."""
    settings = get_settings()
    dest_dir = Path(output_dir or (settings.base_dir / "backups"))
    dest_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    db_url = settings.resolved_database_url

    if db_url.startswith("sqlite:///"):
        src_path = Path(db_url[len("sqlite:///") :])
        if not src_path.is_file():
            raise FileNotFoundError(f"SQLite database not found: {src_path}")
        dest_file = dest_dir / f"framemint_sqlite_{stamp}.db"
        with sqlite3.connect(str(src_path)) as src_conn, sqlite3.connect(str(dest_file)) as dst_conn:
            src_conn.backup(dst_conn)
    else:
        dest_file = dest_dir / f"framemint_pg_{stamp}.sql"
        proc = subprocess.run(
            ["pg_dump", db_url, "-f", str(dest_file)],
            capture_output=True,
            text=True,
            timeout=180,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"pg_dump failed: {proc.stderr}")

    backups = sorted(
        [p for p in dest_dir.iterdir() if p.is_file() and p.name.startswith("framemint_")],
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    for old in backups[max(1, keep_last) :]:
        old.unlink(missing_ok=True)
    return dest_file


def main() -> None:
    parser = argparse.ArgumentParser(description="Framemint DB Backup Utility")
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument("--keep-last", type=int, default=10)
    args = parser.parse_args()
    out = backup_database(args.output_dir, keep_last=args.keep_last)
    print(f"Backup created: {out}")


if __name__ == "__main__":
    main()
