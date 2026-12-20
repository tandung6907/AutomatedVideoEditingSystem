"""Local Claude Pro CLI bridge (`claude -p`) for zero-API-cost Web AI video editing."""

from __future__ import annotations

import json
import logging
import shutil
import subprocess
from pathlib import Path
from typing import Any, Callable

from claude_integration.claude_client import ClaudeClientError, _extract_json_object
from config.settings import Settings, get_settings
from core.quick_editor import SUPPORTED_OPERATIONS

logger = logging.getLogger(__name__)

ALLOWED_WEB_AI_OPERATIONS: tuple[str, ...] = tuple(
    op for op in SUPPORTED_OPERATIONS if op != "concat"
)


class LocalClaudeCLIError(RuntimeError):
    """Raised when local Claude CLI invocation, authentication, or output parsing fails."""


def resolve_claude_bin(settings: Settings | None = None) -> str | None:
    """Resolve the `claude` CLI executable from config, PATH, or standard user bin paths."""
    cfg = settings or get_settings()
    configured = (cfg.claude_cli_bin or "").strip()
    if configured:
        cand = Path(configured).expanduser()
        if cand.is_file():
            return str(cand.resolve())
        found = shutil.which(configured)
        if found:
            return found

    found_default = shutil.which("claude")
    if found_default:
        return found_default

    home = Path.home()
    for candidate in (
        home / ".local" / "bin" / "claude.exe",
        home / ".local" / "bin" / "claude",
    ):
        if candidate.is_file():
            return str(candidate.resolve())
    return None


class LocalClaudeCLIBridge:
    """Invokes the locally authenticated Claude Code CLI (`claude -p`) for the Web Studio."""

    def __init__(
        self,
        settings: Settings | None = None,
        runner: Callable[..., subprocess.CompletedProcess[str]] | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._runner = runner or subprocess.run

    def get_status(self) -> dict[str, Any]:
        """Return availability and Claude Pro authentication status of the local `claude` CLI."""
        enabled = bool(self.settings.claude_cli_enabled)
        binary = resolve_claude_bin(self.settings)
        if not enabled:
            return {
                "enabled": False,
                "available": bool(binary),
                "binary": binary,
                "logged_in": False,
                "auth_method": "disabled",
                "ready": False,
                "hint": "CLAUDE_CLI_ENABLED đang tắt trong .env.",
            }
        if not binary:
            return {
                "enabled": True,
                "available": False,
                "binary": None,
                "logged_in": False,
                "auth_method": "missing",
                "ready": False,
                "hint": "Chưa tìm thấy Claude Code CLI (`claude`). Hãy cài đặt rồi chạy `claude auth login`.",
            }

        try:
            proc = self._runner(
                [binary, "auth", "status"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=10,
            )
            raw = (proc.stdout or "").strip()
            data = json.loads(raw) if raw else {}
            logged_in = bool(data.get("loggedIn", False))
            auth_method = str(data.get("authMethod") or "none")
            hint = (
                "Đã kết nối gói Claude Pro local (0đ phí API)."
                if logged_in
                else "Mở terminal chạy 'claude auth login' 1 lần để đăng nhập gói Claude Pro."
            )
            return {
                "enabled": True,
                "available": True,
                "binary": binary,
                "logged_in": logged_in,
                "auth_method": auth_method,
                "ready": logged_in,
                "hint": hint,
            }
        except Exception as exc:
            logger.debug("claude auth status check failed: %s", exc)
            return {
                "enabled": True,
                "available": True,
                "binary": binary,
                "logged_in": False,
                "auth_method": "unknown",
                "ready": False,
                "hint": "Mở terminal chạy 'claude auth login' 1 lần để đăng nhập gói Claude Pro.",
            }

    def _load_skill_guide(self) -> str:
        skill_path = self.settings.base_dir / ".claude" / "skills" / "video-edit" / "SKILL.md"
        if skill_path.is_file():
            try:
                return skill_path.read_text(encoding="utf-8")[:6000]
            except OSError:
                return ""
        return ""

    def _build_system_prompt(
        self,
        *,
        video_info: dict[str, Any],
        available_bgm: list[str],
        available_fonts: list[str],
        target_aspect_ratio: str,
    ) -> str:
        skill_guide = self._load_skill_guide()
        compact_info = {
            "file": Path(str(video_info.get("file", ""))).name,
            "duration_sec": video_info.get("duration_sec"),
            "has_audio": video_info.get("has_audio"),
            "video": video_info.get("video"),
            "audio": video_info.get("audio"),
        }
        return (
            "Bạn là Trợ lý Đạo diễn Video AI chạy trên máy cục bộ, tuân thủ skill `video-edit`.\n"
            "Nhiệm vụ: chuyển yêu cầu tiếng Việt của người dùng thành JSON kế hoạch thực thi tuần tự các lệnh `QuickVideoEditor`.\n\n"
            f"THÔNG SỐ VIDEO ĐẦU VÀO:\n{json.dumps(compact_info, ensure_ascii=False)}\n"
            f"TỶ LỆ MỤC TIÊU ĐANG CHỌN TRÊN STUDIO: {target_aspect_ratio}\n"
            f"NHẠC NỀN CÓ SẴN TRONG assets/bgm/: {json.dumps(available_bgm, ensure_ascii=False)}\n"
            f"FONT CÓ SẴN TRONG assets/fonts/: {json.dumps(available_fonts, ensure_ascii=False)}\n\n"
            "QUY TẮC BẮT BUỘC:\n"
            f"1. Chỉ được dùng `operation` trong danh sách: {', '.join(ALLOWED_WEB_AI_OPERATIONS)}.\n"
            "2. Thông số `params` chuẩn cho từng operation:\n"
            "   - `cut`: {\"start\": float, \"end\": float|null}\n"
            "   - `speed`: {\"factor\": float} (ví dụ 1.25 hoặc 0.8)\n"
            "   - `resize`: {\"preset\": \"9:16\"|\"16:9\"|\"1:1\"|\"4:5\"|\"720p\"|\"1080p\", \"mode\": \"crop\"|\"pad\"}\n"
            "   - `text`: {\"text\": str, \"position\": \"top\"|\"center\"|\"bottom\", \"size\": 48, \"color\": \"white\", \"start\": float|null, \"end\": float|null}\n"
            "   - `watermark`: {\"image\": \"<tên file ảnh trong thư mục user>\", \"position\": \"top-left\"|\"top-right\"|\"bottom-left\"|\"bottom-right\", \"scale\": 0.15, \"opacity\": 0.8}\n"
            "   - `music`: {\"audio\": \"<tên file trong assets/bgm/>\", \"volume\": 0.2}\n"
            "   - `remove-silence`: {\"noise\": -30.0, \"min_silence\": 0.6, \"pad\": 0.15}\n"
            "   - `transcribe`: {\"lang\": \"vi\"|null, \"model\": \"small\"}\n"
            "   - `subtitles`: {\"srt\": \"__PREV_SRT__\", \"size\": 22}\n"
            "   - `compress`: {\"crf\": 28}\n"
            "   - `audio`: {}\n"
            "3. Nếu người dùng yêu cầu tạo và gắn phụ đề tự động: xuất 2 bước liên tiếp:\n"
            "   Bước 1 `transcribe`, Bước 2 `subtitles` với `\"srt\": \"__PREV_SRT__\"`.\n"
            "4. KHÔNG bịa đường dẫn ngoài `assets/` hoặc ngoài file người dùng có. Nếu yêu cầu mơ hồ (vd: 'làm sinh động hơn', 'cắt đoạn hay nhất' mà không cho mốc thời gian), trả `\"mode\": \"clarify\"` và `\"steps\": []`.\n"
            "5. BẮT BUỘC chỉ trả về DUY NHẤT 1 JSON object hợp lệ (không thêm giải thích ngoài JSON):\n"
            "{\n"
            "  \"mode\": \"execute\" | \"clarify\",\n"
            "  \"reply\": \"Tóm tắt ngắn gọn bằng tiếng Việt\",\n"
            "  \"assumptions\": [\"Giả định nếu có\"],\n"
            "  \"steps\": [{\"operation\": \"...\", \"params\": {...}}]\n"
            "}\n\n"
            f"TÀI LIỆU SKILL `video-edit` THAM KHẢO:\n{skill_guide}"
        )

    def plan_quick_edit(
        self,
        prompt: str,
        video_info: dict[str, Any],
        *,
        available_bgm: list[str] | tuple[str, ...] = (),
        available_fonts: list[str] | tuple[str, ...] = (),
        target_aspect_ratio: str = "9:16",
    ) -> dict[str, Any]:
        """Ask local Claude Pro CLI (`claude -p`) to convert a Vietnamese prompt into quick-edit steps."""
        cleaned_prompt = (prompt or "").strip()
        if not cleaned_prompt:
            raise LocalClaudeCLIError("Vui lòng nhập yêu cầu chỉnh sửa video.")
        if not self.settings.claude_cli_enabled:
            raise LocalClaudeCLIError("CLAUDE_CLI_ENABLED đang bị tắt trong cấu hình.")

        binary = resolve_claude_bin(self.settings)
        if not binary:
            raise LocalClaudeCLIError(
                "Không tìm thấy Claude Code CLI (`claude`). Hãy cài đặt rồi chạy `claude auth login`."
            )

        system_prompt = self._build_system_prompt(
            video_info=video_info,
            available_bgm=list(available_bgm),
            available_fonts=list(available_fonts),
            target_aspect_ratio=target_aspect_ratio,
        )

        cmd = [
            binary,
            "-p",
            "--output-format",
            "text",
            "--no-session-persistence",
            "--tools",
            "",
            "--system-prompt",
            system_prompt,
        ]
        try:
            proc = self._runner(
                cmd,
                input=cleaned_prompt,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=max(15, int(self.settings.claude_cli_timeout_sec)),
            )
        except subprocess.TimeoutExpired as exc:
            raise LocalClaudeCLIError(
                f"Claude CLI phản hồi quá thời gian ({self.settings.claude_cli_timeout_sec}s)."
            ) from exc
        except OSError as exc:
            raise LocalClaudeCLIError(f"Không thể khởi chạy Claude CLI: {exc}") from exc

        combined = f"{proc.stdout or ''}\n{proc.stderr or ''}".strip()
        if proc.returncode != 0:
            lowered = combined.lower()
            if any(k in lowered for k in ("not logged in", "auth login", "unauthorized", "login", "authenticate")):
                raise LocalClaudeCLIError(
                    "Claude CLI chưa đăng nhập. Hãy mở terminal chạy 'claude auth login' bằng tài khoản Claude Pro rồi thử lại."
                )
            raise LocalClaudeCLIError(
                f"Claude CLI thất bại (mã {proc.returncode}): {combined[-600:]}"
            )

        try:
            parsed = _extract_json_object(proc.stdout or "")
        except ClaudeClientError as exc:
            raise LocalClaudeCLIError(f"Claude CLI không trả về JSON kế hoạch hợp lệ: {exc}") from exc

        mode = str(parsed.get("mode") or "execute").strip().lower()
        if mode not in ("execute", "clarify"):
            mode = "execute"

        raw_steps = parsed.get("steps") or []
        if not isinstance(raw_steps, list):
            raise LocalClaudeCLIError("Trường 'steps' từ Claude CLI phải là danh sách.")

        normalized_steps: list[dict[str, Any]] = []
        for idx, item in enumerate(raw_steps, 1):
            if not isinstance(item, dict):
                raise LocalClaudeCLIError(f"Bước #{idx} không đúng định dạng object.")
            op = str(item.get("operation") or "").strip().lower()
            if op not in ALLOWED_WEB_AI_OPERATIONS:
                raise LocalClaudeCLIError(
                    f"Claude CLI đề xuất thao tác không hợp lệ hoặc không hỗ trợ ở chế độ 1 video: '{op}'."
                )
            params = item.get("params") if item.get("params") is not None else {}
            if not isinstance(params, dict):
                raise LocalClaudeCLIError(f"Tham số 'params' của bước #{idx} ({op}) phải là object.")
            normalized_steps.append({"operation": op, "params": params})

        assumptions = parsed.get("assumptions") or []
        if not isinstance(assumptions, list):
            assumptions = [str(assumptions)]

        return {
            "mode": mode,
            "reply": str(parsed.get("reply") or "").strip() or "Đã lập kế hoạch chỉnh sửa video.",
            "assumptions": [str(a) for a in assumptions if str(a).strip()],
            "steps": normalized_steps,
        }
