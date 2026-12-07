"""Rate-limiting helpers for weather and forecast refresh endpoints."""

from __future__ import annotations

import time
from collections import defaultdict, deque
from collections.abc import Callable
from threading import RLock

from fastapi import HTTPException, status
from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address)


class RefreshRateLimiter:
    """Thread-safe in-memory sliding-window limiter keyed by authenticated user ID."""

    def __init__(
        self,
        *,
        max_requests: int = 10,
        window_seconds: float = 60.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._max_requests = max_requests
        self._window_seconds = window_seconds
        self._clock = clock
        self._lock = RLock()
        self._events: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str) -> None:
        """Record one attempt for ``key`` or raise HTTP 429 if the window limit is exceeded."""
        now = self._clock()
        cutoff = now - self._window_seconds
        with self._lock:
            bucket = self._events[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= self._max_requests:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many forecast refresh requests. Please try again shortly.",
                )
            bucket.append(now)

    def reset(self) -> None:
        """Clear all tracked rate-limit buckets (used by tests)."""
        with self._lock:
            self._events.clear()


weather_refresh_limiter = RefreshRateLimiter(max_requests=10, window_seconds=60.0)
