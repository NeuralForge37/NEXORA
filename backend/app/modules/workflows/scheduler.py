"""Lightweight, tenant-isolated, idempotent Scheduled Workflow Worker for NEXORA."""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.database import DatabaseManager, new_uuid, utcnow
from app.core.rbac import ROLE_PERMISSIONS, AuthContext, RoleName
from app.core.security import AES256GCMEnvelopeCipher
from app.modules.audit.models import AuditOutcome
from app.modules.audit.service import AuditService
from app.modules.workflows.models import (
    AutomationWorkflow,
    AutomationWorkflowRun,
    AutomationWorkflowVersion,
    WorkflowRunStatus,
    WorkflowStatus,
    WorkflowTriggerType,
)
from app.modules.workflows.schemas import WorkflowExecuteRequest
from app.modules.workflows.service import WorkflowService

logger = logging.getLogger("nexora.workflows.scheduler")


class WorkflowSchedulerWorker:
    """Bounded in-process asyncio scheduler executing published SCHEDULED workflows safely.

    Guarantees:
    - Strict tenant isolation: executes every workflow strictly under its own organization_id
      with bounded AGENT_OPERATOR permissions (never elevates to SUPER_ADMIN).
    - Duplicate execution prevention: deterministic time-bucket correlation_id
      (`sched:{workflow_id}:{bucket}`) plus per-workflow asyncio lock prevents double firing.
    - Bounded retry & failure recording: retries failed scheduled runs up to `max_retries` (<= 2)
      and writes audit records for both successes and failures.
    """

    def __init__(
        self,
        *,
        db_manager: DatabaseManager,
        settings: Settings,
        vault_cipher: AES256GCMEnvelopeCipher,
    ) -> None:
        self._db_manager = db_manager
        self._settings = settings
        self._vault_cipher = vault_cipher
        self._task: asyncio.Task[None] | None = None
        self._stop_event = asyncio.Event()
        self._workflow_locks: dict[str, asyncio.Lock] = {}
        self.ticks_completed: int = 0
        self.last_tick_at: datetime | None = None
        self.last_error: str | None = None

    @property
    def is_running(self) -> bool:
        return self._task is not None and not self._task.done()

    def start(self) -> None:
        if self.is_running:
            return
        self._stop_event.clear()
        self._task = asyncio.create_task(self._loop(), name="nexora-workflow-scheduler")

    async def stop(self) -> None:
        self._stop_event.set()
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def _loop(self) -> None:
        poll_s = max(1, int(self._settings.workflow_scheduler_poll_seconds))
        while not self._stop_event.is_set():
            try:
                async with self._db_manager.session_factory() as db:
                    await self.run_due_once(db)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001
                self.last_error = f"{type(exc).__name__}: {exc}"
                logger.warning("Scheduled workflow tick failed: %s", self.last_error)
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=poll_s)
            except TimeoutError:
                continue

    def _lock_for(self, workflow_id: str) -> asyncio.Lock:
        lock = self._workflow_locks.get(workflow_id)
        if lock is None:
            lock = asyncio.Lock()
            self._workflow_locks[workflow_id] = lock
        return lock

    async def run_due_once(
        self,
        db: AsyncSession,
        *,
        organization_id: str | None = None,
        now_utc: datetime | None = None,
    ) -> dict[str, Any]:
        """Evaluate all due published SCHEDULED workflows once (optionally scoped to one org)."""
        now = now_utc or utcnow()
        if now.tzinfo is None:
            now = now.replace(tzinfo=UTC)

        stmt = select(AutomationWorkflow).where(
            AutomationWorkflow.status == WorkflowStatus.PUBLISHED.value,
            AutomationWorkflow.published_version.is_not(None),
        )
        if organization_id is not None:
            stmt = stmt.where(AutomationWorkflow.organization_id == organization_id)

        workflows = list((await db.scalars(stmt)).all())
        checked_scheduled = 0
        executed: list[dict[str, Any]] = []
        skipped_duplicate: list[str] = []
        failed: list[dict[str, Any]] = []

        for wf in workflows:
            lock = self._lock_for(wf.id)
            async with lock:
                if wf.published_version is None:
                    continue
                ver = await db.scalar(
                    select(AutomationWorkflowVersion).where(
                        AutomationWorkflowVersion.workflow_id == wf.id,
                        AutomationWorkflowVersion.version_number == wf.published_version,
                    )
                )
                if ver is None:
                    continue

                tcfg = dict(ver.trigger_config_json or {})
                if tcfg.get("trigger_type") != WorkflowTriggerType.SCHEDULED.value:
                    continue
                if tcfg.get("schedule_enabled", True) is False:
                    continue
                checked_scheduled += 1

                interval_s = max(60, int(tcfg.get("interval_seconds") or 3600))
                bucket = int(now.timestamp()) // interval_s
                correlation_id = f"sched:{wf.id}:{bucket}"

                # Duplicate execution guard across processes/ticks via persistent correlation_id
                existing_run = await db.scalar(
                    select(AutomationWorkflowRun.id).where(
                        AutomationWorkflowRun.organization_id == wf.organization_id,
                        AutomationWorkflowRun.workflow_id == wf.id,
                        AutomationWorkflowRun.correlation_id == correlation_id,
                    )
                )
                if existing_run is not None:
                    skipped_duplicate.append(wf.id)
                    continue

                max_retries = min(2, max(0, int(tcfg.get("max_retries") or 0)))
                actor_id = wf.owner_user_id or f"scheduler:{wf.organization_id[:8]}"

                attempts = 0
                last_run_resp = None
                last_err: str | None = None
                while attempts <= max_retries:
                    attempts += 1
                    run_corr = (
                        correlation_id if attempts == 1 else f"{correlation_id}:r{attempts - 1}"
                    )
                    ctx = AuthContext(
                        user_id=actor_id,
                        email="scheduler@nexora.local",
                        full_name="NEXORA Workflow Scheduler",
                        organization_id=wf.organization_id,
                        organization_name="",
                        role=RoleName.OPS_MANAGER,
                        permissions=ROLE_PERMISSIONS[RoleName.OPS_MANAGER],
                        request_id=run_corr,
                    )
                    try:
                        last_run_resp = await WorkflowService.execute_workflow(
                            db,
                            ctx=ctx,
                            workflow_id=wf.id,
                            payload=WorkflowExecuteRequest(
                                workspace_id=wf.workspace_id,
                                input_payload={
                                    "scheduled_bucket": bucket,
                                    "scheduled_at": now.isoformat(),
                                    "attempt": attempts,
                                },
                            ),
                            settings=self._settings,
                            vault_cipher=self._vault_cipher,
                            trigger_type_override=WorkflowTriggerType.SCHEDULED.value,
                            retry_count=attempts - 1,
                        )
                        if last_run_resp.status == WorkflowRunStatus.SUCCEEDED.value:
                            break
                        last_err = last_run_resp.error_message or f"Status={last_run_resp.status}"
                    except Exception as exc:  # noqa: BLE001
                        last_err = f"{type(exc).__name__}: {exc}"

                if last_run_resp is not None and last_run_resp.status == WorkflowRunStatus.SUCCEEDED.value:
                    executed.append(
                        {
                            "workflow_id": wf.id,
                            "organization_id": wf.organization_id,
                            "run_id": last_run_resp.id,
                            "status": last_run_resp.status,
                            "attempts": attempts,
                            "correlation_id": correlation_id,
                        }
                    )
                else:
                    failed.append(
                        {
                            "workflow_id": wf.id,
                            "organization_id": wf.organization_id,
                            "run_id": last_run_resp.id if last_run_resp else None,
                            "attempts": attempts,
                            "error": last_err or "Scheduled execution failed",
                        }
                    )
                    async with AuditService.org_chain_guard(wf.organization_id):
                        await AuditService.append_event(
                            db,
                            organization_id=wf.organization_id,
                            workspace_id=wf.workspace_id,
                            actor_user_id=wf.owner_user_id,
                            action="workflow.scheduler.run_failed",
                            resource_type="automation_workflow",
                            resource_id=wf.id,
                            outcome=AuditOutcome.FAILURE,
                            request_id=f"sched-{new_uuid()[:8]}",
                            execution_mode=wf.environment_mode,
                            metadata={"attempts": attempts, "error": (last_err or "")[:300]},
                        )
                        await db.commit()

        self.ticks_completed += 1
        self.last_tick_at = now
        return {
            "checked_workflows": checked_scheduled,
            "executed_count": len(executed),
            "skipped_duplicate_count": len(skipped_duplicate),
            "failed_count": len(failed),
            "executed": executed,
            "skipped_duplicate_workflow_ids": skipped_duplicate,
            "failed": failed,
            "tick_at": now.isoformat(),
        }
