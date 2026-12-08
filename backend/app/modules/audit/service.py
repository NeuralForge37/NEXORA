"""Append-only hash-chained Audit Trail service with concurrency & transaction safety."""

from __future__ import annotations

import asyncio
import hashlib
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any, ClassVar

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import new_uuid, utcnow
from app.core.logging import redact_sensitive_data
from app.core.schemas import PaginationMeta
from app.modules.audit.models import AuditLog, AuditOutcome
from app.modules.auth.models import Organization

GENESIS_HASH = "GENESIS"


def _canonical_timestamp(dt: datetime) -> str:
    """Normalize datetime across SQLite (naive) and PostgreSQL (tz-aware) for hashing."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    else:
        dt = dt.astimezone(UTC)
    return dt.isoformat(timespec="microseconds")


def compute_audit_hash(
    *,
    organization_id: str,
    workspace_id: str | None,
    sequence_number: int,
    actor_user_id: str | None,
    actor_email: str | None,
    action: str,
    resource_type: str,
    resource_id: str | None,
    outcome: str,
    request_id: str,
    execution_mode: str,
    metadata_json: dict[str, Any],
    prev_hash: str,
    created_at: datetime,
) -> str:
    """Compute deterministic SHA-256 hash chaining an audit entry to its predecessor."""
    canonical_payload = {
        "organization_id": organization_id,
        "workspace_id": workspace_id,
        "sequence_number": sequence_number,
        "actor_user_id": actor_user_id,
        "actor_email": actor_email,
        "action": action,
        "resource_type": resource_type,
        "resource_id": resource_id,
        "outcome": outcome,
        "request_id": request_id,
        "execution_mode": execution_mode,
        "metadata_json": metadata_json,
        "prev_hash": prev_hash,
        "created_at": _canonical_timestamp(created_at),
    }
    encoded = json.dumps(canonical_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


class AuditService:
    """Manages append-only, redacted, hash-chained audit logs per organization."""

    _org_locks: ClassVar[dict[str, asyncio.Lock]] = {}

    @classmethod
    def get_org_lock(cls, organization_id: str) -> asyncio.Lock:
        """Return a process-local asyncio lock per organization for chain tip serialization."""
        lock = cls._org_locks.get(organization_id)
        if lock is None:
            lock = asyncio.Lock()
            cls._org_locks[organization_id] = lock
        return lock

    @classmethod
    @asynccontextmanager
    async def org_chain_guard(cls, organization_id: str) -> AsyncIterator[None]:
        """Serialize concurrent tip reads+commits for an organization within this process."""
        async with cls.get_org_lock(organization_id):
            yield

    @staticmethod
    async def append_event(
        db: AsyncSession,
        *,
        organization_id: str,
        action: str,
        resource_type: str,
        outcome: AuditOutcome | str = AuditOutcome.SUCCESS,
        request_id: str = "-",
        execution_mode: str = "SIMULATION",
        workspace_id: str | None = None,
        actor_user_id: str | None = None,
        actor_email: str | None = None,
        resource_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> AuditLog:
        """Append an audit log entry inside the caller's active database transaction.

        Caller should commit/rollback the session atomically with the domain mutation.
        For PostgreSQL, `FOR UPDATE` on the Organization row serializes cross-process writers;
        caller should hold `AuditService.org_chain_guard(organization_id)` when running
        concurrent tasks in the same async process (especially on SQLite).
        """
        dialect_name = db.bind.dialect.name if db.bind is not None else "sqlite"
        if dialect_name == "postgresql":
            await db.execute(
                select(Organization.id)
                .where(Organization.id == organization_id)
                .with_for_update()
            )

        tip_stmt = (
            select(AuditLog.sequence_number, AuditLog.record_hash)
            .where(AuditLog.organization_id == organization_id)
            .order_by(AuditLog.sequence_number.desc())
            .limit(1)
        )
        tip = (await db.execute(tip_stmt)).first()
        if tip is None:
            next_seq = 1
            prev_hash = GENESIS_HASH
        else:
            next_seq = int(tip[0]) + 1
            prev_hash = str(tip[1])

        sanitized_meta = redact_sensitive_data(metadata or {})
        if not isinstance(sanitized_meta, dict):
            sanitized_meta = {"value": sanitized_meta}

        outcome_str = outcome.value if isinstance(outcome, AuditOutcome) else str(outcome)
        created_at = utcnow()
        record_hash = compute_audit_hash(
            organization_id=organization_id,
            workspace_id=workspace_id,
            sequence_number=next_seq,
            actor_user_id=actor_user_id,
            actor_email=actor_email,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            outcome=outcome_str,
            request_id=request_id,
            execution_mode=execution_mode,
            metadata_json=sanitized_meta,
            prev_hash=prev_hash,
            created_at=created_at,
        )

        entry = AuditLog(
            id=new_uuid(),
            organization_id=organization_id,
            workspace_id=workspace_id,
            sequence_number=next_seq,
            actor_user_id=actor_user_id,
            actor_email=actor_email,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            outcome=outcome_str,
            request_id=request_id,
            execution_mode=execution_mode,
            metadata_json=sanitized_meta,
            prev_hash=prev_hash,
            record_hash=record_hash,
            created_at=created_at,
        )
        db.add(entry)
        await db.flush()
        return entry

    @classmethod
    async def record_and_commit(
        cls,
        db: AsyncSession,
        *,
        organization_id: str,
        action: str,
        resource_type: str,
        outcome: AuditOutcome | str = AuditOutcome.SUCCESS,
        request_id: str = "-",
        execution_mode: str = "SIMULATION",
        workspace_id: str | None = None,
        actor_user_id: str | None = None,
        actor_email: str | None = None,
        resource_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> AuditLog:
        """Append and immediately commit a standalone audit event under the org chain guard."""
        async with cls.org_chain_guard(organization_id):
            entry = await cls.append_event(
                db,
                organization_id=organization_id,
                action=action,
                resource_type=resource_type,
                outcome=outcome,
                request_id=request_id,
                execution_mode=execution_mode,
                workspace_id=workspace_id,
                actor_user_id=actor_user_id,
                actor_email=actor_email,
                resource_id=resource_id,
                metadata=metadata,
            )
            await db.commit()
            return entry

    @staticmethod
    async def list_logs(
        db: AsyncSession,
        *,
        organization_id: str,
        page: int = 1,
        page_size: int = 25,
        action: str | None = None,
        workspace_id: str | None = None,
        resource_type: str | None = None,
        outcome: str | None = None,
    ) -> tuple[list[AuditLog], PaginationMeta]:
        """List tenant-scoped audit logs in reverse chronological order."""
        filters = [AuditLog.organization_id == organization_id]
        if action:
            filters.append(AuditLog.action == action)
        if workspace_id:
            filters.append(AuditLog.workspace_id == workspace_id)
        if resource_type:
            filters.append(AuditLog.resource_type == resource_type)
        if outcome:
            filters.append(AuditLog.outcome == outcome)

        count_stmt = select(func.count(AuditLog.id)).where(*filters)
        total_items = int((await db.execute(count_stmt)).scalar_one())
        total_pages = max(1, (total_items + page_size - 1) // page_size)

        stmt = (
            select(AuditLog)
            .where(*filters)
            .order_by(AuditLog.sequence_number.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        rows = list((await db.execute(stmt)).scalars().all())
        pagination = PaginationMeta(
            page=page,
            page_size=page_size,
            total_items=total_items,
            total_pages=total_pages,
        )
        return rows, pagination

    @staticmethod
    async def verify_chain(db: AsyncSession, *, organization_id: str) -> dict[str, Any]:
        """Verify contiguous sequences and SHA-256 hash chain for an organization."""
        stmt = (
            select(AuditLog)
            .where(AuditLog.organization_id == organization_id)
            .order_by(AuditLog.sequence_number.asc())
        )
        logs = list((await db.execute(stmt)).scalars().all())
        if not logs:
            return {
                "valid": True,
                "checked_count": 0,
                "latest_sequence": 0,
                "broken_at_sequence": None,
                "reason": None,
            }

        expected_seq = 1
        expected_prev_hash = GENESIS_HASH
        for entry in logs:
            if entry.sequence_number != expected_seq:
                return {
                    "valid": False,
                    "checked_count": expected_seq - 1,
                    "latest_sequence": logs[-1].sequence_number,
                    "broken_at_sequence": entry.sequence_number,
                    "reason": f"Expected sequence {expected_seq}, found {entry.sequence_number}.",
                }
            if entry.prev_hash != expected_prev_hash:
                return {
                    "valid": False,
                    "checked_count": expected_seq - 1,
                    "latest_sequence": logs[-1].sequence_number,
                    "broken_at_sequence": entry.sequence_number,
                    "reason": "prev_hash mismatch detected.",
                }
            recomputed = compute_audit_hash(
                organization_id=entry.organization_id,
                workspace_id=entry.workspace_id,
                sequence_number=entry.sequence_number,
                actor_user_id=entry.actor_user_id,
                actor_email=entry.actor_email,
                action=entry.action,
                resource_type=entry.resource_type,
                resource_id=entry.resource_id,
                outcome=entry.outcome,
                request_id=entry.request_id,
                execution_mode=entry.execution_mode,
                metadata_json=entry.metadata_json,
                prev_hash=entry.prev_hash,
                created_at=entry.created_at,
            )
            if recomputed != entry.record_hash:
                return {
                    "valid": False,
                    "checked_count": expected_seq - 1,
                    "latest_sequence": logs[-1].sequence_number,
                    "broken_at_sequence": entry.sequence_number,
                    "reason": "record_hash integrity check failed (tampering detected).",
                }
            expected_prev_hash = entry.record_hash
            expected_seq += 1

        return {
            "valid": True,
            "checked_count": len(logs),
            "latest_sequence": logs[-1].sequence_number,
            "broken_at_sequence": None,
            "reason": None,
        }
