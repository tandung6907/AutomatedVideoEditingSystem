#!/usr/bin/env python3
"""Bộ công cụ chỉnh sửa video bằng FFmpeg, dùng cho skill video-edit.

Wrapper mỏng trỏ vào `core.quick_editor` để dùng chung engine với MCP Server,
tự động fallback sang `imageio-ffmpeg` và `PyAV` trong `venv` nếu máy chưa cài
`ffmpeg`/`ffprobe` vào PATH.
"""

from __future__ import annotations

import sys
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[4]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from core.quick_editor import main  # noqa: E402

if __name__ == "__main__":
    main()
