"""Oddiy so'rov cheklovi.

Hisob xotirada saqlanadi: bitta server jarayoni uchun mo'ljallangan va
server qayta ishga tushganda nolga qaytadi.
"""

import time
from collections import deque

from fastapi import HTTPException


class RateLimiter:
    """Har bir kalit uchun `window` soniyada ko'pi bilan `limit` ta so'rov."""

    def __init__(self, limit: int, window: float):
        self.limit = limit
        self.window = window
        self._hits: dict[int | str, deque[float]] = {}
        self._next_cleanup = 0.0

    def check(self, key: int | str) -> None:
        now = time.monotonic()
        self._cleanup(now)

        hits = self._hits.setdefault(key, deque())
        while hits and now - hits[0] >= self.window:
            hits.popleft()

        if len(hits) >= self.limit:
            retry_after = int(self.window - (now - hits[0])) + 1
            raise HTTPException(
                status_code=429,
                detail="Juda ko‘p so‘rov yubordingiz. Birozdan keyin qayta urinib ko‘ring.",
                headers={"Retry-After": str(retry_after)},
            )

        hits.append(now)

    def _cleanup(self, now: float) -> None:
        # Eskirgan kalitlarni o'chiramiz, xotira o'sib ketmasin.
        if now < self._next_cleanup:
            return
        self._next_cleanup = now + self.window

        expired = [
            key for key, hits in self._hits.items()
            if not hits or now - hits[-1] >= self.window
        ]
        for key in expired:
            del self._hits[key]
