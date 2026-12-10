"""Claude API client wrapper with retry and API key protection."""

from __future__ import annotations

import logging
from typing import Any

from config.settings import Settings, get_settings

logger = logging.getLogger(__name__)


class ClaudeClientError(RuntimeError):
    """Raised when Claude API configuration or invocation fails."""


class ClaudeClient:
    """Thin, safe wrapper around the Anthropic Python SDK."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def is_configured(self) -> bool:
        """Return True if a non-placeholder API key is present."""
        key = self.settings.anthropic_api_key.strip()
        return bool(key) and key != "your_anthropic_api_key_here"

    def request_structured_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        """Send a structured planning/learning request to Claude API (Phase 3/5)."""
        if not self.is_configured():
            raise ClaudeClientError(
                "ANTHROPIC_API_KEY chưa được cấu hình hợp lệ trong file .env."
            )
        logger.info("Invoking Claude model=%s", self.settings.claude_model)
        raise NotImplementedError("Phase 3/5: Connect anthropic SDK with retry and JSON schema parsing.")
