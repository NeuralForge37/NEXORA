"""Workflow 5: Controlled Multi-Agent Operations (Coordinator -> Bounded Specialists)."""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.database import new_uuid, utcnow
from app.core.exceptions import ValidationDomainError
from app.core.rbac import AuthContext
from app.core.security import AES256GCMEnvelopeCipher
from app.modules.agents.models import (
    AgentRoleType,
    ExecutionStatus,
    MultiAgentRun,
)
from app.modules.agents.schemas import (
    AgentRunRequest,
    MultiAgentRunRequest,
    MultiAgentRunResponse,
)
from app.modules.agents.service import AgentService
from app.modules.audit.models import AuditOutcome
from app.modules.audit.service import AuditService

_SENSITIVE_INTENT_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("destructive_data_action", re.compile(r"\b(delete\s+all|drop\s+table|wipe\s+database|purge\s+records)\b", re.IGNORECASE)),
    ("external_customer_message", re.compile(r"\b(send\s+(whatsapp|email|sms)\s+to\s+customer|broadcast\s+message)\b", re.IGNORECASE)),
    ("production_change", re.compile(r"\b(deploy\s+to\s+production|modify\s+production|disable\s+security)\b", re.IGNORECASE)),
    ("financial_action", re.compile(r"\b(charge\s+card|transfer\s+funds|purchase\s+license)\b", re.IGNORECASE)),
)


def _detect_sensitive_actions(task_input: str) -> list[str]:
    blocked: list[str] = []
    for label, pattern in _SENSITIVE_INTENT_PATTERNS:
        if pattern.search(task_input):
            blocked.append(label)
    return blocked


def _run_to_resp(run: MultiAgentRun) -> MultiAgentRunResponse:
    return MultiAgentRunResponse(
        id=run.id,
        organization_id=run.organization_id,
        workspace_id=run.workspace_id,
        coordinator_agent_id=run.coordinator_agent_id,
        specialist_agent_ids=list(run.specialist_agent_ids_json or []),
        task_input=run.task_input,
        status=run.status,
        delegations_used=run.delegations_used,
        max_delegations=run.max_delegations,
        execution_mode=run.execution_mode,
        final_result_json=dict(run.final_result_json or {}),
        created_at=run.created_at,
        completed_at=run.completed_at,
    )


class MultiAgentService:
    """Bounded, audited Coordinator -> Specialist orchestration with human-approval gates."""

    @staticmethod
    async def list_runs(
        db: AsyncSession, *, organization_id: str, limit: int = 25
    ) -> list[MultiAgentRunResponse]:
        rows = (
            await db.scalars(
                select(MultiAgentRun)
                .where(MultiAgentRun.organization_id == organization_id)
                .order_by(MultiAgentRun.created_at.desc())
                .limit(limit)
            )
        ).all()
        return [_run_to_resp(r) for r in rows]

    @staticmethod
    async def run_multi_agent(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        payload: MultiAgentRunRequest,
        settings: Settings,
        vault_cipher: AES256GCMEnvelopeCipher | None = None,
    ) -> MultiAgentRunResponse:
        coordinator = await AgentService.get_agent(
            db, organization_id=ctx.organization_id, agent_id=payload.coordinator_agent_id
        )
        if coordinator.role_type != AgentRoleType.COORDINATOR.value:
            raise ValidationDomainError(
                f"Agent '{coordinator.name}' must have role_type='COORDINATOR' to coordinate a multi-agent run."
            )

        specialists = []
        for spec_id in payload.specialist_agent_ids:
            if spec_id == coordinator.id:
                raise ValidationDomainError("Coordinator cannot delegate to itself.")
            spec = await AgentService.get_agent(
                db, organization_id=ctx.organization_id, agent_id=spec_id
            )
            if spec.role_type != AgentRoleType.SPECIALIST.value:
                raise ValidationDomainError(
                    f"Delegated agent '{spec.name}' must have role_type='SPECIALIST'."
                )
            specialists.append(spec)

        effective_ws = payload.workspace_id if payload.workspace_id is not None else coordinator.workspace_id

        # 1. Pre-flight guardrail: block sensitive/destructive requests for human approval
        blocked_intents = _detect_sensitive_actions(payload.task_input)
        if blocked_intents:
            final_payload: dict[str, Any] = {
                "result": (
                    "Multi-agent workflow blocked before delegation because the requested task "
                    "contains sensitive or consequential actions requiring explicit human approval."
                ),
                "evidence": [],
                "limitations": [
                    "Autonomous execution of destructive, financial, production, or external messaging actions is prohibited."
                ],
                "blocked_actions": blocked_intents,
                "specialist_executions": [],
            }
            run = MultiAgentRun(
                id=new_uuid(),
                organization_id=ctx.organization_id,
                workspace_id=effective_ws,
                coordinator_agent_id=coordinator.id,
                specialist_agent_ids_json=[s.id for s in specialists],
                actor_user_id=ctx.user_id,
                request_id=ctx.request_id,
                task_input=payload.task_input,
                status=ExecutionStatus.BLOCKED_APPROVAL_REQUIRED.value,
                delegations_used=0,
                max_delegations=payload.max_delegations,
                execution_mode="SIMULATION" if coordinator.provider == "simulation" else "LIVE",
                final_result_json=final_payload,
                completed_at=utcnow(),
            )
            db.add(run)
            await db.flush()
            async with AuditService.org_chain_guard(ctx.organization_id):
                await AuditService.append_event(
                    db,
                    organization_id=ctx.organization_id,
                    actor_user_id=ctx.user_id,
                    action="multi_agent.blocked_approval",
                    resource_type="multi_agent_run",
                    resource_id=run.id,
                    outcome=AuditOutcome.DENIED,
                    request_id=ctx.request_id,
                    execution_mode=run.execution_mode,
                    metadata={
                        "coordinator_id": coordinator.id,
                        "blocked_actions": blocked_intents,
                    },
                )
                await db.commit()
            return _run_to_resp(run)

        # 2. Bounded specialist delegations (strictly capped at max_delegations)
        bounded_specialists = specialists[: payload.max_delegations]
        skipped_specialists = specialists[payload.max_delegations :]
        specialist_summaries: list[dict[str, Any]] = []
        evidence_items: list[str] = []
        limitations: list[str] = []
        blocked_actions: list[str] = []
        delegations_used = 0

        if skipped_specialists:
            limitations.append(
                f"Delegation limit enforced (max_delegations={payload.max_delegations}): "
                f"skipped {len(skipped_specialists)} additional specialist(s)."
            )

        for spec in bounded_specialists:
            delegations_used += 1
            subtask_prompt = (
                f"[DELEGATED SUBTASK FROM COORDINATOR '{coordinator.name}'] "
                f"Focus strictly on your specialist scope ({spec.description or spec.name}). "
                f"Task: {payload.task_input}"
            )
            spec_exec = await AgentService.run_agent(
                db,
                ctx=ctx,
                agent_id=spec.id,
                payload=AgentRunRequest(input_text=subtask_prompt, workspace_id=effective_ws),
                settings=settings,
                output_schema_override="specialist_report",
                vault_cipher=vault_cipher,
            )
            report = spec_exec.structured_output_json or {}
            specialist_summaries.append(
                {
                    "specialist_agent_id": spec.id,
                    "specialist_name": spec.name,
                    "execution_id": spec_exec.id,
                    "status": spec_exec.status,
                    "summary": report.get("specialist_summary") or spec_exec.output_text,
                    "evidence_refs": report.get("evidence_refs", []),
                    "error_message": spec_exec.error_message,
                }
            )
            for ref in report.get("evidence_refs", []):
                if ref not in evidence_items:
                    evidence_items.append(str(ref))
            for lim in report.get("limitations", []):
                if lim not in limitations:
                    limitations.append(str(lim))
            if spec_exec.status == ExecutionStatus.BLOCKED_APPROVAL_REQUIRED.value:
                blocked_actions.append(
                    f"specialist:{spec.name}:{spec_exec.error_message or 'approval_required'}"
                )

        # 3. Coordinator synthesis (bounded read-only summary)
        synthesis_input = (
            f"Synthesize bounded specialist findings for task: {payload.task_input[:400]}. "
            f"Specialists completed: {delegations_used}."
        )
        coord_exec = await AgentService.run_agent(
            db,
            ctx=ctx,
            agent_id=coordinator.id,
            payload=AgentRunRequest(input_text=synthesis_input, workspace_id=effective_ws),
            settings=settings,
            output_schema_override="generic_answer",
            vault_cipher=vault_cipher,
        )
        coord_structured = coord_exec.structured_output_json or {}
        if coord_structured.get("limitations"):
            for lim in coord_structured["limitations"]:
                if lim not in limitations:
                    limitations.append(str(lim))

        overall_status = (
            ExecutionStatus.BLOCKED_APPROVAL_REQUIRED.value
            if blocked_actions
            else ExecutionStatus.FAILED.value
            if coord_exec.status != ExecutionStatus.COMPLETED.value
            else ExecutionStatus.COMPLETED.value
        )
        final_result: dict[str, Any] = {
            "result": coord_structured.get("summary") or coord_exec.output_text,
            "evidence": evidence_items,
            "limitations": limitations,
            "blocked_actions": blocked_actions,
            "coordinator_execution_id": coord_exec.id,
            "specialist_executions": specialist_summaries,
        }

        run = MultiAgentRun(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            workspace_id=effective_ws,
            coordinator_agent_id=coordinator.id,
            specialist_agent_ids_json=[s.id for s in bounded_specialists],
            actor_user_id=ctx.user_id,
            request_id=ctx.request_id,
            task_input=payload.task_input,
            status=overall_status,
            delegations_used=delegations_used,
            max_delegations=payload.max_delegations,
            execution_mode=coord_exec.execution_mode,
            final_result_json=final_result,
            completed_at=utcnow(),
        )
        db.add(run)
        await db.flush()
        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                actor_user_id=ctx.user_id,
                action="multi_agent.executed",
                resource_type="multi_agent_run",
                resource_id=run.id,
                outcome=(
                    AuditOutcome.SUCCESS
                    if overall_status == ExecutionStatus.COMPLETED.value
                    else AuditOutcome.DENIED
                    if overall_status == ExecutionStatus.BLOCKED_APPROVAL_REQUIRED.value
                    else AuditOutcome.FAILURE
                ),
                request_id=ctx.request_id,
                execution_mode=run.execution_mode,
                metadata={
                    "coordinator_id": coordinator.id,
                    "delegations_used": delegations_used,
                    "max_delegations": payload.max_delegations,
                    "status": overall_status,
                    "blocked_actions_count": len(blocked_actions),
                },
            )
            await db.commit()

        return _run_to_resp(run)
