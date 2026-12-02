"""A thread-safe token bucket shared by every worker that calls a rate-limited API."""
from __future__ import annotations

import threading
import time
from typing import Callable


class TokenBucket:
    """Allow `rate` calls per `period` seconds across all threads.

    The bucket starts full, refills continuously, and `acquire()` blocks until a token
    is free. `clock` and `sleep` are injectable so tests run instantly and deterministically.
    """

    def __init__(
        self,
        rate: int = 300,  # production value: the account limit is 300 requests/minute
        period: float = 60.0,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if rate <= 0 or period <= 0:
            raise ValueError("rate and period must be positive")
        self.rate = rate
        self.period = period
        self._clock = clock
        self._sleep = sleep
        self._lock = threading.Lock()
        self._tokens = float(rate)
        self._last = clock()
        self.acquired = 0
        self.waited_seconds = 0.0

    def _refill(self) -> None:
        now = self._clock()
        self._tokens = min(self.rate, self._tokens + (now - self._last) * self.rate / self.period)
        self._last = now

    def try_acquire(self) -> bool:
        """Take a token if one is free right now. Never blocks."""
        with self._lock:
            self._refill()
            if self._tokens >= 1.0:
                self._tokens -= 1.0
                self.acquired += 1
                return True
            return False

    def acquire(self) -> None:
        """Block until a token is free, then take it."""
        while True:
            with self._lock:
                self._refill()
                if self._tokens >= 1.0:
                    self._tokens -= 1.0
                    self.acquired += 1
                    return
                wait = (1.0 - self._tokens) * self.period / self.rate
            self.waited_seconds += wait
            self._sleep(wait)
