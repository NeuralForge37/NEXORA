"""Tenant-isolated Workflow Automation Center & Deterministic Execution Engine (Module 10)."""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.database import new_uuid, utcnow
from app.core.exceptions import (
    AppError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationDomainError,
)
from app.core.rbac import ROLE_PERMISSIONS, AuthContext, Permission, RoleName
from app.core.security import AES256GCMEnvelopeCipher
from app.modules.agents.schemas import AgentRunRequest
from app.modules.agents.service import AgentService
from app.modules.audit.models import AuditOutcome
from app.modules.audit.service import AuditService
from app.modules.crm.schemas import CompanyCreateRequest
from app.modules.crm.service import CRMService
from app.modules.integrations.schemas import APIConnectorExecuteRequest
from app.modules.integrations.service import IntegrationHubService
from app.modules.mcp_gateway.models import MCPExecutionStatus
from app.modules.mcp_gateway.schemas import MCPToolExecuteRequest
from app.modules.mcp_gateway.security import compute_arguments_hash, redact_mcp_payload
from app.modules.mcp_gateway.service import MCPGatewayService
from app.modules.operations.models import TaskPriority, TaskStatus
from app.modules.operations.schemas import TaskCreateRequest, TaskTransitionRequest
from app.modules.operations.service import OperationsService
from app.modules.rag.schemas import RAGQueryRequest
from app.modules.rag.service import RAGService
from app.modules.workflows.conditions import (
    apply_safe_data_mapping,
    evaluate_condition,
    validate_condition_node,
)
from app.modules.workflows.models import (
    AutomationWorkflow,
    AutomationWorkflowApproval,
    AutomationWorkflowRun,
    AutomationWorkflowStepRun,
    AutomationWorkflowVersion,
    WorkflowRunStatus,
    WorkflowStatus,
    WorkflowStepStatus,
    WorkflowTriggerType,
)
from app.modules.workflows.schemas import (
    WorkflowApprovalDecisionRequest,
    WorkflowApprovalResponse,
    WorkflowCreateRequest,
    WorkflowExecuteRequest,
    WorkflowResponse,
    WorkflowRunResponse,
    WorkflowStepRunResponse,
    WorkflowValidationResponse,
    WorkflowVersionCreateRequest,
    WorkflowVersionResponse,
    WorkflowVersionUpdateRequest,
)
from app.modules.workspaces.models import Workspace


@dataclass(frozen=True)
class WorkflowActionSpec:
    action_type: str
    description: str
    risk_class: str
    required_permission: Permission
    is_idempotent: bool
    timeout_seconds: int
    default_requires_approval: bool


WORKFLOW_ACTION_CATALOG: dict[str, WorkflowActionSpec] = {
    "crm_lookup_companies": WorkflowActionSpec(
        action_type="crm_lookup_companies",
        description="Read-only CRM company lookup within caller organization/workspace.",
        risk_class="READ_ONLY",
        required_permission=Permission.CRM_READ,
        is_idempotent=True,
        timeout_seconds=10,
        default_requires_approval=False,
    ),
    "crm_create_company": WorkflowActionSpec(
        action_type="crm_create_company",
        description="Create a CRM company record (non-idempotent write; audited).",
        risk_class="SENSITIVE_WRITE",
        required_permission=Permission.CRM_WRITE,
        is_idempotent=False,
        timeout_seconds=10,
        default_requires_approval=False,
    ),
    "ops_create_task": WorkflowActionSpec(
        action_type="ops_create_task",
        description="Create an internal operational task in Business Operations.",
        risk_class="LOW_RISK_WRITE",
        required_permission=Permission.OPS_WRITE,
        is_idempotent=False,
        timeout_seconds=10,
        default_requires_approval=False,
    ),
    "ops_update_task_status": WorkflowActionSpec(
        action_type="ops_update_task_status",
        description="Transition an operational task status via controlled workflow rules.",
        risk_class="LOW_RISK_WRITE",
        required_permission=Permission.OPS_WRITE,
        is_idempotent=True,
        timeout_seconds=10,
        default_requires_approval=False,
    ),
    "rag_retrieve_knowledge": WorkflowActionSpec(
        action_type="rag_retrieve_knowledge",
        description="Tenant-isolated RAG knowledge retrieval returning ranked chunks.",
        risk_class="READ_ONLY",
        required_permission=Permission.RAG_READ,
        is_idempotent=True,
        timeout_seconds=10,
        default_requires_approval=False,
    ),
    "ai_agent_run": WorkflowActionSpec(
        action_type="ai_agent_run",
        description="Execute an approved AI Agent respecting its Stage 4 guardrails & allowlist.",
        risk_class="LOW_RISK_WRITE",
        required_permission=Permission.AGENTS_RUN,
        is_idempotent=False,
        timeout_seconds=20,
        default_requires_approval=False,
    ),
    "mcp_tool_execute": WorkflowActionSpec(
        action_type="mcp_tool_execute",
        description="Invoke an approved MCP tool through Stage 5 centralized MCPPolicyEngine.",
        risk_class="SENSITIVE_WRITE",
        required_permission=Permission.MCP_TOOLS_EXECUTE,
        is_idempotent=False,
        timeout_seconds=20,
        default_requires_approval=False,
    ),
    "http_connector_request": WorkflowActionSpec(
        action_type="http_connector_request",
        description="Execute an SSRF-validated HTTP call through an authorized API Connector.",
        risk_class="SENSITIVE_WRITE",
        required_permission=Permission.CONNECTORS_WRITE,
        is_idempotent=False,
        timeout_seconds=15,
        default_requires_approval=False,
    ),
    "condition_branch": WorkflowActionSpec(
        action_type="condition_branch",
        description="Safe deterministic conditional branch (zero eval/exec).",
        risk_class="READ_ONLY",
        required_permission=Permission.WORKFLOWS_EXECUTE,
        is_idempotent=True,
        timeout_seconds=2,
        default_requires_approval=False,
    ),
    "data_map_transform": WorkflowActionSpec(
        action_type="data_map_transform",
        description="Safe JSON key/value mapping and context field projection.",
        risk_class="READ_ONLY",
        required_permission=Permission.WORKFLOWS_EXECUTE,
        is_idempotent=True,
        timeout_seconds=2,
        default_requires_approval=False,
    ),
    "human_approval_gate": WorkflowActionSpec(
        action_type="human_approval_gate",
        description="Pause workflow and require a single-use bound human approval before proceeding.",
        risk_class="SENSITIVE_WRITE",
        required_permission=Permission.WORKFLOWS_EXECUTE,
        is_idempotent=True,
        timeout_seconds=5,
        default_requires_approval=True,
    ),
    "emit_notification_event": WorkflowActionSpec(
        action_type="emit_notification_event",
        description="Record an internal workflow result & notification event (no unapproved external send).",
        risk_class="READ_ONLY",
        required_permission=Permission.WORKFLOWS_EXECUTE,
        is_idempotent=True,
        timeout_seconds=5,
        default_requires_approval=False,
    ),
}


def _ensure_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def _ver_to_resp(v: AutomationWorkflowVersion) -> WorkflowVersionResponse:
    return WorkflowVersionResponse(
        id=v.id,
        workflow_id=v.workflow_id,
        version_number=v.version_number,
        status=v.status,
        trigger_config=dict(v.trigger_config_json or {}),
        steps=list(v.steps_json or []),
        changelog=v.changelog,
        published_at=v.published_at,
        created_at=v.created_at,
    )


def _wf_to_resp(
    wf: AutomationWorkflow, versions: list[AutomationWorkflowVersion] | None = None
) -> WorkflowResponse:
    return WorkflowResponse(
        id=wf.id,
        organization_id=wf.organization_id,
        workspace_id=wf.workspace_id,
        name=wf.name,
        slug=wf.slug,
        description=wf.description,
        environment_mode=wf.environment_mode,
        status=wf.status,
        latest_version=wf.latest_version,
        published_version=wf.published_version,
        max_steps=wf.max_steps,
        timeout_seconds=wf.timeout_seconds,
        owner_user_id=wf.owner_user_id,
        created_at=wf.created_at,
        updated_at=wf.updated_at,
        versions=[_ver_to_resp(v) for v in (versions or [])],
    )


def _step_run_to_resp(s: AutomationWorkflowStepRun) -> WorkflowStepRunResponse:
    return WorkflowStepRunResponse(
        id=s.id,
        step_index=s.step_index,
        step_id=s.step_id,
        action_type=s.action_type,
        risk_class=s.risk_class,
        status=s.status,
        retry_count=s.retry_count,
        input_summary=dict(s.input_summary_json or {}),
        output_summary=dict(s.output_summary_json or {}),
        error_message=s.error_message,
        duration_ms=s.duration_ms,
        approval_id=s.approval_id,
        created_at=s.created_at,
    )


def _run_to_resp(
    run: AutomationWorkflowRun, steps: list[AutomationWorkflowStepRun]
) -> WorkflowRunResponse:
    return WorkflowRunResponse(
        id=run.id,
        organization_id=run.organization_id,
        workspace_id=run.workspace_id,
        workflow_id=run.workflow_id,
        version_number=run.version_number,
        trigger_type=run.trigger_type,
        environment_mode=run.environment_mode,
        correlation_id=run.correlation_id,
        status=run.status,
        input_payload=dict(run.input_payload_json or {}),
        output_payload=dict(run.output_payload_json or {}),
        error_message=run.error_message,
        retry_count=run.retry_count,
        nesting_depth=run.nesting_depth,
        actor_user_id=run.actor_user_id,
        started_at=run.started_at,
        completed_at=run.completed_at,
        steps=[_step_run_to_resp(s) for s in steps],
    )


def _appr_to_resp(a: AutomationWorkflowApproval) -> WorkflowApprovalResponse:
    return WorkflowApprovalResponse(
        id=a.id,
        organization_id=a.organization_id,
        workspace_id=a.workspace_id,
        workflow_id=a.workflow_id,
        version_number=a.version_number,
        run_id=a.run_id,
        step_id=a.step_id,
        action_type=a.action_type,
        arguments_sha256=a.arguments_sha256,
        arguments_preview=dict(a.arguments_preview_json or {}),
        status=a.status,
        requested_by=a.requested_by,
        decided_by=a.decided_by,
        decision_reason=a.decision_reason,
        decided_at=a.decided_at,
        expires_at=a.expires_at,
        consumed_at=a.consumed_at,
        created_at=a.created_at,
    )


def validate_workflow_definition(
    *,
    trigger_config: dict[str, Any],
    steps: list[dict[str, Any]],
    max_steps: int,
) -> WorkflowValidationResponse:
    """Validate actions, condition ASTs, step limits, references, and DAG acyclicity."""
    errors: list[str] = []
    warnings: list[str] = []
    scheduler_note: str | None = None

    trigger_type = str(trigger_config.get("trigger_type") or WorkflowTriggerType.MANUAL.value)
    if trigger_type == WorkflowTriggerType.SCHEDULED.value:
        scheduler_note = (
            "PENDING_SCHEDULER: Scheduled trigger contract is stored and validated, but no permanent "
            "background cron worker is enabled in local 8 GB RAM SQLite mode."
        )
        warnings.append(scheduler_note)

    if not steps:
        errors.append("Workflow must contain at least one step before publishing.")
        return WorkflowValidationResponse(
            valid=False, errors=errors, warnings=warnings, step_count=0, scheduler_note=scheduler_note
        )
    if len(steps) > max_steps:
        errors.append(f"Workflow step count ({len(steps)}) exceeds max_steps limit ({max_steps}).")

    step_ids: list[str] = []
    step_map: dict[str, dict[str, Any]] = {}
    for st in steps:
        sid = str(st.get("step_id") or "")
        if not sid:
            errors.append("Every workflow step must define a non-empty 'step_id'.")
            continue
        if sid in step_map:
            errors.append(f"Duplicate step_id '{sid}' in workflow definition.")
        step_ids.append(sid)
        step_map[sid] = st

        action_type = str(st.get("action_type") or "")
        if action_type not in WORKFLOW_ACTION_CATALOG:
            errors.append(
                f"Step '{sid}' uses unregistered or prohibited action_type '{action_type}'."
            )
        if action_type == "condition_branch":
            cond = (st.get("config") or {}).get("condition")
            try:
                validate_condition_node(cond)
            except ValidationDomainError as exc:
                errors.append(f"Step '{sid}' invalid condition: {exc.detail}")

    # Build adjacency graph (explicit pointers OR sequential fallthrough) and check cycles via DFS
    adjacency: dict[str, list[str]] = {sid: [] for sid in step_ids}
    for idx, sid in enumerate(step_ids):
        st = step_map[sid]
        explicit_targets = [
            st.get("next_step_id"),
            st.get("on_true_step_id"),
            st.get("on_false_step_id"),
        ]
        cleaned_targets = [str(t) for t in explicit_targets if t]
        for tgt in cleaned_targets:
            if tgt not in step_map:
                errors.append(f"Step '{sid}' references unknown target step_id '{tgt}'.")
            else:
                adjacency[sid].append(tgt)
        if not cleaned_targets and idx + 1 < len(step_ids):
            adjacency[sid].append(step_ids[idx + 1])

    # 3-color DFS cycle detection
    color: dict[str, int] = {sid: 0 for sid in step_ids}

    def _dfs(node: str) -> bool:
        color[node] = 1
        for nxt in adjacency.get(node, []):
            if color.get(nxt) == 1:
                return True
            if color.get(nxt) == 0 and _dfs(nxt):
                return True
        color[node] = 2
        return False

    for sid in step_ids:
        if color[sid] == 0 and _dfs(sid):
            errors.append("Cycle detected in workflow step graph; cyclic workflows are prohibited.")
            break

    return WorkflowValidationResponse(
        valid=len(errors) == 0,
        errors=errors,
        warnings=warnings,
        step_count=len(steps),
        scheduler_note=scheduler_note,
    )


async def _ensure_workspace(
    db: AsyncSession, *, organization_id: str, workspace_id: str | None
) -> str | None:
    if workspace_id is None:
        return None
    ws = await db.scalar(
        select(Workspace).where(
            Workspace.id == workspace_id,
            Workspace.organization_id == organization_id,
        )
    )
    if ws is None:
        raise NotFoundError("Workspace not found in the active organization.")
    return ws.id


class WorkflowService:
    """Manages versioned workflows, validation, approvals, and bounded execution."""

    @staticmethod
    def list_action_catalog() -> list[dict[str, Any]]:
        return [
            {
                "action_type": spec.action_type,
                "description": spec.description,
                "risk_class": spec.risk_class,
                "required_permission": spec.required_permission.value,
                "is_idempotent": spec.is_idempotent,
                "timeout_seconds": spec.timeout_seconds,
                "default_requires_approval": spec.default_requires_approval,
            }
            for spec in WORKFLOW_ACTION_CATALOG.values()
        ]

    @staticmethod
    async def create_workflow(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        payload: WorkflowCreateRequest,
        settings: Settings,
    ) -> WorkflowResponse:
        ws_id = await _ensure_workspace(
            db, organization_id=ctx.organization_id, workspace_id=payload.workspace_id
        )
        existing = await db.scalar(
            select(AutomationWorkflow).where(
                AutomationWorkflow.organization_id == ctx.organization_id,
                AutomationWorkflow.slug == payload.slug,
            )
        )
        if existing is not None:
            raise ConflictError(f"Workflow slug '{payload.slug}' already exists.")

        bounded_max_steps = min(payload.max_steps, settings.automation_max_workflow_steps)
        bounded_timeout = min(payload.timeout_seconds, settings.automation_max_execution_seconds)
        step_dicts = [s.model_dump() for s in payload.steps]
        trigger_dict = payload.trigger_config.model_dump(mode="json")

        # Validate steps immediately if provided so prohibited actions are rejected early
        if step_dicts:
            val = validate_workflow_definition(
                trigger_config=trigger_dict,
                steps=step_dicts,
                max_steps=bounded_max_steps,
            )
            if not val.valid:
                raise ValidationDomainError("; ".join(val.errors))

        wf = AutomationWorkflow(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            workspace_id=ws_id,
            name=payload.name.strip(),
            slug=payload.slug.strip().lower(),
            description=payload.description.strip(),
            environment_mode=payload.environment_mode,
            status=WorkflowStatus.DRAFT.value,
            latest_version=1,
            published_version=None,
            max_steps=bounded_max_steps,
            timeout_seconds=bounded_timeout,
            owner_user_id=ctx.user_id,
        )
        db.add(wf)
        await db.flush()

        ver = AutomationWorkflowVersion(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            workflow_id=wf.id,
            version_number=1,
            status=WorkflowStatus.DRAFT.value,
            trigger_config_json=trigger_dict,
            steps_json=step_dicts,
            changelog=payload.changelog.strip() or "Initial draft v1",
            created_by=ctx.user_id,
        )
        db.add(ver)
        await db.flush()

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=ws_id,
                actor_user_id=ctx.user_id,
                action="workflow.created",
                resource_type="automation_workflow",
                resource_id=wf.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=wf.environment_mode,
                metadata={"slug": wf.slug, "version": 1, "environment_mode": wf.environment_mode},
            )
            await db.commit()

        await db.refresh(wf)
        await db.refresh(ver)
        return _wf_to_resp(wf, [ver])

    @staticmethod
    async def list_workflows(
        db: AsyncSession, *, organization_id: str, workspace_id: str | None = None
    ) -> list[WorkflowResponse]:
        stmt = (
            select(AutomationWorkflow)
            .where(AutomationWorkflow.organization_id == organization_id)
            .order_by(AutomationWorkflow.updated_at.desc())
        )
        if workspace_id is not None:
            stmt = stmt.where(AutomationWorkflow.workspace_id == workspace_id)
        wfs = (await db.scalars(stmt)).all()
        out: list[WorkflowResponse] = []
        for wf in wfs:
            vers = list(
                (
                    await db.scalars(
                        select(AutomationWorkflowVersion)
                        .where(
                            AutomationWorkflowVersion.organization_id == organization_id,
                            AutomationWorkflowVersion.workflow_id == wf.id,
                        )
                        .order_by(AutomationWorkflowVersion.version_number.asc())
                    )
                ).all()
            )
            out.append(_wf_to_resp(wf, vers))
        return out

    @staticmethod
    async def get_workflow_with_versions(
        db: AsyncSession, *, organization_id: str, workflow_id: str
    ) -> tuple[AutomationWorkflow, list[AutomationWorkflowVersion]]:
        wf = await db.scalar(
            select(AutomationWorkflow).where(
                AutomationWorkflow.id == workflow_id,
                AutomationWorkflow.organization_id == organization_id,
            )
        )
        if wf is None:
            raise NotFoundError("Workflow not found in the active organization.")
        vers = list(
            (
                await db.scalars(
                    select(AutomationWorkflowVersion)
                    .where(
                        AutomationWorkflowVersion.organization_id == organization_id,
                        AutomationWorkflowVersion.workflow_id == wf.id,
                    )
                    .order_by(AutomationWorkflowVersion.version_number.asc())
                )
            ).all()
        )
        return wf, vers

    @staticmethod
    async def create_version(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        workflow_id: str,
        payload: WorkflowVersionCreateRequest,
    ) -> WorkflowVersionResponse:
        wf, _ = await WorkflowService.get_workflow_with_versions(
            db, organization_id=ctx.organization_id, workflow_id=workflow_id
        )
        step_dicts = [s.model_dump() for s in payload.steps]
        trigger_dict = payload.trigger_config.model_dump(mode="json")
        val = validate_workflow_definition(
            trigger_config=trigger_dict, steps=step_dicts, max_steps=wf.max_steps
        )
        if not val.valid:
            raise ValidationDomainError("; ".join(val.errors))

        next_num = wf.latest_version + 1
        wf.latest_version = next_num
        wf.updated_at = utcnow()
        ver = AutomationWorkflowVersion(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            workflow_id=wf.id,
            version_number=next_num,
            status=WorkflowStatus.DRAFT.value,
            trigger_config_json=trigger_dict,
            steps_json=step_dicts,
            changelog=payload.changelog.strip() or f"Draft v{next_num}",
            created_by=ctx.user_id,
        )
        db.add(ver)
        await db.flush()
        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=wf.workspace_id,
                actor_user_id=ctx.user_id,
                action="workflow.version.created",
                resource_type="automation_workflow_version",
                resource_id=ver.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=wf.environment_mode,
                metadata={"workflow_id": wf.id, "version_number": next_num},
            )
            await db.commit()
        await db.refresh(ver)
        return _ver_to_resp(ver)

    @staticmethod
    async def update_draft_version(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        workflow_id: str,
        version_number: int,
        payload: WorkflowVersionUpdateRequest,
    ) -> WorkflowVersionResponse:
        wf, vers = await WorkflowService.get_workflow_with_versions(
            db, organization_id=ctx.organization_id, workflow_id=workflow_id
        )
        ver = next((v for v in vers if v.version_number == version_number), None)
        if ver is None:
            raise NotFoundError(f"Workflow version v{version_number} not found.")
        if ver.status != WorkflowStatus.DRAFT.value:
            raise ConflictError(
                f"Workflow version v{version_number} is '{ver.status}' and immutable. Create a new version instead."
            )

        new_trigger = (
            payload.trigger_config.model_dump(mode="json")
            if payload.trigger_config is not None
            else dict(ver.trigger_config_json or {})
        )
        new_steps = (
            [s.model_dump() for s in payload.steps]
            if payload.steps is not None
            else list(ver.steps_json or [])
        )
        if new_steps:
            val = validate_workflow_definition(
                trigger_config=new_trigger, steps=new_steps, max_steps=wf.max_steps
            )
            if not val.valid:
                raise ValidationDomainError("; ".join(val.errors))

        ver.trigger_config_json = new_trigger
        ver.steps_json = new_steps
        if payload.changelog is not None:
            ver.changelog = payload.changelog.strip()
        wf.updated_at = utcnow()
        await db.commit()
        await db.refresh(ver)
        return _ver_to_resp(ver)

    @staticmethod
    async def validate_version(
        db: AsyncSession, *, organization_id: str, workflow_id: str, version_number: int
    ) -> WorkflowValidationResponse:
        wf, vers = await WorkflowService.get_workflow_with_versions(
            db, organization_id=organization_id, workflow_id=workflow_id
        )
        ver = next((v for v in vers if v.version_number == version_number), None)
        if ver is None:
            raise NotFoundError(f"Workflow version v{version_number} not found.")
        return validate_workflow_definition(
            trigger_config=dict(ver.trigger_config_json or {}),
            steps=list(ver.steps_json or []),
            max_steps=wf.max_steps,
        )

    @staticmethod
    async def publish_version(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        workflow_id: str,
        version_number: int,
    ) -> WorkflowVersionResponse:
        wf, vers = await WorkflowService.get_workflow_with_versions(
            db, organization_id=ctx.organization_id, workflow_id=workflow_id
        )
        ver = next((v for v in vers if v.version_number == version_number), None)
        if ver is None:
            raise NotFoundError(f"Workflow version v{version_number} not found.")
        val = validate_workflow_definition(
            trigger_config=dict(ver.trigger_config_json or {}),
            steps=list(ver.steps_json or []),
            max_steps=wf.max_steps,
        )
        if not val.valid:
            raise ValidationDomainError("Cannot publish invalid workflow: " + "; ".join(val.errors))

        ver.status = WorkflowStatus.PUBLISHED.value
        ver.published_at = utcnow()
        wf.published_version = ver.version_number
        wf.status = WorkflowStatus.PUBLISHED.value
        wf.updated_at = utcnow()

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=wf.workspace_id,
                actor_user_id=ctx.user_id,
                action="workflow.version.published",
                resource_type="automation_workflow_version",
                resource_id=ver.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=wf.environment_mode,
                metadata={"workflow_id": wf.id, "version_number": ver.version_number},
            )
            await db.commit()
        await db.refresh(ver)
        return _ver_to_resp(ver)

    @staticmethod
    async def disable_workflow(
        db: AsyncSession, *, ctx: AuthContext, workflow_id: str
    ) -> WorkflowResponse:
        wf, vers = await WorkflowService.get_workflow_with_versions(
            db, organization_id=ctx.organization_id, workflow_id=workflow_id
        )
        wf.status = WorkflowStatus.DISABLED.value
        wf.updated_at = utcnow()
        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=wf.workspace_id,
                actor_user_id=ctx.user_id,
                action="workflow.disabled",
                resource_type="automation_workflow",
                resource_id=wf.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=wf.environment_mode,
                metadata={"slug": wf.slug},
            )
            await db.commit()
        await db.refresh(wf)
        return _wf_to_resp(wf, vers)

    @staticmethod
    async def list_runs(
        db: AsyncSession,
        *,
        organization_id: str,
        workflow_id: str | None = None,
        limit: int = 30,
    ) -> list[WorkflowRunResponse]:
        stmt = (
            select(AutomationWorkflowRun)
            .where(AutomationWorkflowRun.organization_id == organization_id)
            .order_by(AutomationWorkflowRun.created_at.desc())
            .limit(limit)
        )
        if workflow_id is not None:
            stmt = stmt.where(AutomationWorkflowRun.workflow_id == workflow_id)
        runs = (await db.scalars(stmt)).all()
        out: list[WorkflowRunResponse] = []
        for run in runs:
            step_rows = list(
                (
                    await db.scalars(
                        select(AutomationWorkflowStepRun)
                        .where(
                            AutomationWorkflowStepRun.organization_id == organization_id,
                            AutomationWorkflowStepRun.run_id == run.id,
                        )
                        .order_by(AutomationWorkflowStepRun.step_index.asc())
                    )
                ).all()
            )
            out.append(_run_to_resp(run, step_rows))
        return out

    @staticmethod
    async def cancel_run(
        db: AsyncSession, *, ctx: AuthContext, run_id: str
    ) -> WorkflowRunResponse:
        run = await db.scalar(
            select(AutomationWorkflowRun).where(
                AutomationWorkflowRun.id == run_id,
                AutomationWorkflowRun.organization_id == ctx.organization_id,
            )
        )
        if run is None:
            raise NotFoundError("Workflow run not found in the active organization.")
        if run.status in {
            WorkflowRunStatus.SUCCEEDED.value,
            WorkflowRunStatus.FAILED.value,
            WorkflowRunStatus.CANCELLED.value,
        }:
            raise ConflictError(f"Workflow run is already finalized ({run.status}).")
        run.status = WorkflowRunStatus.CANCELLED.value
        run.error_message = "Cancelled by authorized user."
        run.completed_at = utcnow()
        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=run.workspace_id,
                actor_user_id=ctx.user_id,
                action="workflow.run.cancelled",
                resource_type="automation_workflow_run",
                resource_id=run.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=run.environment_mode,
                metadata={"workflow_id": run.workflow_id},
            )
            await db.commit()
        step_rows = list(
            (
                await db.scalars(
                    select(AutomationWorkflowStepRun)
                    .where(AutomationWorkflowStepRun.run_id == run.id)
                    .order_by(AutomationWorkflowStepRun.step_index.asc())
                )
            ).all()
        )
        return _run_to_resp(run, step_rows)

    @staticmethod
    async def list_approvals(
        db: AsyncSession, *, organization_id: str
    ) -> list[WorkflowApprovalResponse]:
        rows = (
            await db.scalars(
                select(AutomationWorkflowApproval)
                .where(AutomationWorkflowApproval.organization_id == organization_id)
                .order_by(AutomationWorkflowApproval.created_at.desc())
                .limit(50)
            )
        ).all()
        return [_appr_to_resp(r) for r in rows]

    @staticmethod
    async def decide_approval(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        approval_id: str,
        payload: WorkflowApprovalDecisionRequest,
    ) -> WorkflowApprovalResponse:
        appr = await db.scalar(
            select(AutomationWorkflowApproval).where(
                AutomationWorkflowApproval.id == approval_id,
                AutomationWorkflowApproval.organization_id == ctx.organization_id,
            )
        )
        if appr is None:
            raise NotFoundError("Workflow approval request not found.")
        if appr.status != "PENDING":
            raise ConflictError(f"Workflow approval is already '{appr.status}'.")
        if _ensure_utc(appr.expires_at) <= utcnow():
            appr.status = "EXPIRED"
            await db.commit()
            raise ConflictError("Workflow approval has expired.")

        appr.status = "APPROVED" if payload.decision == "APPROVE" else "REJECTED"
        appr.decided_by = ctx.user_id
        appr.decision_reason = payload.reason.strip()
        appr.decided_at = utcnow()

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=appr.workspace_id,
                actor_user_id=ctx.user_id,
                action=f"workflow.approval.{payload.decision.lower()}d",
                resource_type="automation_workflow_approval",
                resource_id=appr.id,
                outcome=AuditOutcome.SUCCESS if payload.decision == "APPROVE" else AuditOutcome.DENIED,
                request_id=ctx.request_id,
                execution_mode="LOCAL",
                metadata={"workflow_id": appr.workflow_id, "step_id": appr.step_id},
            )
            await db.commit()
        await db.refresh(appr)
        return _appr_to_resp(appr)

    @staticmethod
    async def execute_from_webhook(
        db: AsyncSession,
        *,
        organization_id: str,
        workspace_id: str | None,
        workflow_id: str,
        trigger_payload: dict[str, Any],
        request_id: str,
        settings: Settings,
        vault_cipher: AES256GCMEnvelopeCipher | None,
    ) -> WorkflowRunResponse:
        """Execute a published workflow triggered by a verified inbound HMAC webhook."""
        wf, _ = await WorkflowService.get_workflow_with_versions(
            db, organization_id=organization_id, workflow_id=workflow_id
        )
        sys_ctx = AuthContext(
            user_id=wf.owner_user_id or "webhook-system",
            email="webhook@nexora.local",
            full_name="Signed Webhook Trigger",
            organization_id=organization_id,
            organization_name=organization_id,
            role=RoleName.OPS_MANAGER,
            permissions=ROLE_PERMISSIONS[RoleName.OPS_MANAGER],
            request_id=request_id,
        )
        return await WorkflowService.execute_workflow(
            db,
            ctx=sys_ctx,
            workflow_id=workflow_id,
            payload=WorkflowExecuteRequest(
                input_payload=trigger_payload,
                workspace_id=workspace_id,
            ),
            settings=settings,
            vault_cipher=vault_cipher,
            trigger_type_override=WorkflowTriggerType.INBOUND_WEBHOOK.value,
        )

    @staticmethod
    async def execute_workflow(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        workflow_id: str,
        payload: WorkflowExecuteRequest,
        settings: Settings,
        vault_cipher: AES256GCMEnvelopeCipher | None = None,
        trigger_type_override: str | None = None,
        http_transport_override: httpx.AsyncBaseTransport | None = None,
        nesting_depth: int = 0,
    ) -> WorkflowRunResponse:
        if nesting_depth > settings.automation_max_nesting_depth:
            raise ValidationDomainError(
                f"Maximum workflow nesting depth ({settings.automation_max_nesting_depth}) exceeded."
            )

        wf, vers = await WorkflowService.get_workflow_with_versions(
            db, organization_id=ctx.organization_id, workflow_id=workflow_id
        )
        if wf.status in {WorkflowStatus.DISABLED.value, WorkflowStatus.ARCHIVED.value}:
            raise ForbiddenError(f"Workflow '{wf.slug}' is '{wf.status}' and cannot be executed.")

        # Strict environment isolation: a SIMULATION workflow cannot be escalated to LIVE!
        if (
            payload.requested_environment is not None
            and payload.requested_environment != wf.environment_mode
        ):
            raise ForbiddenError(
                f"Environment mismatch: workflow '{wf.slug}' is bound to '{wf.environment_mode}' "
                f"and cannot execute in '{payload.requested_environment}'."
            )

        ver_num = payload.version_number or wf.published_version
        if ver_num is None:
            raise ValidationDomainError(
                f"Workflow '{wf.slug}' has no published version. Publish a version before executing."
            )
        ver = next((v for v in vers if v.version_number == ver_num), None)
        if ver is None:
            raise NotFoundError(f"Workflow version v{ver_num} not found.")
        if ver.status != WorkflowStatus.PUBLISHED.value:
            raise ForbiddenError(
                f"Workflow version v{ver_num} has status '{ver.status}'; only PUBLISHED versions may execute."
            )

        effective_ws = await _ensure_workspace(
            db,
            organization_id=ctx.organization_id,
            workspace_id=payload.workspace_id if payload.workspace_id is not None else wf.workspace_id,
        )
        trigger_type = trigger_type_override or str(
            (ver.trigger_config_json or {}).get("trigger_type") or WorkflowTriggerType.MANUAL.value
        )

        run = AutomationWorkflowRun(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            workspace_id=effective_ws,
            workflow_id=wf.id,
            version_number=ver.version_number,
            trigger_type=trigger_type,
            environment_mode=wf.environment_mode,
            correlation_id=ctx.request_id,
            status=WorkflowRunStatus.RUNNING.value,
            input_payload_json=redact_mcp_payload(payload.input_payload),
            output_payload_json={},
            nesting_depth=nesting_depth,
            actor_user_id=ctx.user_id if ctx.user_id != "webhook-system" else None,
        )
        db.add(run)
        await db.flush()

        steps_def = list(ver.steps_json or [])
        step_map = {str(s["step_id"]): s for s in steps_def}
        step_order = [str(s["step_id"]) for s in steps_def]
        branch_targets = {
            str(target)
            for s in steps_def
            if str(s.get("action_type")) == "condition_branch"
            for target in (s.get("on_true_step_id"), s.get("on_false_step_id"))
            if target
        }
        context: dict[str, Any] = {"input": dict(payload.input_payload), "steps": {}}

        executed_steps: list[AutomationWorkflowStepRun] = []
        final_status = WorkflowRunStatus.SUCCEEDED.value
        final_error: str | None = None

        async def _run_graph() -> None:
            nonlocal final_status, final_error
            current_id: str | None = step_order[0] if step_order else None
            visited_count = 0

            while current_id is not None:
                if visited_count >= wf.max_steps:
                    final_status = WorkflowRunStatus.FAILED.value
                    final_error = f"Workflow exceeded max_steps ({wf.max_steps})."
                    return
                visited_count += 1

                st = step_map[current_id]
                action_type = str(st["action_type"])
                spec = WORKFLOW_ACTION_CATALOG.get(action_type)
                if spec is None:
                    final_status = WorkflowRunStatus.FAILED.value
                    final_error = f"Unregistered action_type '{action_type}'."
                    return

                step_started = time.perf_counter()
                raw_cfg = dict(st.get("config") or {})
                resolved_cfg = apply_safe_data_mapping(raw_cfg, context)
                redacted_in = redact_mcp_payload(resolved_cfg)

                # Permission check per action
                if not ctx.has(spec.required_permission):
                    err = f"Caller lacks permission '{spec.required_permission.value}' for action '{action_type}'."
                    executed_steps.append(
                        AutomationWorkflowStepRun(
                            id=new_uuid(),
                            organization_id=ctx.organization_id,
                            run_id=run.id,
                            step_index=visited_count,
                            step_id=current_id,
                            action_type=action_type,
                            risk_class=spec.risk_class,
                            status=WorkflowStepStatus.BLOCKED.value,
                            input_summary_json=redacted_in,
                            output_summary_json={},
                            error_message=err,
                            duration_ms=int((time.perf_counter() - step_started) * 1000),
                        )
                    )
                    final_status = WorkflowRunStatus.BLOCKED.value
                    final_error = err
                    return

                # Human approval gate check (bound single-use approval!)
                needs_approval = bool(st.get("requires_approval")) or spec.default_requires_approval
                if needs_approval:
                    args_sha = compute_arguments_hash(resolved_cfg)
                    if not payload.approval_id:
                        appr = AutomationWorkflowApproval(
                            id=new_uuid(),
                            organization_id=ctx.organization_id,
                            workspace_id=effective_ws,
                            workflow_id=wf.id,
                            version_number=ver.version_number,
                            run_id=run.id,
                            step_id=current_id,
                            action_type=action_type,
                            arguments_sha256=args_sha,
                            arguments_preview_json=redacted_in,
                            status="PENDING",
                            requested_by=ctx.user_id if ctx.user_id != "webhook-system" else None,
                            expires_at=utcnow() + timedelta(minutes=30),
                        )
                        db.add(appr)
                        await db.flush()
                        from app.modules.approvals.models import (
                            ApprovalRiskLevel,
                            ApprovalSourceModule,
                        )
                        from app.modules.approvals.schemas import (
                            UnifiedApprovalCreateRequest,
                        )
                        from app.modules.approvals.service import UnifiedApprovalService

                        await UnifiedApprovalService.register_request(
                            db,
                            ctx=ctx,
                            payload=UnifiedApprovalCreateRequest(
                                workspace_id=effective_ws,
                                source_module=ApprovalSourceModule.WORKFLOWS,
                                source_entity_type="automation_workflow_approval",
                                source_entity_id=appr.id,
                                action_type=action_type,
                                title=f"Workflow step approval: {wf.name} / {current_id}",
                                description=f"Workflow v{ver.version_number} step '{current_id}' ({action_type})",
                                risk_level=ApprovalRiskLevel.HIGH,
                                payload=redacted_in,
                                prevent_self_approval=True,
                                idempotency_key=f"wf:{appr.id}",
                            ),
                            settings=settings,
                            payload_sha256_override=args_sha,
                            expires_at_override=appr.expires_at,
                            commit=False,
                            emit_notification=False,
                        )
                        executed_steps.append(
                            AutomationWorkflowStepRun(
                                id=new_uuid(),
                                organization_id=ctx.organization_id,
                                run_id=run.id,
                                step_index=visited_count,
                                step_id=current_id,
                                action_type=action_type,
                                risk_class=spec.risk_class,
                                status=WorkflowStepStatus.WAITING_APPROVAL.value,
                                input_summary_json=redacted_in,
                                output_summary_json={"approval_id": appr.id},
                                error_message="Human approval required before continuing.",
                                duration_ms=int((time.perf_counter() - step_started) * 1000),
                                approval_id=appr.id,
                            )
                        )
                        final_status = WorkflowRunStatus.WAITING_APPROVAL.value
                        final_error = f"Step '{current_id}' requires human approval (approval_id={appr.id})."
                        return

                    # Validate supplied approval token strictly!
                    appr_row = await db.scalar(
                        select(AutomationWorkflowApproval).where(
                            AutomationWorkflowApproval.id == payload.approval_id,
                            AutomationWorkflowApproval.organization_id == ctx.organization_id,
                        )
                    )
                    if appr_row is None or appr_row.status != "APPROVED":
                        final_status = WorkflowRunStatus.BLOCKED.value
                        final_error = "Workflow approval is missing, unapproved, or already consumed."
                        return
                    if _ensure_utc(appr_row.expires_at) <= utcnow():
                        appr_row.status = "EXPIRED"
                        final_status = WorkflowRunStatus.BLOCKED.value
                        final_error = "Workflow approval has expired."
                        return
                    if (
                        appr_row.workflow_id != wf.id
                        or appr_row.version_number != ver.version_number
                        or appr_row.step_id != current_id
                        or appr_row.arguments_sha256 != args_sha
                    ):
                        final_status = WorkflowRunStatus.BLOCKED.value
                        final_error = "Workflow approval binding mismatch (argument or step tampering detected)."
                        return
                    appr_row.status = "CONSUMED"
                    appr_row.consumed_at = utcnow()

                # Execute safe action
                step_output: dict[str, Any] = {}
                next_id: str | None = None
                try:
                    if action_type == "crm_lookup_companies":
                        items, _ = await CRMService.list_companies(
                            db,
                            organization_id=ctx.organization_id,
                            workspace_id=effective_ws,
                            search=resolved_cfg.get("search"),
                            page=1,
                            page_size=min(20, int(resolved_cfg.get("limit", 5))),
                        )
                        step_output = {
                            "count": len(items),
                            "items": [{"id": c.id, "name": c.name, "status": c.status} for c in items],
                        }
                    elif action_type == "crm_create_company":
                        created_c = await CRMService.create_company(
                            db,
                            ctx=ctx,
                            payload=CompanyCreateRequest(
                                name=str(resolved_cfg.get("name", "Automated Account")),
                                workspace_id=effective_ws,
                                industry=str(resolved_cfg.get("industry", "General")),
                            ),
                            execution_mode=wf.environment_mode,
                        )
                        step_output = {"company_id": created_c.id, "name": created_c.name}
                    elif action_type == "ops_create_task":
                        created_t = await OperationsService.create_task(
                            db,
                            ctx=ctx,
                            payload=TaskCreateRequest(
                                title=str(resolved_cfg.get("title", "Automated Follow-up Task")),
                                description=str(resolved_cfg.get("description", "")),
                                workspace_id=effective_ws,
                                priority=TaskPriority(str(resolved_cfg.get("priority", "MEDIUM"))),
                            ),
                            execution_mode=wf.environment_mode,
                        )
                        step_output = {
                            "task_id": created_t.id,
                            "title": created_t.title,
                            "status": created_t.status,
                        }
                    elif action_type == "ops_update_task_status":
                        updated_t = await OperationsService.transition_task(
                            db,
                            ctx=ctx,
                            task_id=str(resolved_cfg["task_id"]),
                            payload=TaskTransitionRequest(
                                to_status=TaskStatus(str(resolved_cfg["to_status"])),
                                note="Workflow automation transition",
                            ),
                            execution_mode=wf.environment_mode,
                        )
                        step_output = {"task_id": updated_t.id, "status": updated_t.status}
                    elif action_type == "rag_retrieve_knowledge":
                        rag_res = await RAGService.query_knowledge(
                            db,
                            ctx=ctx,
                            payload=RAGQueryRequest(
                                query=str(resolved_cfg.get("query", "policy")),
                                workspace_id=effective_ws,
                                top_k=min(5, int(resolved_cfg.get("top_k", 3))),
                            ),
                            settings=settings,
                            execution_mode=wf.environment_mode,
                        )
                        step_output = {
                            "total_matches": rag_res.total_matches,
                            "top_doc": rag_res.matches[0].document_title if rag_res.matches else None,
                        }
                    elif action_type == "ai_agent_run":
                        ag_res = await AgentService.run_agent(
                            db,
                            ctx=ctx,
                            agent_id=str(resolved_cfg["agent_id"]),
                            payload=AgentRunRequest(
                                input_text=str(resolved_cfg.get("input_text", "Analyze workflow event")),
                                workspace_id=effective_ws,
                            ),
                            settings=settings,
                        )
                        if ag_res.status != "COMPLETED":
                            raise ValidationDomainError(
                                f"Agent execution did not complete ({ag_res.status}): {ag_res.error_message}"
                            )
                        step_output = {
                            "execution_id": ag_res.id,
                            "status": ag_res.status,
                            "output_preview": ag_res.output_text[:300],
                        }
                    elif action_type == "mcp_tool_execute":
                        mcp_res = await MCPGatewayService.execute_tool(
                            db,
                            ctx=ctx,
                            tool_id=str(resolved_cfg["tool_id"]),
                            payload=MCPToolExecuteRequest(
                                arguments=dict(resolved_cfg.get("arguments") or {}),
                                workspace_id=effective_ws,
                            ),
                            settings=settings,
                            vault_cipher=vault_cipher,
                        )
                        if mcp_res.status != MCPExecutionStatus.COMPLETED.value:
                            raise ForbiddenError(
                                f"MCP tool status={mcp_res.status}: {mcp_res.error_message}"
                            )
                        step_output = {
                            "execution_id": mcp_res.id,
                            "status": mcp_res.status,
                            "result": mcp_res.result_summary,
                        }
                    elif action_type == "http_connector_request":
                        http_res = await IntegrationHubService.execute_connector_request(
                            db,
                            ctx=ctx,
                            connector_id=str(resolved_cfg["connector_id"]),
                            payload=APIConnectorExecuteRequest(
                                method=str(resolved_cfg.get("method", "GET")),
                                endpoint_path=str(resolved_cfg.get("endpoint_path", "/")),
                                json_body=resolved_cfg.get("json_body"),
                            ),
                            settings=settings,
                            vault_cipher=vault_cipher,
                            transport_override=http_transport_override,
                        )
                        step_output = {
                            "status_code": http_res.status_code,
                            "body_json": http_res.body_json,
                        }
                    elif action_type == "condition_branch":
                        branch_result = evaluate_condition(dict(raw_cfg["condition"]), context)
                        step_output = {"matched": branch_result}
                        next_id = (
                            st.get("on_true_step_id")
                            if branch_result
                            else st.get("on_false_step_id")
                        )
                    elif action_type == "data_map_transform":
                        mapped = apply_safe_data_mapping(dict(raw_cfg.get("mapping") or {}), context)
                        step_output = mapped
                    elif action_type == "human_approval_gate":
                        step_output = {"approved": True}
                    elif action_type == "emit_notification_event":
                        from app.modules.notifications.models import (
                            NotificationChannel,
                            NotificationSeverity,
                        )
                        from app.modules.notifications.schemas import (
                            NotificationDispatchRequest,
                        )
                        from app.modules.notifications.service import (
                            NotificationService,
                        )

                        raw_channels = resolved_cfg.get("channels") or ["IN_APP"]
                        parsed_channels = [
                            NotificationChannel(str(ch).upper())
                            for ch in raw_channels
                            if str(ch).upper() in {c.value for c in NotificationChannel}
                        ] or [NotificationChannel.IN_APP]
                        raw_sev = str(resolved_cfg.get("severity", "INFO")).upper()
                        sev = (
                            NotificationSeverity(raw_sev)
                            if raw_sev in {s.value for s in NotificationSeverity}
                            else NotificationSeverity.INFO
                        )
                        notif_res = await NotificationService.emit_notification(
                            db,
                            ctx=ctx,
                            payload=NotificationDispatchRequest(
                                recipient_user_id=(
                                    str(resolved_cfg["recipient_user_id"])
                                    if resolved_cfg.get("recipient_user_id")
                                    else None
                                ),
                                workspace_id=effective_ws,
                                category=str(resolved_cfg.get("category", "WORKFLOW")),
                                severity=sev,
                                title=str(resolved_cfg.get("title", f"Workflow: {wf.name}")),
                                body=str(resolved_cfg.get("message", "Workflow completed")),
                                channels=parsed_channels,
                                source_module="workflows",
                                source_entity_type="automation_workflow_run",
                                source_entity_id=run.id,
                                webhook_endpoint_id=(
                                    str(resolved_cfg["webhook_endpoint_id"])
                                    if resolved_cfg.get("webhook_endpoint_id")
                                    else None
                                ),
                                email_override=(
                                    str(resolved_cfg["email_override"])
                                    if resolved_cfg.get("email_override")
                                    else None
                                ),
                            ),
                            settings=settings,
                            vault_cipher=vault_cipher,
                            transport_override=http_transport_override,
                            commit=False,
                        )
                        step_output = {
                            "notification_id": notif_res.id,
                            "notified_internal": True,
                            "channels": [d.channel for d in notif_res.deliveries],
                            "delivery_statuses": {
                                d.channel: d.status for d in notif_res.deliveries
                            },
                            "message": notif_res.body,
                        }
                except (AppError, KeyError, ValueError, RuntimeError) as exc:
                    err_text = str(getattr(exc, "detail", exc))[:400]
                    executed_steps.append(
                        AutomationWorkflowStepRun(
                            id=new_uuid(),
                            organization_id=ctx.organization_id,
                            run_id=run.id,
                            step_index=visited_count,
                            step_id=current_id,
                            action_type=action_type,
                            risk_class=spec.risk_class,
                            status=WorkflowStepStatus.FAILED.value,
                            input_summary_json=redacted_in,
                            output_summary_json={},
                            error_message=err_text,
                            duration_ms=int((time.perf_counter() - step_started) * 1000),
                        )
                    )
                    final_status = WorkflowRunStatus.FAILED.value
                    final_error = f"Step '{current_id}' ({action_type}) failed: {err_text}"
                    return

                context["steps"][current_id] = step_output
                executed_steps.append(
                    AutomationWorkflowStepRun(
                        id=new_uuid(),
                        organization_id=ctx.organization_id,
                        run_id=run.id,
                        step_index=visited_count,
                        step_id=current_id,
                        action_type=action_type,
                        risk_class=spec.risk_class,
                        status=WorkflowStepStatus.SUCCEEDED.value,
                        input_summary_json=redacted_in,
                        output_summary_json=redact_mcp_payload(step_output),
                        duration_ms=int((time.perf_counter() - step_started) * 1000),
                    )
                )

                if action_type == "condition_branch":
                    current_id = str(next_id) if next_id else None
                elif st.get("next_step_id"):
                    current_id = str(st["next_step_id"])
                else:
                    idx = step_order.index(current_id)
                    candidate_next = step_order[idx + 1] if idx + 1 < len(step_order) else None
                    # Do not fall through sequentially into an exclusive branch target of a condition_branch
                    current_id = (
                        candidate_next
                        if (candidate_next is not None and candidate_next not in branch_targets)
                        else None
                    )

        try:
            await asyncio.wait_for(_run_graph(), timeout=float(wf.timeout_seconds))
        except TimeoutError:
            final_status = WorkflowRunStatus.FAILED.value
            final_error = f"Workflow execution timed out after {wf.timeout_seconds} second(s)."

        for step_row in executed_steps:
            db.add(step_row)

        run.status = final_status
        run.output_payload_json = redact_mcp_payload(context["steps"])
        run.error_message = final_error
        run.completed_at = utcnow()
        await db.flush()

        audit_outcome = (
            AuditOutcome.SUCCESS
            if final_status == WorkflowRunStatus.SUCCEEDED.value
            else AuditOutcome.DENIED
            if final_status in {WorkflowRunStatus.WAITING_APPROVAL.value, WorkflowRunStatus.BLOCKED.value}
            else AuditOutcome.FAILURE
        )
        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=effective_ws,
                actor_user_id=ctx.user_id if ctx.user_id != "webhook-system" else None,
                action="workflow.executed",
                resource_type="automation_workflow_run",
                resource_id=run.id,
                outcome=audit_outcome,
                request_id=ctx.request_id,
                execution_mode=wf.environment_mode,
                metadata={
                    "workflow_slug": wf.slug,
                    "version_number": ver.version_number,
                    "status": final_status,
                    "steps_executed": len(executed_steps),
                },
            )
            await db.commit()

        return _run_to_resp(run, executed_steps)
