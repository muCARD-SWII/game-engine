import time
from collections import deque


class RateLimiter:
    def __init__(self, max_messages: int = 20, per_seconds: float = 5.0):
        self._max = max_messages
        self._window = per_seconds
        self._hits: deque[float] = deque()

    def allow(self) -> bool:
        now = time.monotonic()
        while self._hits and now - self._hits[0] > self._window:
            self._hits.popleft()
        if len(self._hits) >= self._max:
            return False
        self._hits.append(now)
        return True