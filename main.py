"""Main entry point to run the video_ai_editor FastAPI server and Web Dashboard."""

from __future__ import annotations

import sys
from pathlib import Path

import uvicorn

_ROOT = Path(__file__).resolve().parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from config.settings import get_settings


def main() -> None:
    """Start the FastAPI backend serving both REST APIs and the Frontend UI."""
    settings = get_settings()
    print("=" * 64)
    print("  AI Video Editing Automation (video_ai_editor)")
    print(f"  Web Dashboard (FE): http://{settings.api_host}:{settings.api_port}/")
    print(f"  Swagger Docs  (BE): http://{settings.api_host}:{settings.api_port}/docs")
    print("=" * 64)
    uvicorn.run(
        "api.server:app",
        host=settings.api_host,
        port=settings.api_port,
        log_level=settings.log_level.lower(),
    )


if __name__ == "__main__":
    main()
