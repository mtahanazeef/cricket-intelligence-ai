"""Pure-Python in-memory helpers: TTL cache and sliding-window limiter.

Single-process only. If you scale to several instances, move these to Redis.
"""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque


class TTLCache:
    def __init__(self, max_items: int = 512) -> None:
        self._d: dict = {}
        self._lock = threading.Lock()
        self.max_items = max_items

    def get(self, key):
        with self._lock:
            v = self._d.get(key)
            if not v:
                return None
            if v[0] < time.monotonic():
                self._d.pop(key, None)
                return None
            return v[1]

    def set(self, key, value, ttl: float):
        with self._lock:
            if len(self._d) >= self.max_items:
                now = time.monotonic()
                for k in [k for k, (e, _) in self._d.items() if e < now] or [next(iter(self._d))]:
                    self._d.pop(k, None)
            self._d[key] = (time.monotonic() + ttl, value)

    def clear(self):
        with self._lock:
            self._d.clear()


class SlidingWindowLimiter:
    def __init__(self, limit: int, window: float = 60.0) -> None:
        self.limit, self.window = limit, window
        self._hits: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def count(self, key: str) -> int:
        now = time.monotonic()
        with self._lock:
            q = self._hits.get(key)
            if not q:
                return 0
            while q and q[0] <= now - self.window:
                q.popleft()
            return len(q)

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        with self._lock:
            q = self._hits[key]
            while q and q[0] <= now - self.window:
                q.popleft()
            if len(q) >= self.limit:
                return False
            q.append(now)
            if len(self._hits) > 20000:  # memory guard
                for k in [k for k, v in self._hits.items() if not v][:5000]:
                    self._hits.pop(k, None)
            return True
