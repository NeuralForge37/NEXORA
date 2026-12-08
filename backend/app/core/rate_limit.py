"""Lightweight sliding-window in-memory rate limiter for single-process local dev.

IMPORTANT ARCHITECTURAL LIMITATION:
This rate limiter stores request timestamps in process memory (`collections.deque`)
and is ONLY suitable for single-process local development and automated tests.
Multi-worker or multi-instance production deployments MUST replace this with a
centralized Redis/Valkey-backed limiter or API Gateway rate limit policy as
documented in `docs/deployment/PRODUCTION_DATABASE_AND_RATE_LIMITING.md`.
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from fastapi import Request, Response

from app.core.exceptions import RateLimitError


class InMemorySlidingWindowLimiter:
    """Thread-safe in-memory sliding-window rate limiter."""

    def __init__(self) -> None:
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def clear(self) -> None:
        with self._lock:
            self._buckets.clear()

    def check(
        self,
        *,
        key: str,
        max_requests: int,
        window_seconds: int,
    ) -> tuple[int, int, int]:
        """Record a hit and return `(limit, remaining, reset_epoch_seconds)` or raise 429."""
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._buckets[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

            if len(bucket) >= max_requests:
                oldest = bucket[0]
                retry_after = max(1, int(window_seconds - (now - oldest)) + 1)
                raise RateLimitError(
                    retry_after=retry_after,
                    detail="Authentication rate limit exceeded. Please retry later.",
                )

            bucket.append(now)
            remaining = max(0, max_requests - len(bucket))
            reset_at = int(time.time() + window_seconds)
            return max_requests, remaining, reset_at


def apply_auth_rate_limit(route_group: str):
    """FastAPI dependency enforcing auth endpoint rate limits."""

    async def _dependency(request: Request, response: Response) -> None:
        settings = request.app.state.settings
        if not settings.rate_limit_enabled:
            return
        limiter: InMemorySlidingWindowLimiter = request.app.state.rate_limiter
        client_host = request.client.host if request.client else "unknown"
        limit, remaining, reset_at = limiter.check(
            key=f"{route_group}:{client_host}",
            max_requests=settings.auth_rate_limit_max_requests,
            window_seconds=settings.auth_rate_limit_window_seconds,
        )
        rl_headers = {
            "X-RateLimit-Limit": str(limit),
            "X-RateLimit-Remaining": str(remaining),
            "X-RateLimit-Reset": str(reset_at),
        }
        request.state.rate_limit_headers = rl_headers
        for header_name, header_val in rl_headers.items():
            response.headers[header_name] = header_val

    return _dependency
