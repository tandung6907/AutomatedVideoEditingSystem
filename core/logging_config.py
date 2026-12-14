"""Structured JSON/Text logging and lazy Sentry SDK initialization."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any


class JsonLogFormatter(logging.Formatter):
    """Formats log records as single-line JSON for Cloud/Docker log collectors."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(log_level: str = "INFO", log_format: str = "text") -> None:
    """Configure root logger in either structured JSON or readable text format."""
    root = logging.getLogger()
    level = getattr(logging, log_level.upper(), logging.INFO)
    root.setLevel(level)

    formatter: logging.Formatter = (
        JsonLogFormatter()
        if str(log_format).strip().lower() == "json"
        else logging.Formatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s")
    )

    if not root.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(formatter)
        root.addHandler(handler)
    else:
        for handler in root.handlers:
            handler.setFormatter(formatter)


def init_sentry(sentry_dsn: str) -> bool:
    """Initialize Sentry error tracking lazily only when SENTRY_DSN is configured."""
    dsn = (sentry_dsn or "").strip()
    if not dsn:
        return False
    try:
        import sentry_sdk  # type: ignore[import-not-found]

        sentry_sdk.init(dsn=dsn, traces_sample_rate=0.1)
        return True
    except ImportError:
        logging.getLogger(__name__).warning("SENTRY_DSN set but sentry-sdk is not installed.")
        return False
