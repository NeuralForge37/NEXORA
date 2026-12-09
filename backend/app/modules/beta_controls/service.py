"""Atomic Free Beta usage quota enforcement, concurrency guard, and owner capacity controls."""

from __future__ import annotations

import asyncio
from collections import defaultdict
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.database import new_uuid, utcnow
from app.core.exceptions import ForbiddenError, RateLimitError
from app.core.rbac import AuthContext
from app.modules.audit.models import AuditOutcome
from app.modules.audit.service import AuditService
from app.modules.auth.models import AccountTier, Organization, User
from app.modules.beta_controls.models import BetaCapacityConfig, BetaUsageCounter
from app.modules.beta_controls.schemas import (
    BetaLimitsConfigResponse,
    BetaLimitsUpdateRequest,
    QuotaMetricStatus,
    UserUsageSummaryResponse,
)


class _ConcurrencyTracker:
    """Process-local atomic concurrency tracker protecting against runaway parallel executions."""

    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._active_by_org: dict[str, int] = defaultdict(int)
        self._active_by_user: dict[str, int] = defaultdict(int)

    def current_for_org(self, organization_id: str) -> int:
        return self._active_by_org.get(organization_id, 0)

    def current_for_user(self, user_id: str) -> int:
        return self._active_by_user.get(user_id, 0)

    async def acquire(
        self,
        *,
        organization_id: str,
        user_id: str,
        max_concurrent: int,
        enforce: bool,
    ) -> None:
        async with self._lock:
            if enforce and (
                self._active_by_user[user_id] >= max_concurrent
                or self._active_by_org[organization_id] >= max_concurrent * 2
            ):
                raise RateLimitError(
                    retry_after=5,
                    detail=(
                        f"Concurrent execution limit reached ({max_concurrent} active run(s) allowed "
                        "in Free Beta). Wait for an in-flight execution to complete."
                    ),
                )
            self._active_by_user[user_id] += 1
            self._active_by_org[organization_id] += 1

    async def release(self, *, organization_id: str, user_id: str) -> None:
        async with self._lock:
            self._active_by_user[user_id] = max(0, self._active_by_user[user_id] - 1)
            self._active_by_org[organization_id] = max(0, self._active_by_org[organization_id] - 1)


_REDIS_CONCURRENCY_ACQUIRE_LUA = """
local ukey = KEYS[1]
local okey = KEYS[2]
local umax = tonumber(ARGV[1])
local omax = tonumber(ARGV[2])
local ttl = tonumber(ARGV[3])
local enforce = tonumber(ARGV[4])
local ucur = tonumber(redis.call('GET', ukey) or '0')
local ocur = tonumber(redis.call('GET', okey) or '0')
if enforce == 1 and (ucur >= umax or ocur >= omax) then
  return 0
end
redis.call('INCR', ukey)
redis.call('EXPIRE', ukey, ttl)
redis.call('INCR', okey)
redis.call('EXPIRE', okey, ttl)
return 1
"""

_REDIS_CONCURRENCY_RELEASE_LUA = """
local ukey = KEYS[1]
local okey = KEYS[2]
local ucur = tonumber(redis.call('GET', ukey) or '0')
if ucur > 0 then redis.call('DECR', ukey) end
local ocur = tonumber(redis.call('GET', okey) or '0')
if ocur > 0 then redis.call('DECR', okey) end
return 1
"""


class _RedisConcurrencyTracker:
    """Multi-worker atomic Redis Lua concurrency tracker (with crash-safe TTL expiry)."""

    @staticmethod
    async def acquire(
        redis_client: object,
        *,
        organization_id: str,
        user_id: str,
        max_concurrent: int,
        ttl_seconds: int,
        enforce: bool,
    ) -> None:
        ukey = f"nexora:conc:u:{user_id}"
        okey = f"nexora:conc:o:{organization_id}"
        allowed = await redis_client.eval(  # type: ignore[attr-defined]
            _REDIS_CONCURRENCY_ACQUIRE_LUA,
            2,
            ukey,
            okey,
            max_concurrent,
            max_concurrent * 2,
            max(30, ttl_seconds),
            1 if enforce else 0,
        )
        if int(allowed or 0) != 1:
            raise RateLimitError(
                retry_after=5,
                detail=(
                    f"Concurrent execution limit reached ({max_concurrent} active run(s) allowed "
                    "in Free Beta). Wait for an in-flight execution to complete."
                ),
            )

    @staticmethod
    async def release(
        redis_client: object, *, organization_id: str, user_id: str
    ) -> None:
        ukey = f"nexora:conc:u:{user_id}"
        okey = f"nexora:conc:o:{organization_id}"
        await redis_client.eval(  # type: ignore[attr-defined]
            _REDIS_CONCURRENCY_RELEASE_LUA, 2, ukey, okey
        )


_CONCURRENCY_TRACKER = _ConcurrencyTracker()
_QUOTA_LOCK = asyncio.Lock()


def _today_utc() -> str:
    return utcnow().strftime("%Y-%m-%d")


def _config_to_resp(cfg: BetaCapacityConfig) -> BetaLimitsConfigResponse:
    return BetaLimitsConfigResponse(
        beta_signups_enabled=cfg.beta_signups_enabled,
        max_beta_users=cfg.max_beta_users,
        max_beta_organizations=cfg.max_beta_organizations,
        user_daily_agent_runs=cfg.user_daily_agent_runs,
        org_daily_agent_runs=cfg.org_daily_agent_runs,
        user_daily_workflow_runs=cfg.user_daily_workflow_runs,
        org_daily_workflow_runs=cfg.org_daily_workflow_runs,
        user_daily_ai_requests=cfg.user_daily_ai_requests,
        max_concurrent_executions=cfg.max_concurrent_executions,
        max_execution_seconds=cfg.max_execution_seconds,
        max_upload_bytes=cfg.max_upload_bytes,
        max_workflow_steps=cfg.max_workflow_steps,
        updated_by=cfg.updated_by,
        updated_at=cfg.updated_at,
    )


class BetaControlsService:
    """Enforces Free Beta capacity & quotas while keeping Owner Full Access unrestricted."""

    @staticmethod
    def should_enforce_beta_quotas(ctx: AuthContext, settings: Settings) -> bool:
        if ctx.is_platform_owner:
            return False
        return ctx.is_beta_user or settings.beta_mode_enabled

    @staticmethod
    async def get_or_init_config(db: AsyncSession) -> BetaCapacityConfig:
        cfg = await db.get(BetaCapacityConfig, "default")
        if cfg is not None:
            return cfg
        cfg = BetaCapacityConfig(id="default")
        db.add(cfg)
        try:
            await db.commit()
            await db.refresh(cfg)
            return cfg
        except IntegrityError:
            await db.rollback()
            existing = await db.get(BetaCapacityConfig, "default")
            if existing is None:
                raise
            return existing

    @classmethod
    async def get_limits_response(cls, db: AsyncSession) -> BetaLimitsConfigResponse:
        cfg = await cls.get_or_init_config(db)
        return _config_to_resp(cfg)

    @classmethod
    async def update_limits(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        payload: BetaLimitsUpdateRequest,
        execution_mode: str,
    ) -> BetaLimitsConfigResponse:
        cfg = await cls.get_or_init_config(db)
        changes: dict[str, object] = {}
        for field_name in (
            "beta_signups_enabled",
            "max_beta_users",
            "max_beta_organizations",
            "user_daily_agent_runs",
            "org_daily_agent_runs",
            "user_daily_workflow_runs",
            "org_daily_workflow_runs",
            "user_daily_ai_requests",
            "max_concurrent_executions",
            "max_execution_seconds",
            "max_upload_bytes",
            "max_workflow_steps",
        ):
            val = getattr(payload, field_name)
            if val is not None:
                setattr(cfg, field_name, val)
                changes[field_name] = val
        cfg.updated_by = ctx.user_id
        cfg.updated_at = utcnow()

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="OWNER_BETA_LIMITS_UPDATED",
                resource_type="beta_capacity_config",
                resource_id="default",
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
                metadata={"changes": changes},
            )
            await db.commit()
            await db.refresh(cfg)

        return _config_to_resp(cfg)

    @classmethod
    async def enforce_beta_signup_capacity(cls, db: AsyncSession) -> None:
        cfg = await cls.get_or_init_config(db)
        if not cfg.beta_signups_enabled:
            raise ForbiddenError(
                "Free Beta registrations are currently paused by the platform owner."
            )
        beta_user_count = int(
            (
                await db.execute(
                    select(func.count(User.id)).where(User.account_tier == AccountTier.BETA.value)
                )
            ).scalar_one()
        )
        if beta_user_count >= cfg.max_beta_users:
            raise ForbiddenError(
                f"Free Beta user capacity reached ({cfg.max_beta_users} users). "
                "Please join the waitlist."
            )
        org_count = int((await db.execute(select(func.count(Organization.id)))).scalar_one())
        if org_count >= cfg.max_beta_organizations:
            raise ForbiddenError(
                f"Free Beta workspace capacity reached ({cfg.max_beta_organizations} organizations)."
            )

    @classmethod
    async def check_and_increment_daily_quota(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        settings: Settings,
        metric_key: str,
        increment: int = 1,
    ) -> BetaCapacityConfig:
        """Atomically verify & record daily usage. Owners are ALWAYS exempt from beta quotas."""
        cfg = await cls.get_or_init_config(db)
        enforce = cls.should_enforce_beta_quotas(ctx, settings)
        today = _today_utc()

        limit_map: dict[str, tuple[int, int]] = {
            "agent_runs": (cfg.user_daily_agent_runs, cfg.org_daily_agent_runs),
            "workflow_runs": (cfg.user_daily_workflow_runs, cfg.org_daily_workflow_runs),
            "ai_requests": (cfg.user_daily_ai_requests, cfg.org_daily_agent_runs * 2),
        }
        user_limit, org_limit = limit_map.get(metric_key, (cfg.user_daily_ai_requests, cfg.org_daily_agent_runs))

        async with _QUOTA_LOCK:
            row = (
                await db.execute(
                    select(BetaUsageCounter).where(
                        BetaUsageCounter.organization_id == ctx.organization_id,
                        BetaUsageCounter.user_id == ctx.user_id,
                        BetaUsageCounter.metric_key == metric_key,
                        BetaUsageCounter.usage_date == today,
                    )
                )
            ).scalar_one_or_none()
            if row is None:
                row = BetaUsageCounter(
                    id=new_uuid(),
                    organization_id=ctx.organization_id,
                    user_id=ctx.user_id,
                    metric_key=metric_key,
                    usage_date=today,
                    count=0,
                )
                db.add(row)
                await db.flush()

            org_total = int(
                (
                    await db.execute(
                        select(func.coalesce(func.sum(BetaUsageCounter.count), 0)).where(
                            BetaUsageCounter.organization_id == ctx.organization_id,
                            BetaUsageCounter.metric_key == metric_key,
                            BetaUsageCounter.usage_date == today,
                        )
                    )
                ).scalar_one()
            )

            if enforce:
                if row.count + increment > user_limit:
                    raise RateLimitError(
                        retry_after=3600,
                        detail=(
                            f"Daily Free Beta user quota exceeded for '{metric_key}' "
                            f"({row.count}/{user_limit} used today)."
                        ),
                    )
                if org_total + increment > org_limit:
                    raise RateLimitError(
                        retry_after=3600,
                        detail=(
                            f"Daily Free Beta organization quota exceeded for '{metric_key}' "
                            f"({org_total}/{org_limit} used today)."
                        ),
                    )

            # Atomic conditional SQL increment
            upd = update(BetaUsageCounter).where(BetaUsageCounter.id == row.id)
            if enforce:
                upd = upd.where(BetaUsageCounter.count + increment <= user_limit)
            res = await db.execute(
                upd.values(count=BetaUsageCounter.count + increment, updated_at=utcnow())
            )
            if enforce and int(getattr(res, "rowcount", 0) or 0) != 1:
                await db.rollback()
                raise RateLimitError(
                    retry_after=3600,
                    detail=f"Daily Free Beta quota exceeded for '{metric_key}'.",
                )
            await db.commit()

        return cfg

    @classmethod
    @asynccontextmanager
    async def guard_execution(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        settings: Settings,
        metric_key: str,
    ) -> AsyncIterator[BetaCapacityConfig]:
        """Context manager enforcing concurrency cap and atomic daily quota for beta users."""
        cfg = await cls.get_or_init_config(db)
        enforce = cls.should_enforce_beta_quotas(ctx, settings)
        redis_client: object | None = None
        if settings.rate_limiter_backend == "redis" and settings.redis_url:
            try:
                import redis.asyncio as aioredis  # type: ignore[import-not-found]

                redis_client = aioredis.from_url(settings.redis_url, decode_responses=True)
                await _RedisConcurrencyTracker.acquire(
                    redis_client,
                    organization_id=ctx.organization_id,
                    user_id=ctx.user_id,
                    max_concurrent=cfg.max_concurrent_executions,
                    ttl_seconds=cfg.max_execution_seconds + 30,
                    enforce=enforce,
                )
            except RateLimitError:
                if redis_client is not None:
                    await redis_client.aclose()  # type: ignore[attr-defined]
                raise
            except Exception:  # noqa: BLE001
                if redis_client is not None:
                    await redis_client.aclose()  # type: ignore[attr-defined]
                redis_client = None

        if redis_client is None:
            await _CONCURRENCY_TRACKER.acquire(
                organization_id=ctx.organization_id,
                user_id=ctx.user_id,
                max_concurrent=cfg.max_concurrent_executions,
                enforce=enforce,
            )
        try:
            await cls.check_and_increment_daily_quota(
                db,
                ctx=ctx,
                settings=settings,
                metric_key=metric_key,
                increment=1,
            )
            yield cfg
        finally:
            if redis_client is not None:
                try:
                    await _RedisConcurrencyTracker.release(
                        redis_client,
                        organization_id=ctx.organization_id,
                        user_id=ctx.user_id,
                    )
                finally:
                    await redis_client.aclose()  # type: ignore[attr-defined]
            else:
                await _CONCURRENCY_TRACKER.release(
                    organization_id=ctx.organization_id,
                    user_id=ctx.user_id,
                )

    @classmethod
    async def get_user_usage_summary(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        settings: Settings,
    ) -> UserUsageSummaryResponse:
        cfg = await cls.get_or_init_config(db)
        enforce = cls.should_enforce_beta_quotas(ctx, settings)
        today = _today_utc()

        metric_specs = [
            ("agent_runs", cfg.user_daily_agent_runs, cfg.org_daily_agent_runs),
            ("workflow_runs", cfg.user_daily_workflow_runs, cfg.org_daily_workflow_runs),
            ("ai_requests", cfg.user_daily_ai_requests, cfg.org_daily_agent_runs * 2),
        ]
        metrics: list[QuotaMetricStatus] = []
        for key, u_lim, o_lim in metric_specs:
            user_used = int(
                (
                    await db.execute(
                        select(func.coalesce(func.sum(BetaUsageCounter.count), 0)).where(
                            BetaUsageCounter.organization_id == ctx.organization_id,
                            BetaUsageCounter.user_id == ctx.user_id,
                            BetaUsageCounter.metric_key == key,
                            BetaUsageCounter.usage_date == today,
                        )
                    )
                ).scalar_one()
            )
            org_used = int(
                (
                    await db.execute(
                        select(func.coalesce(func.sum(BetaUsageCounter.count), 0)).where(
                            BetaUsageCounter.organization_id == ctx.organization_id,
                            BetaUsageCounter.metric_key == key,
                            BetaUsageCounter.usage_date == today,
                        )
                    )
                ).scalar_one()
            )
            metrics.append(
                QuotaMetricStatus(
                    metric_key=key,
                    user_used_today=user_used,
                    user_daily_limit=u_lim if enforce else None,
                    org_used_today=org_used,
                    org_daily_limit=o_lim if enforce else None,
                    exempt=not enforce,
                )
            )

        return UserUsageSummaryResponse(
            usage_date=today,
            account_tier=ctx.account_tier,
            is_platform_owner=ctx.is_platform_owner,
            beta_quotas_enforced=enforce,
            active_concurrent_executions=_CONCURRENCY_TRACKER.current_for_user(ctx.user_id),
            max_concurrent_executions=cfg.max_concurrent_executions if enforce else None,
            physical_safety_limits={
                "max_execution_seconds": cfg.max_execution_seconds,
                "max_upload_bytes": cfg.max_upload_bytes,
                "max_workflow_steps": cfg.max_workflow_steps,
            },
            metrics=metrics,
            byok_notice=(
                "BYOK AI provider costs belong directly to your own provider account. "
                "NEXORA never silently consumes platform-owned paid AI credentials."
            ),
        )
