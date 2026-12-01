from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Protocol

from .constants import ErrorCode
from .errors import BizError


class RateLimiter(Protocol):
    def assert_allowed(self, open_id: str, action: str, now_ms: int) -> None: ...


@dataclass
class _Window:
    count: int
    reset_at: int


class InMemoryRateLimiter:
    """Fixed-window limiter with the same 4096-bucket clear behavior as TS."""

    def __init__(self, limit: int = 5, window_ms: int = 10_000, max_buckets: int = 4096):
        self.limit = limit
        self.window_ms = window_ms
        self.max_buckets = max_buckets
        self._buckets: dict[str, _Window] = {}
        self._lock = threading.Lock()

    def assert_allowed(self, open_id: str, action: str, now_ms: int) -> None:
        if not open_id:
            return
        key = f"{action}:{open_id}"
        with self._lock:
            hit = self._buckets.get(key)
            if hit is None or hit.reset_at <= now_ms:
                if len(self._buckets) >= self.max_buckets:
                    self._buckets.clear()
                self._buckets[key] = _Window(count=1, reset_at=now_ms + self.window_ms)
                return
            hit.count += 1
            if hit.count > self.limit:
                raise BizError(ErrorCode.RATE_LIMITED, "操作太频繁，请稍后再试")


class RedisRateLimiter:
    """Optional multi-instance fixed-window limiter.

    Redis keys expire automatically, so the in-memory 4096-bucket clear rule is
    not applicable. Install the `redis` extra to use this implementation.
    """

    def __init__(self, redis_url: str, limit: int = 5, window_ms: int = 10_000):
        try:
            import redis
        except ImportError as exc:  # pragma: no cover - depends on optional install
            raise RuntimeError("REDIS rate limiter requires the redis package") from exc
        self.client = redis.Redis.from_url(redis_url, decode_responses=True)
        self.limit = limit
        self.window_ms = window_ms

    def assert_allowed(self, open_id: str, action: str, now_ms: int) -> None:
        if not open_id:
            return
        key = f"decide:ratelimit:{action}:{open_id}"
        pipe = self.client.pipeline(transaction=True)
        pipe.incr(key)
        pipe.expire(key, max(1, (self.window_ms + 999) // 1000))
        count, _ = pipe.execute()
        if int(count) > self.limit:
            raise BizError(ErrorCode.RATE_LIMITED, "操作太频繁，请稍后再试")


def build_rate_limiter(settings) -> RateLimiter:
    if settings.rate_limit_backend == "redis":
        return RedisRateLimiter(settings.redis_url, settings.rate_limit_count, settings.rate_limit_window_ms)
    return InMemoryRateLimiter(
        settings.rate_limit_count,
        settings.rate_limit_window_ms,
        settings.rate_limit_max_buckets,
    )
