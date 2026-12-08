"""Reusable organization-scoped idempotency engine with concurrent duplicate safety."""

from __future__ import annotations

import asyncio
import hashlib
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any, ClassVar

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import new_uuid, utcnow
from app.core.exceptions import ConflictError, ValidationDomainError
from app.modules.integrations.models import IdempotencyRecord, IdempotencyStatus


def compute_payload_digest(raw_payload: bytes | dict[str, Any]) -> str:
    """Compute canonical SHA-256 digest of a webhook or action payload."""
    if isinstance(raw_payload, bytes):
        return hashlib.sha256(raw_payload).hexdigest()
    canonical = json.dumps(raw_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


@dataclass(frozen=True)
class IdempotencyClaimResult:
    is_duplicate: bool
    record_id: str
    previous_result: dict[str, Any] | None = None


class IdempotencyService:
    """Transactional idempotency guard handling duplicates, payload conflicts, and concurrency."""

    _key_locks: ClassVar[dict[str, asyncio.Lock]] = {}

    @classmethod
    def _get_lock(cls, organization_id: str, source: str, key: str) -> asyncio.Lock:
        composite = f"{organization_id}:{source}:{key}"
        lock = cls._key_locks.get(composite)
        if lock is None:
            lock = asyncio.Lock()
            cls._key_locks[composite] = lock
        return lock

    @classmethod
    @asynccontextmanager
    async def key_guard(cls, organization_id: str, source: str, key: str) -> AsyncIterator[None]:
        """Serialize concurrent requests sharing the same org+source+idempotency_key."""
        async with cls._get_lock(organization_id, source, key):
            yield

    @classmethod
    async def claim(
        cls,
        db: AsyncSession,
        *,
        organization_id: str,
        source: str,
        event_type: str,
        idempotency_key: str,
        payload_sha256: str,
        already_locked: bool = False,
    ) -> IdempotencyClaimResult:
        """Atomically claim an idempotency key or return duplicate/conflict status."""
        cleaned_key = (idempotency_key or "").strip()
        if not cleaned_key or len(cleaned_key) > 160:
            raise ValidationDomainError(
                "A valid Idempotency-Key (1..160 characters) is required for this operation."
            )

        async def _claim_body() -> IdempotencyClaimResult:
            existing = await db.scalar(
                select(IdempotencyRecord).where(
                    IdempotencyRecord.organization_id == organization_id,
                    IdempotencyRecord.source == source,
                    IdempotencyRecord.idempotency_key == cleaned_key,
                )
            )
            if existing is not None:
                if existing.payload_sha256 != payload_sha256:
                    raise ConflictError(
                        "Idempotency conflict: key was already used with a different request payload."
                    )
                if existing.status == IdempotencyStatus.FAILED.value:
                    # Allow safe recovery after a prior failed attempt with identical payload
                    existing.status = IdempotencyStatus.PROCESSING.value
                    existing.updated_at = utcnow()
                    await db.flush()
                    return IdempotencyClaimResult(is_duplicate=False, record_id=existing.id)
                return IdempotencyClaimResult(
                    is_duplicate=True,
                    record_id=existing.id,
                    previous_result=dict(existing.result_ref_json or {}),
                )

            rec = IdempotencyRecord(
                id=new_uuid(),
                organization_id=organization_id,
                source=source,
                event_type=event_type,
                idempotency_key=cleaned_key,
                payload_sha256=payload_sha256,
                status=IdempotencyStatus.PROCESSING.value,
                result_ref_json={},
            )
            db.add(rec)
            try:
                await db.flush()
            except IntegrityError:
                await db.rollback()
                raced = await db.scalar(
                    select(IdempotencyRecord).where(
                        IdempotencyRecord.organization_id == organization_id,
                        IdempotencyRecord.source == source,
                        IdempotencyRecord.idempotency_key == cleaned_key,
                    )
                )
                if raced is not None and raced.payload_sha256 != payload_sha256:
                    raise ConflictError(
                        "Idempotency conflict: concurrent key reused with different payload."
                    ) from None
                return IdempotencyClaimResult(
                    is_duplicate=True,
                    record_id=raced.id if raced else rec.id,
                    previous_result=dict(raced.result_ref_json or {}) if raced else {},
                )

            return IdempotencyClaimResult(is_duplicate=False, record_id=rec.id)

        if already_locked:
            return await _claim_body()
        async with cls._get_lock(organization_id, source, cleaned_key):
            return await _claim_body()

    @staticmethod
    async def mark_completed(
        db: AsyncSession,
        *,
        record_id: str,
        result_ref: dict[str, Any],
    ) -> None:
        rec = await db.scalar(select(IdempotencyRecord).where(IdempotencyRecord.id == record_id))
        if rec is not None:
            rec.status = IdempotencyStatus.COMPLETED.value
            rec.result_ref_json = result_ref
            rec.updated_at = utcnow()
            await db.flush()

    @staticmethod
    async def mark_failed(
        db: AsyncSession,
        *,
        record_id: str,
        error_summary: str,
    ) -> None:
        rec = await db.scalar(select(IdempotencyRecord).where(IdempotencyRecord.id == record_id))
        if rec is not None:
            rec.status = IdempotencyStatus.FAILED.value
            rec.result_ref_json = {"error": error_summary[:300]}
            rec.updated_at = utcnow()
            await db.flush()
