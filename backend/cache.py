"""Thread-safe O(1) bounded LRU+TTL cache backed by OrderedDict."""

from __future__ import annotations

import threading
import time
from collections import OrderedDict
from typing import Generic, TypeVar

K = TypeVar("K")
V = TypeVar("V")

CACHE_TTL_SECONDS = 60
MAX_CACHE_ENTRIES = 64


class LRUTTLCache(Generic[K, V]):
    """Bounded thread-safe OrderedDict cache with O(1) LRU eviction and TTL expiry."""

    def __init__(
        self,
        maxsize: int = MAX_CACHE_ENTRIES,
        ttl_seconds: float = CACHE_TTL_SECONDS,
    ) -> None:
        """Initialize the cache with maximum entry capacity and TTL in seconds."""
        self.maxsize = max(1, maxsize)
        self.ttl_seconds = max(0.0, ttl_seconds)
        self._lock = threading.RLock()
        self._store: OrderedDict[K, tuple[float, V]] = OrderedDict()

    def get(self, key: K) -> V | None:
        """Return cached value if present and unexpired, promoting key in O(1) time."""
        now = time.time()
        with self._lock:
            item = self._store.get(key)
            if item is None:
                return None
            stored_at, value = item
            if self.ttl_seconds > 0 and (now - stored_at) >= self.ttl_seconds:
                del self._store[key]
                return None
            self._store.move_to_end(key)
            return value

    def set(self, key: K, value: V) -> None:
        """Insert or update key in O(1) time, evicting least-recently-used entry if full."""
        now = time.time()
        with self._lock:
            if key in self._store:
                self._store.move_to_end(key)
            self._store[key] = (now, value)
            if len(self._store) > self.maxsize:
                self._store.popitem(last=False)

    def clear(self) -> None:
        """Remove all entries from the cache."""
        with self._lock:
            self._store.clear()

    def __len__(self) -> int:
        """Return current number of entries stored in the cache."""
        with self._lock:
            return len(self._store)

    def __contains__(self, key: object) -> bool:
        """Return True if key is currently cached and unexpired."""
        return self.get(key) is not None  # type: ignore[arg-type]
