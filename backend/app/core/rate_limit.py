"""Multi-worker-safe atomic Redis Lua sliding-window rate limiter with explicit dev fallback.

Supports two backends selected via `Settings.rate_limiter_backend`:
1. `redis`: Multi-worker atomic sliding-window enforced via Redis Lua script (`EVAL`)
   using either `redis.asyncio` (if installed) or the built-in zero-dependency async
   RESP2 TCP client (`AsyncRespRedisClient`).
   - Auth-sensitive & expensive execution routes fail CLOSED (`503 Service Unavailable`)
     when Redis is unreachable.
   - Read-only routes fail OPEN with `X-RateLimit-Backend: redis-degraded-open`.
2. `memory`: Single-process thread-safe `InMemorySlidingWindowLimiter` strictly for local
   single-worker development and offline tests.
"""

from __future__ import annotations

import asyncio
import logging
import secrets
import ssl
import threading
import time
from collections import defaultdict, deque
from typing import Any, Literal
from urllib.parse import urlparse

from fastapi import Request, Response

from app.core.config import Settings
from app.core.exceptions import RateLimitError, ServiceUnavailableError

logger = logging.getLogger("nexora.rate_limit")

# Atomic Redis Lua sliding-window log rate limiter:
# KEYS[1] = bucket key
# ARGV[1] = now_ms
# ARGV[2] = window_ms
# ARGV[3] = max_requests
# ARGV[4] = unique_member
# Returns {allowed (1|0), remaining, retry_after_seconds}
SLIDING_WINDOW_LUA_SCRIPT = """
local key = KEYS[1]
local now_ms = tonumber(ARGV[1])
local window_ms = tonumber(ARGV[2])
local max_requests = tonumber(ARGV[3])
local member = ARGV[4]
local cutoff = now_ms - window_ms

redis.call('ZREMRANGEBYSCORE', key, 0, cutoff)
local current = redis.call('ZCARD', key)

if current >= max_requests then
    local oldest = redis.call('ZRANGE', key, 0, 0, 'WITHSCORES')
    local retry_ms = window_ms
    if oldest[2] then
        retry_ms = math.max(1000, window_ms - (now_ms - tonumber(oldest[2])))
    end
    local retry_sec = math.ceil(retry_ms / 1000)
    return {0, 0, retry_sec}
end

redis.call('ZADD', key, now_ms, member)
redis.call('PEXPIRE', key, window_ms + 1000)
local remaining = math.max(0, max_requests - (current + 1))
return {1, remaining, 0}
""".strip()


class RedisUnavailableError(RuntimeError):
    """Raised when Redis cannot be reached or returns a transport error."""


def _encode_resp_command(*parts: str | bytes | int) -> bytes:
    out = [f"*{len(parts)}\r\n".encode("ascii")]
    for part in parts:
        raw = part if isinstance(part, bytes) else str(part).encode("utf-8")
        out.append(f"${len(raw)}\r\n".encode("ascii"))
        out.append(raw)
        out.append(b"\r\n")
    return b"".join(out)


async def _read_resp_reply(reader: asyncio.StreamReader) -> Any:
    line = await reader.readline()
    if not line:
        raise RedisUnavailableError("Redis connection closed unexpectedly.")
    prefix = line[:1]
    body = line[1:].rstrip(b"\r\n")
    if prefix == b"+":
        return body.decode("utf-8", errors="replace")
    if prefix == b"-":
        raise RedisUnavailableError(f"Redis server error: {body.decode('utf-8', errors='replace')}")
    if prefix == b":":
        return int(body.decode("ascii"))
    if prefix == b"$":
        length = int(body.decode("ascii"))
        if length == -1:
            return None
        data = await reader.readexactly(length + 2)
        return data[:-2].decode("utf-8", errors="replace")
    if prefix == b"*":
        count = int(body.decode("ascii"))
        if count == -1:
            return None
        return [await _read_resp_reply(reader) for _ in range(count)]
    raise RedisUnavailableError(f"Unsupported RESP prefix: {prefix!r}")


class AsyncRespRedisClient:
    """Minimal zero-dependency async RESP2 TCP client supporting PING, AUTH, SELECT, and EVAL."""

    def __init__(self, redis_url: str, *, connect_timeout: float = 1.5) -> None:
        parsed = urlparse(redis_url)
        if parsed.scheme not in ("redis", "rediss"):
            raise ValueError("REDIS_URL must start with 'redis://' or 'rediss://'.")
        self.host = parsed.hostname or "127.0.0.1"
        self.port = parsed.port or 6379
        self.use_tls = parsed.scheme == "rediss"
        self.username = parsed.username
        self.password = parsed.password
        db_str = (parsed.path or "").lstrip("/")
        self.db = int(db_str) if db_str.isdigit() else 0
        self.connect_timeout = connect_timeout

    async def execute(self, *command: str | bytes | int) -> Any:
        ssl_ctx = ssl.create_default_context() if self.use_tls else None
        writer: asyncio.StreamWriter | None = None
        try:
            reader, conn_writer = await asyncio.wait_for(
                asyncio.open_connection(self.host, self.port, ssl=ssl_ctx),
                timeout=self.connect_timeout,
            )
            writer = conn_writer
            if self.password:
                auth_cmd = (
                    _encode_resp_command("AUTH", self.username, self.password)
                    if self.username
                    else _encode_resp_command("AUTH", self.password)
                )
                conn_writer.write(auth_cmd)
                await conn_writer.drain()
                await asyncio.wait_for(_read_resp_reply(reader), timeout=self.connect_timeout)

            if self.db:
                conn_writer.write(_encode_resp_command("SELECT", self.db))
                await conn_writer.drain()
                await asyncio.wait_for(_read_resp_reply(reader), timeout=self.connect_timeout)

            conn_writer.write(_encode_resp_command(*command))
            await conn_writer.drain()
            return await asyncio.wait_for(_read_resp_reply(reader), timeout=self.connect_timeout)
        except RedisUnavailableError:
            raise
        except (OSError, TimeoutError, ValueError) as exc:
            raise RedisUnavailableError(f"Redis transport failure: {type(exc).__name__}") from exc
        finally:
            if writer is not None:
                try:
                    writer.close()
                    await writer.wait_closed()
                except OSError as close_exc:
                    logger.debug("Ignoring Redis socket close error: %s", close_exc)

    async def eval_script(
        self, script: str, keys: list[str], args: list[str | int]
    ) -> list[int]:
        raw = await self.execute("EVAL", script, len(keys), *keys, *args)
        if not isinstance(raw, list) or len(raw) < 3:
            raise RedisUnavailableError("Unexpected Redis Lua reply shape.")
        return [int(raw[0]), int(raw[1]), int(raw[2])]

    async def ping(self) -> bool:
        try:
            res = await self.execute("PING")
            return str(res).upper() == "PONG"
        except RedisUnavailableError:
            return False

    async def close(self) -> None:
        return None


class InMemorySlidingWindowLimiter:
    """Thread-safe in-memory sliding-window rate limiter for single-process local dev."""

    backend_name = "memory"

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
        detail: str = "Authentication rate limit exceeded. Please retry later.",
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
                raise RateLimitError(retry_after=retry_after, detail=detail)

            bucket.append(now)
            remaining = max(0, max_requests - len(bucket))
            reset_at = int(time.time() + window_seconds)
            return max_requests, remaining, reset_at

    async def check_async(
        self,
        *,
        key: str,
        max_requests: int,
        window_seconds: int,
        fail_mode: Literal["closed", "open"] = "closed",
        detail: str = "Rate limit exceeded. Please retry later.",
    ) -> tuple[int, int, int, str]:
        _ = fail_mode
        limit, remaining, reset_at = self.check(
            key=key,
            max_requests=max_requests,
            window_seconds=window_seconds,
            detail=detail,
        )
        return limit, remaining, reset_at, self.backend_name

    async def ping(self) -> bool:
        return True

    async def close(self) -> None:
        return None


class RedisSlidingWindowLimiter:
    """Multi-worker-safe Redis Lua sliding-window rate limiter with fail-closed/open modes."""

    backend_name = "redis"

    def __init__(
        self,
        redis_url: str,
        *,
        connect_timeout: float = 1.5,
        key_prefix: str = "nexora:rl",
    ) -> None:
        self._redis_url = redis_url
        self._key_prefix = key_prefix
        self._client = AsyncRespRedisClient(redis_url, connect_timeout=connect_timeout)

    def clear(self) -> None:
        return None

    async def check_async(
        self,
        *,
        key: str,
        max_requests: int,
        window_seconds: int,
        fail_mode: Literal["closed", "open"] = "closed",
        detail: str = "Rate limit exceeded. Please retry later.",
    ) -> tuple[int, int, int, str]:
        now_ms = int(time.time() * 1000)
        window_ms = int(window_seconds * 1000)
        member = f"{now_ms}:{secrets.token_hex(6)}"
        redis_key = f"{self._key_prefix}:{key}"
        reset_at = int(time.time() + window_seconds)

        try:
            allowed, remaining, retry_after = await self._client.eval_script(
                SLIDING_WINDOW_LUA_SCRIPT,
                keys=[redis_key],
                args=[now_ms, window_ms, max_requests, member],
            )
        except RedisUnavailableError as exc:
            logger.warning(
                "Redis rate limiter unavailable (fail_mode=%s, key=%s): %s",
                fail_mode,
                key,
                exc,
            )
            if fail_mode == "closed":
                raise ServiceUnavailableError(
                    detail=(
                        "Distributed rate limiter (Redis) is temporarily unavailable. "
                        "Security-sensitive request blocked (fail-closed)."
                    ),
                    retry_after=5,
                ) from exc
            return max_requests, max_requests, reset_at, "redis-degraded-open"

        if allowed == 0:
            raise RateLimitError(retry_after=max(1, retry_after), detail=detail)

        return max_requests, max(0, remaining), reset_at, self.backend_name

    async def ping(self) -> bool:
        return await self._client.ping()

    async def close(self) -> None:
        await self._client.close()


def build_rate_limiter(
    settings: Settings,
) -> InMemorySlidingWindowLimiter | RedisSlidingWindowLimiter:
    """Create the configured rate limiter backend."""
    if settings.rate_limiter_backend == "redis":
        if not settings.redis_url.strip():
            raise ValueError(
                "REDIS_URL must be configured when RATE_LIMITER_BACKEND='redis'."
            )
        return RedisSlidingWindowLimiter(
            settings.redis_url.strip(),
            connect_timeout=settings.redis_connect_timeout_seconds,
        )
    return InMemorySlidingWindowLimiter()


def apply_auth_rate_limit(route_group: str):
    """FastAPI dependency enforcing auth endpoint rate limits (fail-closed on Redis outage)."""

    async def _dependency(request: Request, response: Response) -> None:
        settings = request.app.state.settings
        if not settings.rate_limit_enabled:
            return
        limiter = request.app.state.rate_limiter
        client_host = request.client.host if request.client else "unknown"
        fail_mode: Literal["closed", "open"] = (
            "closed" if settings.redis_fail_closed_auth else "open"
        )
        limit, remaining, reset_at, backend = await limiter.check_async(
            key=f"{route_group}:{client_host}",
            max_requests=settings.auth_rate_limit_max_requests,
            window_seconds=settings.auth_rate_limit_window_seconds,
            fail_mode=fail_mode,
            detail="Authentication rate limit exceeded. Please retry later.",
        )
        rl_headers = {
            "X-RateLimit-Limit": str(limit),
            "X-RateLimit-Remaining": str(remaining),
            "X-RateLimit-Reset": str(reset_at),
            "X-RateLimit-Backend": backend,
        }
        request.state.rate_limit_headers = rl_headers
        for header_name, header_val in rl_headers.items():
            response.headers[header_name] = header_val

    return _dependency


def apply_scoped_rate_limit(
    route_group: str,
    *,
    scope: Literal["expensive", "read"] = "expensive",
):
    """FastAPI dependency enforcing per-user and per-tenant rate limits."""

    async def _dependency(request: Request, response: Response) -> None:
        settings = request.app.state.settings
        if not settings.rate_limit_enabled:
            return
        limiter = request.app.state.rate_limiter
        org_id = getattr(request.state, "organization_id", None) or (
            request.headers.get("X-Organization-ID", "").strip() or "anon_org"
        )
        user_id = getattr(request.state, "user_id", None) or (
            request.client.host if request.client else "unknown"
        )
        if scope == "expensive":
            max_req = settings.expensive_rate_limit_max_requests
            window_s = settings.expensive_rate_limit_window_seconds
            fail_mode: Literal["closed", "open"] = "closed"
            detail = "Execution rate limit exceeded for your account or workspace. Please retry later."
        else:
            max_req = settings.read_rate_limit_max_requests
            window_s = settings.read_rate_limit_window_seconds
            fail_mode = "open"
            detail = "Read rate limit exceeded. Please retry later."

        # Check both per-user and per-tenant buckets
        limit, remaining_u, reset_at, backend = await limiter.check_async(
            key=f"{route_group}:user:{user_id}",
            max_requests=max_req,
            window_seconds=window_s,
            fail_mode=fail_mode,
            detail=detail,
        )
        _, remaining_t, _, _ = await limiter.check_async(
            key=f"{route_group}:tenant:{org_id}",
            max_requests=max_req * 2,
            window_seconds=window_s,
            fail_mode=fail_mode,
            detail=detail,
        )
        rl_headers = {
            "X-RateLimit-Limit": str(limit),
            "X-RateLimit-Remaining": str(min(remaining_u, remaining_t)),
            "X-RateLimit-Reset": str(reset_at),
            "X-RateLimit-Backend": backend,
        }
        request.state.rate_limit_headers = rl_headers
        for header_name, header_val in rl_headers.items():
            response.headers[header_name] = header_val

    return _dependency
