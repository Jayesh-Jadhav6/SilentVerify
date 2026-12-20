"""A small in-memory sliding-window rate limiter, one window per client IP.

Good enough for a single server instance. With several instances, move this to Redis.
"""

import time
from collections import deque
from collections.abc import Callable

MAX_TRACKED_KEYS = 10_000


class RateLimiter:
    def __init__(self, limit: int, window_s: float = 60.0,
                 clock: Callable[[], float] = time.monotonic):
        self.limit = limit
        self.window_s = window_s
        self.clock = clock
        self._hits: dict[str, deque[float]] = {}

    def allow(self, key: str) -> bool:
        now = self.clock()
        if len(self._hits) > MAX_TRACKED_KEYS:
            self._forget_idle(now)
        hits = self._hits.setdefault(key, deque())
        while hits and now - hits[0] >= self.window_s:
            hits.popleft()
        if len(hits) >= self.limit:
            return False
        hits.append(now)
        return True

    def _forget_idle(self, now: float) -> None:
        idle = [k for k, h in self._hits.items() if not h or now - h[-1] >= self.window_s]
        for k in idle:
            del self._hits[k]
