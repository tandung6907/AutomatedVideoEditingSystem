"""Thread-safe sliding-window rate limiter with stale-bucket eviction and optional Redis backend."""

from __future__ import annotations

import logging
import threading
import time
from collections import deque
from typing import Any

from services.exceptions import ServiceError

logger = logging.getLogger(__name__)


class RateLimiter:
    """Sliding-window rate limiter keyed by client IP / endpoint.

    Uses Redis sorted-sets when ``redis_url`` is configured and reachable, and
    falls back to a bounded in-memory sliding window with automatic eviction of
    expired keys so long-running single-node deployments do not leak memory.
    """

    def __init__(self, redis_url: str = "", max_keys: int = 10_000) -> None:
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = {}
        self._max_keys = max(100, int(max_keys))
        self._redis_url = (redis_url or "").strip()
        self._redis_client: Any | None = None
        self._redis_failed = False

    def _get_redis(self) -> Any | None:
        if not self._redis_url or self._redis_failed:
            return None
        if self._redis_client is not None:
            return self._redis_client
        try:
            import redis  # type: ignore[import-not-found]

            client = redis.Redis.from_url(self._redis_url, socket_connect_timeout=1.0, socket_timeout=1.0)
            client.ping()
            self._redis_client = client
            return client
        except Exception as exc:
            logger.debug("Redis rate limiter unavailable (%s); falling back to in-memory.", exc)
            self._redis_failed = True
            return None

    def _check_redis(self, client: Any, key: str, limit: int, window_sec: int) -> None:
        now = time.time()
        cutoff = now - float(window_sec)
        rkey = f"framemint:rl:{key}"
        pipe = client.pipeline()
        pipe.zremrangebyscore(rkey, 0, cutoff)
        pipe.zcard(rkey)
        pipe.zadd(rkey, {f"{now:.6f}:{time.monotonic_ns()}": now})
        pipe.expire(rkey, max(1, int(window_sec) + 5))
        results = pipe.execute()
        current_count = int(results[1])
        if current_count >= limit:
            raise ServiceError(
                429,
                "Bạn thao tác quá nhanh. Vui lòng thử lại sau ít phút.",
            )

    def _evict_stale(self, cutoff: float) -> None:
        stale_keys = [k for k, q in self._buckets.items() if not q or q[-1] < cutoff]
        for k in stale_keys:
            self._buckets.pop(k, None)
        if len(self._buckets) > self._max_keys:
            overflow = len(self._buckets) - self._max_keys
            for k in list(self._buckets.keys())[:overflow]:
                self._buckets.pop(k, None)

    def check(self, key: str, limit: int, window_sec: int = 60) -> None:
        """Record an event and raise ServiceError(429) if the window limit is exceeded."""
        if limit <= 0:
            return

        rclient = self._get_redis()
        if rclient is not None:
            try:
                self._check_redis(rclient, key, limit, window_sec)
                return
            except ServiceError:
                raise
            except Exception as exc:
                logger.debug("Redis rate-limit check failed (%s); using memory fallback.", exc)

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
            if len(self._buckets) > self._max_keys:
                self._evict_stale(cutoff)

    def reset(self) -> None:
        """Clear all recorded rate-limit buckets."""
        with self._lock:
            self._buckets.clear()
