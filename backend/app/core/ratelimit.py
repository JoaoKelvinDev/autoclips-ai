"""Rate limit simples em memória por cliente (suficiente para uso local/self-hosted)."""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from fastapi import Request

from app.core.errors import AppError


class RateLimiter:
    def __init__(self, name: str, max_calls: int, per_seconds: float) -> None:
        self.name = name
        self.max_calls = max_calls
        self.per_seconds = per_seconds
        self._calls: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def __call__(self, request: Request) -> None:
        key = request.client.host if request.client else "anon"
        now = time.monotonic()
        with self._lock:
            calls = self._calls[key]
            while calls and now - calls[0] > self.per_seconds:
                calls.popleft()
            if len(calls) >= self.max_calls:
                raise AppError(
                    "rate_limited", "Muitas requisições em pouco tempo. Aguarde alguns segundos.", 429
                )
            calls.append(now)

    def reset(self) -> None:
        with self._lock:
            self._calls.clear()


validate_limiter = RateLimiter("sources.validate", 20, 60)
create_limiter = RateLimiter("projects.create", 30, 60)
upload_limiter = RateLimiter("projects.upload", 10, 60)
