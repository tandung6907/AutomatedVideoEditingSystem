"""Main entry point to run the video_ai_editor FastAPI server and Web Dashboard."""

from __future__ import annotations

import argparse
import os
import sys
import threading
import webbrowser
from pathlib import Path

import uvicorn

_ROOT = Path(__file__).resolve().parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from config.settings import get_settings


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run AI Video Editing Automation server.")
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Do not automatically open the Web Dashboard in the default browser.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    """Start the FastAPI backend serving Auth (Register-first) and the Web Dashboard."""
    args = _parse_args(argv)
    settings = get_settings()
    start_url = f"http://{settings.api_host}:{settings.api_port}/"
    docs_url = f"http://{settings.api_host}:{settings.api_port}/docs"

    print("=" * 68)
    print("  AI Video Editing Automation (video_ai_editor)")
    print(f"  Trang khởi đầu (Đăng ký / Đăng nhập): {start_url}")
    print(f"  Swagger API Docs (BE):               {docs_url}")
    print(f"  SQLite Database:                     {settings.resolved_database_url}")
    print(f"  Admin mặc định:                      {settings.default_admin_username} / {settings.default_admin_password}")
    print("=" * 68)

    disable_browser = args.no_browser or os.getenv("NO_BROWSER", "").strip().lower() in ("1", "true", "yes")
    if not disable_browser:
        timer = threading.Timer(1.2, webbrowser.open, args=[start_url])
        timer.daemon = True
        timer.start()

    uvicorn.run(
        "api.server:app",
        host=settings.api_host,
        port=settings.api_port,
        log_level=settings.log_level.lower(),
    )


if __name__ == "__main__":
    main()
