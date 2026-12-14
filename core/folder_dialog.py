"""Native OS Folder Picker (lazy subprocess Tkinter dialog) for local server Auto-Export setup."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


class FolderDialogError(RuntimeError):
    """Raised when a native GUI folder dialog cannot be opened (e.g., headless cloud server)."""


_TK_DIALOG_SCRIPT = """
import json
import sys
import tkinter as tk
from tkinter import filedialog

initial_dir = sys.argv[1] if len(sys.argv) > 1 else ""
title = sys.argv[2] if len(sys.argv) > 2 else "Chọn thư mục lưu video"

root = tk.Tk()
root.withdraw()
try:
    root.attributes("-topmost", True)
except Exception:
    pass
root.update()
chosen = filedialog.askdirectory(initialdir=initial_dir or None, title=title, mustexist=False)
root.destroy()
print(json.dumps({"selected": chosen or ""}))
"""


def open_native_folder_dialog(
    initial_dir: str | None = None,
    title: str = "Chọn thư mục lưu video",
) -> str | None:
    """Open an OS folder selection dialog in an isolated subprocess and return the chosen path or None."""
    init_arg = str(Path(initial_dir).expanduser()) if initial_dir and initial_dir.strip() else ""
    try:
        proc = subprocess.run(
            [sys.executable, "-c", _TK_DIALOG_SCRIPT, init_arg, title],
            capture_output=True,
            text=True,
            timeout=120,
        )
    except subprocess.TimeoutExpired as exc:
        raise FolderDialogError("Hộp thoại chọn thư mục đã hết thời gian chờ (120s).") from exc
    except OSError as exc:
        raise FolderDialogError(f"Không thể mở hộp thoại chọn thư mục trên máy chủ: {exc}") from exc

    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()
        raise FolderDialogError(
            "Máy chủ hiện không hỗ trợ hộp thoại GUI (ví dụ đang chạy trên Cloud headless). "
            f"Hãy dùng nút chọn thư mục trực tiếp trên trình duyệt. ({err[:180]})"
        )

    lines = [ln.strip() for ln in (proc.stdout or "").splitlines() if ln.strip()]
    if not lines:
        return None
    try:
        payload = json.loads(lines[-1])
        selected = str(payload.get("selected", "")).strip()
        return str(Path(selected).resolve()) if selected else None
    except json.JSONDecodeError:
        return None
