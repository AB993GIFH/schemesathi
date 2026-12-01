"""Small in-memory rate limiting for the chat endpoint.

Limits are kept per server process. Render's free plan restarts the process
from time to time and a second worker would keep its own counts, so treat
this as a guard against casual abuse and runaway cost, not as a strict quota.
"""

import math
import threading
import time
from datetime import datetime, timezone


class SlidingWindowLimiter:
    """Allow at most `limit` calls per `seconds` window, for each key.

    rules: list of (limit, seconds), e.g. [(8, 60), (60, 3600)].
    """

    def __init__(self, rules, max_keys=10000, clock=time.monotonic):
        self.rules = [(int(limit), float(seconds)) for limit, seconds in rules]
        self.longest = max(seconds for _, seconds in self.rules)
        self.max_keys = max_keys
        self.clock = clock
        self._hits = {}
        self._lock = threading.Lock()

    def reset(self):
        with self._lock:
            self._hits.clear()

    def check(self, key):
        """Record a call if allowed. Returns (allowed, retry_after_seconds)."""
        now = self.clock()
        with self._lock:
            hits = self._hits.setdefault(key, [])
            while hits and hits[0] <= now - self.longest:
                hits.pop(0)
            retry = 0
            for limit, seconds in self.rules:
                recent = [t for t in hits if t > now - seconds]
                if len(recent) >= limit:
                    wait = recent[0] + seconds - now
                    retry = max(retry, math.ceil(wait))
            if retry:
                return False, max(retry, 1)
            hits.append(now)
            if len(self._hits) > self.max_keys:
                self._prune(now)
            return True, 0

    def _prune(self, now):
        stale = [k for k, h in self._hits.items() if not h or h[-1] <= now - self.longest]
        for k in stale:
            del self._hits[k]
        if len(self._hits) > self.max_keys:
            self._hits.clear()


class DailyCap:
    """At most `limit` successful take() calls per UTC day (all visitors)."""

    def __init__(self, limit, today=lambda: datetime.now(timezone.utc).date()):
        self.limit = int(limit)
        self._today = today
        self._day = None
        self._count = 0
        self._lock = threading.Lock()

    def take(self):
        with self._lock:
            day = self._today()
            if day != self._day:
                self._day, self._count = day, 0
            if self._count >= self.limit:
                return False
            self._count += 1
            return True
