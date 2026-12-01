import time
from datetime import datetime, timezone


def now_ms() -> int:
    return time.time_ns() // 1_000_000


def monotonic_ms() -> int:
    return time.monotonic_ns() // 1_000_000


def utc_datetime_from_ms(value: int) -> datetime:
    """Helper for diagnostics; persisted timestamps intentionally remain epoch ms."""
    return datetime.fromtimestamp(value / 1000, tz=timezone.utc)
