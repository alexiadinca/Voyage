"""Two-tier fresh/stale TTL cache for per-destination 16-day weather payloads."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from threading import RLock
from typing import Any, Protocol
from uuid import UUID


@dataclass(frozen=True)
class CacheEntry:
    """Cached raw weather dataset paired with its UTC fetch timestamp."""

    payload: Any
    fetched_at: datetime
    provider: str


class WeatherCache(Protocol):
    """Cache contract keyed by (kind, destination_id)."""

    def get(self, key: tuple[str, UUID]) -> CacheEntry | None: ...

    def set(self, key: tuple[str, UUID], entry: CacheEntry) -> None: ...

    def clear(self) -> None: ...


class InMemoryWeatherCache:
    """Thread-safe in-memory cache suitable for single-process FastAPI deployments."""

    def __init__(self) -> None:
        self._lock = RLock()
        self._store: dict[tuple[str, UUID], CacheEntry] = {}

    def get(self, key: tuple[str, UUID]) -> CacheEntry | None:
        with self._lock:
            return self._store.get(key)

    def set(self, key: tuple[str, UUID], entry: CacheEntry) -> None:
        with self._lock:
            self._store[key] = entry

    def clear(self) -> None:
        with self._lock:
            self._store.clear()


def _age_seconds(entry: CacheEntry, now: datetime) -> float:
    return (now - entry.fetched_at).total_seconds()


def is_fresh(entry: CacheEntry, now: datetime, ttl_seconds: int) -> bool:
    """Return True if ``entry`` is within the fresh TTL window."""
    return 0 <= _age_seconds(entry, now) <= ttl_seconds


def is_usable_stale(entry: CacheEntry, now: datetime, stale_ttl_seconds: int) -> bool:
    """Return True if ``entry`` is still usable as a stale fallback on provider error."""
    return 0 <= _age_seconds(entry, now) <= stale_ttl_seconds


def can_refresh(entry: CacheEntry | None, now: datetime, min_age_seconds: int) -> bool:
    """Return True if an explicit user refresh is allowed (respecting cooldown)."""
    if entry is None:
        return True
    return _age_seconds(entry, now) >= min_age_seconds
