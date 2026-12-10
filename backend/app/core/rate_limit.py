"""A small in-process sliding-window rate limiter.

Counts are kept in memory, so they are per process and reset on restart.
This is enough for a single backend instance (DESIGN.md §11). Running
several instances needs a shared store, which requires approval first.
"""

import math
import threading
import time
from collections import deque
from collections.abc import Callable

# Above this many tracked keys, stale entries are swept on the next write.
_SWEEP_THRESHOLD = 10_000


class RateLimiter:
    def __init__(
        self, limit: int, window_seconds: float, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self.limit = limit
        self.window = window_seconds
        self._clock = clock
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def retry_after(self, key: str) -> int | None:
        """Seconds until `key` may try again, or None if it is not limited."""
        with self._lock:
            hits = self._current(key)
            if len(hits) < self.limit:
                return None
            return max(1, math.ceil(hits[0] + self.window - self._clock()))

    def record(self, key: str) -> None:
        with self._lock:
            if len(self._hits) > _SWEEP_THRESHOLD:
                self._sweep()
            self._hits.setdefault(key, deque()).append(self._clock())

    def reset(self, key: str) -> None:
        with self._lock:
            self._hits.pop(key, None)

    def _current(self, key: str) -> deque[float]:
        hits = self._hits.get(key)
        if hits is None:
            return deque()
        cutoff = self._clock() - self.window
        while hits and hits[0] <= cutoff:
            hits.popleft()
        if not hits:
            del self._hits[key]
        return hits

    def _sweep(self) -> None:
        for key in list(self._hits):
            self._current(key)
