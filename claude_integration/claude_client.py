"""Claude API client wrapper with retry, structured JSON parsing, usage tracking, and API key redaction."""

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


def _redact_api_key(text: str, api_key: str) -> str:
    """Ensure API keys never leak into exceptions or log strings."""
    cleaned = str(text or "")
    key = (api_key or "").strip()
    if key and len(key) >= 6:
        cleaned = cleaned.replace(key, "[REDACTED_API_KEY]")
    cleaned = re.sub(r"sk-ant-[a-zA-Z0-9_-]{8,}", "[REDACTED_API_KEY]", cleaned)
    return cleaned


def _extract_json_object(raw_text: str) -> dict[str, Any]:
    """Parse a JSON object from raw model output or fenced markdown blocks."""
    cleaned = raw_text.strip()
    if not cleaned:
        raise ClaudeClientError("Claude trả về nội dung rỗng.")

    fence_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, flags=re.DOTALL | re.IGNORECASE)
    if fence_match:
        cleaned = fence_match.group(1).strip()

    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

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
    """Thin, safe wrapper around the Anthropic Python SDK with retry, usage tracking, and redaction."""

    def __init__(
        self,
        settings: Settings | None = None,
        client_factory: Any | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._client_factory = client_factory
        self.last_usage: dict[str, Any] = {}
        self._usage_totals: dict[str, Any] = {
            "requests": 0,
            "input_tokens": 0,
            "output_tokens": 0,
            "total_latency_ms": 0.0,
        }

    def is_configured(self) -> bool:
        """Return True if a non-placeholder API key is present."""
        key = self.settings.anthropic_api_key.strip()
        return bool(key) and key != "your_anthropic_api_key_here"

    def get_usage_summary(self) -> dict[str, Any]:
        """Return cumulative Claude API token and latency metrics."""
        return {
            **self._usage_totals,
            "total_latency_ms": round(float(self._usage_totals["total_latency_ms"]), 2),
            "last_usage": dict(self.last_usage),
        }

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
        max_tokens: int = 16000,
        max_retries: int = 3,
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
                    # No temperature/top_p/top_k: current Claude models (Sonnet 5.x, Haiku 5.5,
                    # Opus 5.x) reject sampling parameters with HTTP 400. max_tokens leaves room
                    # for adaptive thinking before the JSON answer.
                    max_tokens=max_tokens,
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
                in_tokens = int(getattr(usage, "input_tokens", 0) or 0) if usage else 0
                out_tokens = int(getattr(usage, "output_tokens", 0) or 0) if usage else 0
                self.last_usage = {
                    "model": self.settings.claude_model,
                    "input_tokens": in_tokens,
                    "output_tokens": out_tokens,
                    "latency_ms": latency_ms,
                }
                self._usage_totals["requests"] += 1
                self._usage_totals["input_tokens"] += in_tokens
                self._usage_totals["output_tokens"] += out_tokens
                self._usage_totals["total_latency_ms"] += latency_ms
                logger.info(
                    "Claude structured JSON ok (model=%s, in=%s, out=%s, latency=%.1fms)",
                    self.settings.claude_model,
                    in_tokens,
                    out_tokens,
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

        safe_err = _redact_api_key(str(last_error or "Unknown error"), self.settings.anthropic_api_key)
        raise ClaudeClientError(f"Gọi Claude API thất bại sau {max_retries} lần thử: {safe_err}")
