"""Thread-safe in-memory sliding-window rate limiter for public auth endpoints."""

from __future__ import annotations

import threading
import time
from collections import deque

from services.exceptions import ServiceError


class RateLimiter:
    """Sliding-window rate limiter keyed by client IP / endpoint."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = {}

    def check(self, key: str, limit: int, window_sec: int = 60) -> None:
        """Record an event and raise ServiceError(429) if the window limit is exceeded."""
        if limit <= 0:
            return
        now = time.monotonic()
        cutoff = now - float(window_sec)
        with self._lock:
            bucket = self._buckets.setdefault(key, deque())
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                raise ServiceError(
                    429,
                    "Bạn thao tác quá nhanh. Vui lòng thử lại sau ít phút.",
                )
            bucket.append(now)

    def reset(self) -> None:
        """Clear all recorded rate-limit buckets."""
        with self._lock:
            self._buckets.clear()
