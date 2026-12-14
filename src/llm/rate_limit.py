"""Keeps calls to a hosted model under its requests-per-minute limit."""

import asyncio
import threading
import time
from collections import deque
from collections.abc import Callable

from langchain_core.rate_limiters import BaseRateLimiter

WINDOW_SECONDS = 60.0


class PerMinuteLimiter(BaseRateLimiter):
    """Allow `limit` calls in any 60 seconds; further calls wait.

    Calls are not delayed until the limit is reached. It counts only this
    process, and knows nothing about a daily limit.
    """

    def __init__(
        self,
        limit: int,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if limit < 1:
            raise ValueError("limit must be at least 1")
        self.limit = limit
        self._clock = clock
        self._sleep = sleep
        self._calls: deque[float] = deque()
        self._lock = threading.Lock()

    def acquire(self, *, blocking: bool = True) -> bool:
        while True:
            with self._lock:
                now = self._clock()
                while self._calls and now - self._calls[0] >= WINDOW_SECONDS:
                    self._calls.popleft()
                if len(self._calls) < self.limit:
                    self._calls.append(now)
                    return True
                wait = WINDOW_SECONDS - (now - self._calls[0])
            if not blocking:
                return False
            self._sleep(wait)

    async def aacquire(self, *, blocking: bool = True) -> bool:
        return await asyncio.to_thread(self.acquire, blocking=blocking)
