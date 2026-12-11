"""Claude API client wrapper with retry, structured JSON parsing, and API key protection."""

from __future__ import annotations

import json
import logging
import re
import time
from typing import Any

from config.settings import Settings, get_settings

logger = logging.getLogger(__name__)


class ClaudeClientError(RuntimeError):
    """Raised when Claude API configuration or invocation fails."""


def _extract_json_object(raw_text: str) -> dict[str, Any]:
    """Parse a JSON object from raw model output or fenced markdown blocks."""
    cleaned = raw_text.strip()
    if not cleaned:
        raise ClaudeClientError("Claude trả về nội dung rỗng.")

    # Strip ```json ... ``` fences if present
    fence_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, flags=re.DOTALL | re.IGNORECASE)
    if fence_match:
        cleaned = fence_match.group(1).strip()

    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    # Fallback: locate outermost braces
    first = cleaned.find("{")
    last = cleaned.rfind("}")
    if first != -1 and last > first:
        try:
            parsed = json.loads(cleaned[first : last + 1])
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError as exc:
            raise ClaudeClientError(f"Không parse được JSON từ Claude: {exc}") from exc

    raise ClaudeClientError("Phản hồi của Claude không chứa JSON object hợp lệ.")


class ClaudeClient:
    """Thin, safe wrapper around the Anthropic Python SDK with retry & usage tracking."""

    def __init__(
        self,
        settings: Settings | None = None,
        client_factory: Any | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._client_factory = client_factory
        self.last_usage: dict[str, Any] = {}

    def is_configured(self) -> bool:
        """Return True if a non-placeholder API key is present."""
        key = self.settings.anthropic_api_key.strip()
        return bool(key) and key != "your_anthropic_api_key_here"

    def _build_anthropic_client(self) -> Any:
        if self._client_factory is not None:
            return self._client_factory(api_key=self.settings.anthropic_api_key)
        import anthropic

        return anthropic.Anthropic(api_key=self.settings.anthropic_api_key)

    def request_structured_json(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        max_tokens: int = 4096,
        max_retries: int = 3,
        temperature: float = 0.2,
    ) -> dict[str, Any]:
        """Send a structured planning/learning request to Claude API with exponential backoff."""
        if not self.is_configured():
            raise ClaudeClientError(
                "ANTHROPIC_API_KEY chưa được cấu hình hợp lệ trong file .env."
            )

        client = self._build_anthropic_client()
        last_error: Exception | None = None

        for attempt in range(1, max(1, max_retries) + 1):
            started = time.perf_counter()
            try:
                response = client.messages.create(
                    model=self.settings.claude_model,
                    max_tokens=max_tokens,
                    temperature=temperature,
                    system=system_prompt,
                    messages=[{"role": "user", "content": user_prompt}],
                )
                latency_ms = round((time.perf_counter() - started) * 1000.0, 2)

                text_parts: list[str] = []
                for block in getattr(response, "content", []) or []:
                    block_text = getattr(block, "text", None)
                    if block_text:
                        text_parts.append(block_text)
                    elif isinstance(block, dict) and block.get("text"):
                        text_parts.append(str(block["text"]))

                parsed = _extract_json_object("\n".join(text_parts))
                usage = getattr(response, "usage", None)
                self.last_usage = {
                    "model": self.settings.claude_model,
                    "input_tokens": getattr(usage, "input_tokens", 0) if usage else 0,
                    "output_tokens": getattr(usage, "output_tokens", 0) if usage else 0,
                    "latency_ms": latency_ms,
                }
                logger.info(
                    "Claude structured JSON ok (model=%s, in=%s, out=%s, latency=%.1fms)",
                    self.settings.claude_model,
                    self.last_usage["input_tokens"],
                    self.last_usage["output_tokens"],
                    latency_ms,
                )
                return parsed
            except ClaudeClientError:
                raise
            except Exception as exc:
                last_error = exc
                status_code = getattr(exc, "status_code", None)
                retryable = status_code in (429, 500, 502, 503, 529) or isinstance(
                    exc, (TimeoutError, ConnectionError)
                )
                if not retryable and attempt >= 2:
                    break
                if attempt < max_retries:
                    delay = min(8.0, 0.75 * (2 ** (attempt - 1)))
                    logger.warning(
                        "Claude API attempt %d/%d failed (%s); retrying in %.2fs",
                        attempt,
                        max_retries,
                        type(exc).__name__,
                        delay,
                    )
                    time.sleep(delay)

        raise ClaudeClientError(f"Gọi Claude API thất bại sau {max_retries} lần thử: {last_error}")
