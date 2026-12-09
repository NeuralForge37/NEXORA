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
    "filter_items": WorkflowActionSpec(
        action_type="filter_items",
        description="Safe deterministic list filtering by field/operator/value (zero eval/exec).",
        risk_class="READ_ONLY",
        required_permission=Permission.WORKFLOWS_EXECUTE,
        is_idempotent=True,
        timeout_seconds=2,
        default_requires_approval=False,
    ),
    "merge_outputs": WorkflowActionSpec(
        action_type="merge_outputs",
        description="Deterministically merge selected prior step outputs into a unified payload.",
        risk_class="READ_ONLY",
        required_permission=Permission.WORKFLOWS_EXECUTE,
        is_idempotent=True,
        timeout_seconds=2,
        default_requires_approval=False,
    ),
    "telegram_send_message": WorkflowActionSpec(
        action_type="telegram_send_message",
        description="Send a Telegram Bot message through a tenant-connected bot (audited).",
        risk_class="SENSITIVE_WRITE",
        required_permission=Permission.CONNECTORS_WRITE,
        is_idempotent=False,
        timeout_seconds=12,
        default_requires_approval=False,
    ),
    "gmail_create_draft": WorkflowActionSpec(
        action_type="gmail_create_draft",
        description="Create a safe approval-gated Gmail reply draft (never auto-sends without approval).",
        risk_class="LOW_RISK_WRITE",
        required_permission=Permission.CONNECTORS_WRITE,
        is_idempotent=False,
        timeout_seconds=12,
        default_requires_approval=False,
    ),
    "whatsapp_send_message": WorkflowActionSpec(
        action_type="whatsapp_send_message",
        description="Queue/send a WhatsApp message honoring 24h window, opt-out & outbound approval gates.",
        risk_class="SENSITIVE_WRITE",
        required_permission=Permission.WHATSAPP_SEND,
        is_idempotent=False,
        timeout_seconds=15,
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
    async def list_business_templates(
        db: AsyncSession, *, organization_id: str
    ) -> list[dict[str, Any]]:
        """Return 10 ready-to-use SMB & enterprise business workflow templates with live channel readiness."""
        from app.modules.channels.models import (
            ChannelConnectionStatus,
            GmailConnection,
            TelegramBotConnection,
        )
        from app.modules.whatsapp.models import WhatsAppAccount

        has_wa = (
            await db.scalar(
                select(WhatsAppAccount.id)
                .where(WhatsAppAccount.organization_id == organization_id)
                .limit(1)
            )
            is not None
        )
        has_tg = (
            await db.scalar(
                select(TelegramBotConnection.id)
                .where(
                    TelegramBotConnection.organization_id == organization_id,
                    TelegramBotConnection.connection_status
                    != ChannelConnectionStatus.REVOKED.value,
                )
                .limit(1)
            )
            is not None
        )
        has_gmail = (
            await db.scalar(
                select(GmailConnection.id)
                .where(
                    GmailConnection.organization_id == organization_id,
                    GmailConnection.connection_status != ChannelConnectionStatus.REVOKED.value,
                )
                .limit(1)
            )
            is not None
        )
        connected_map = {"WHATSAPP": has_wa, "TELEGRAM": has_tg, "GMAIL": has_gmail}
        setup_routes = {
            "WHATSAPP": "/whatsapp",
            "TELEGRAM": "/integrations",
            "GMAIL": "/integrations",
        }

        raw_templates: list[dict[str, Any]] = [
            {
                "id": "tpl-whatsapp-ai-support",
                "slug": "whatsapp-ai-customer-support",
                "category": "Customer Support",
                "trigger_type": "WEBHOOK",
                "required_channels": ["WHATSAPP"],
                "title_en": "WhatsApp AI Customer Q&A (Approval-Gated)",
                "title_tr": "WhatsApp Müşteri Sorularını AI ile Yanıtlama",
                "description_en": "Search RAG knowledge for an incoming WhatsApp inquiry, draft an answer, pause for approval, and queue reply.",
                "description_tr": "Gelen WhatsApp sorusunda bilgi tabanını arar, yanıt hazırlar, insan onayından sonra gönderir.",
                "steps": [
                    {
                        "step_id": "search_kb",
                        "action_type": "rag_retrieve_knowledge",
                        "config": {"query": "{{input.question}}", "top_k": 3},
                    },
                    {
                        "step_id": "approve_reply",
                        "action_type": "human_approval_gate",
                        "config": {"reason": "Approve outbound WhatsApp customer answer"},
                    },
                    {
                        "step_id": "notify_operator",
                        "action_type": "emit_notification_event",
                        "config": {
                            "title": "WhatsApp AI answer approved",
                            "message": "Knowledge reply ready for customer.",
                            "channels": ["IN_APP"],
                        },
                    },
                ],
            },
            {
                "id": "tpl-lead-crm-followup",
                "slug": "lead-to-crm-and-followup-task",
                "category": "Sales & CRM",
                "trigger_type": "MANUAL",
                "required_channels": [],
                "title_en": "Customer Inquiry to CRM Record & Follow-up Task",
                "title_tr": "Müşteri Talebinden CRM Kaydı ve Takip Görevi",
                "description_en": "Check existing CRM accounts, create the company if new, and schedule an operational follow-up task.",
                "description_tr": "Mevcut CRM şirketlerini kontrol eder, yeni müşteri kaydı açar ve takip görevi oluşturur.",
                "steps": [
                    {
                        "step_id": "lookup_crm",
                        "action_type": "crm_lookup_companies",
                        "config": {"search": "{{input.company_name}}", "limit": 5},
                    },
                    {
                        "step_id": "create_company",
                        "action_type": "crm_create_company",
                        "config": {
                            "name": "{{input.company_name}}",
                            "industry": "{{input.industry}}",
                        },
                    },
                    {
                        "step_id": "create_followup",
                        "action_type": "ops_create_task",
                        "config": {
                            "title": "Follow up with {{input.company_name}}",
                            "description": "New customer inquiry captured by NEXORA workflow.",
                            "priority": "HIGH",
                        },
                    },
                ],
            },
            {
                "id": "tpl-gmail-triage-draft",
                "slug": "gmail-triage-and-reply-draft",
                "category": "Email Ops",
                "trigger_type": "EVENT",
                "required_channels": ["GMAIL"],
                "title_en": "Gmail Inbox Triage & Safe AI Reply Draft",
                "title_tr": "Gmail Gelen Kutusu Sınıflandırma ve Cevap Taslağı",
                "description_en": "Retrieve policy context from RAG and prepare a safe, approval-gated Gmail reply draft (never auto-sends).",
                "description_tr": "Bilgi tabanından bağlam çeker ve onay gerektiren güvenli Gmail taslağı oluşturur.",
                "steps": [
                    {
                        "step_id": "search_policy",
                        "action_type": "rag_retrieve_knowledge",
                        "config": {"query": "{{input.subject}}", "top_k": 3},
                    },
                    {
                        "step_id": "summarize_email",
                        "action_type": "data_map_transform",
                        "config": {
                            "mapping": {
                                "subject": "{{input.subject}}",
                                "sender": "{{input.sender_email}}",
                            }
                        },
                    },
                    {
                        "step_id": "notify_draft",
                        "action_type": "emit_notification_event",
                        "config": {
                            "title": "Gmail draft prepared for review",
                            "message": "Draft awaiting human review in Unified Inbox.",
                            "channels": ["IN_APP"],
                        },
                    },
                ],
            },
            {
                "id": "tpl-appointment-reminder",
                "slug": "appointment-and-followup-reminder",
                "category": "Operations",
                "trigger_type": "SCHEDULED",
                "required_channels": ["TELEGRAM"],
                "title_en": "Appointment & Follow-up Reminder Automation",
                "title_tr": "Randevu ve Hatırlatma Otomasyonu",
                "description_en": "Create an appointment reminder task and dispatch an internal/Telegram operations alert.",
                "description_tr": "Randevu takip görevi oluşturur ve ekibe/Telegram'a hatırlatma bildirimi üretir.",
                "steps": [
                    {
                        "step_id": "schedule_task",
                        "action_type": "ops_create_task",
                        "config": {
                            "title": "Appointment reminder: {{input.customer_name}}",
                            "description": "Confirm scheduled meeting slot and send details.",
                            "priority": "MEDIUM",
                        },
                    },
                    {
                        "step_id": "emit_reminder",
                        "action_type": "emit_notification_event",
                        "config": {
                            "title": "Upcoming appointment reminder",
                            "message": "Reminder task scheduled for {{input.customer_name}}.",
                            "channels": ["IN_APP"],
                        },
                    },
                ],
            },
            {
                "id": "tpl-quote-rfp-routing",
                "slug": "quote-analysis-and-sales-routing",
                "category": "Sales & CRM",
                "trigger_type": "MANUAL",
                "required_channels": [],
                "title_en": "Quote / RFP Analysis & Sales Team Routing",
                "title_tr": "Teklif Talebi Analizi ve Satış Ekibine Yönlendirme",
                "description_en": "Check CRM history, search pricing docs in RAG, merge context, and create a prioritized sales task.",
                "description_tr": "CRM geçmişini ve bilgi tabanını birleştirip satış ekibine öncelikli teklif görevi açar.",
                "steps": [
                    {
                        "step_id": "crm_check",
                        "action_type": "crm_lookup_companies",
                        "config": {"search": "{{input.company_name}}", "limit": 5},
                    },
                    {
                        "step_id": "rag_pricing",
                        "action_type": "rag_retrieve_knowledge",
                        "config": {"query": "{{input.quote_scope}}", "top_k": 3},
                    },
                    {
                        "step_id": "merge_brief",
                        "action_type": "merge_outputs",
                        "config": {"sources": ["crm_check", "rag_pricing"]},
                    },
                    {
                        "step_id": "assign_sales",
                        "action_type": "ops_create_task",
                        "config": {
                            "title": "Prepare quote for {{input.company_name}}",
                            "description": "Quote brief compiled from CRM and Knowledge Base.",
                            "priority": "HIGH",
                        },
                    },
                ],
            },
            {
                "id": "tpl-complaint-escalation",
                "slug": "complaint-prioritization-human-handoff",
                "category": "Customer Support",
                "trigger_type": "EVENT",
                "required_channels": [],
                "title_en": "Customer Complaint Prioritization & Human Handoff",
                "title_tr": "Müşteri Şikayeti Önceliklendirme ve İnsan Devri",
                "description_en": "Detect high-severity complaint criteria, create an URGENT task, and alert human operators immediately.",
                "description_tr": "Yüksek öncelikli şikayetleri tespit eder, acil görev oluşturur ve insan operatöre bildirir.",
                "steps": [
                    {
                        "step_id": "urgent_task",
                        "action_type": "ops_create_task",
                        "config": {
                            "title": "URGENT Complaint: {{input.customer_name}}",
                            "description": "{{input.complaint_summary}}",
                            "priority": "URGENT",
                        },
                    },
                    {
                        "step_id": "handoff_alert",
                        "action_type": "emit_notification_event",
                        "config": {
                            "title": "Escalated customer complaint",
                            "message": "Immediate human operator intervention requested.",
                            "severity": "HIGH",
                            "channels": ["IN_APP"],
                        },
                    },
                ],
            },
            {
                "id": "tpl-invoice-doc-extract",
                "slug": "invoice-document-extraction",
                "category": "Finance & Docs",
                "trigger_type": "MANUAL",
                "required_channels": [],
                "title_en": "Invoice / Document Processing & Field Extraction",
                "title_tr": "Fatura / Evrak Alma ve Bilgi Çıkarma",
                "description_en": "Query ingested RAG document chunks, map structured invoice metadata, and create a verification task.",
                "description_tr": "Yüklenen belge parçalarını sorgular, yapılandırılmış fatura alanlarını eşler ve doğrulama görevi açar.",
                "steps": [
                    {
                        "step_id": "retrieve_doc",
                        "action_type": "rag_retrieve_knowledge",
                        "config": {"query": "{{input.document_reference}}", "top_k": 4},
                    },
                    {
                        "step_id": "map_fields",
                        "action_type": "data_map_transform",
                        "config": {
                            "mapping": {
                                "document_ref": "{{input.document_reference}}",
                                "vendor": "{{input.vendor_name}}",
                            }
                        },
                    },
                    {
                        "step_id": "verify_invoice_task",
                        "action_type": "ops_create_task",
                        "config": {
                            "title": "Verify extracted invoice {{input.document_reference}}",
                            "description": "Review extracted invoice details before accounting entry.",
                            "priority": "MEDIUM",
                        },
                    },
                ],
            },
            {
                "id": "tpl-order-delivery-lookup",
                "slug": "order-delivery-status-lookup",
                "category": "Logistics & Support",
                "trigger_type": "WEBHOOK",
                "required_channels": [],
                "title_en": "Order & Delivery Status Lookup",
                "title_tr": "Sipariş veya Teslimat Durumu Sorgulama",
                "description_en": "Look up customer account in CRM, search logistics SOPs in RAG, and merge a ready-to-share status payload.",
                "description_tr": "CRM müşteri kaydını ve teslimat kurallarını birleştirip durum özeti oluşturur.",
                "steps": [
                    {
                        "step_id": "find_account",
                        "action_type": "crm_lookup_companies",
                        "config": {"search": "{{input.customer_name}}", "limit": 3},
                    },
                    {
                        "step_id": "lookup_policy",
                        "action_type": "rag_retrieve_knowledge",
                        "config": {"query": "{{input.order_number}}", "top_k": 2},
                    },
                    {
                        "step_id": "merge_status",
                        "action_type": "merge_outputs",
                        "config": {"sources": ["find_account", "lookup_policy"]},
                    },
                ],
            },
            {
                "id": "tpl-daily-executive-report",
                "slug": "daily-business-operations-report",
                "category": "Executive Reporting",
                "trigger_type": "SCHEDULED",
                "required_channels": [],
                "title_en": "Daily Business Operations Digest",
                "title_tr": "Günlük İşletme Raporu Hazırlama",
                "description_en": "Aggregate active CRM accounts, filter priority records, and publish a daily summary notification.",
                "description_tr": "Aktif CRM kayıtlarını filtreler ve yöneticiler için günlük özet bildirimi yayınlar.",
                "steps": [
                    {
                        "step_id": "fetch_accounts",
                        "action_type": "crm_lookup_companies",
                        "config": {"limit": 10},
                    },
                    {
                        "step_id": "merge_digest",
                        "action_type": "merge_outputs",
                        "config": {"sources": ["fetch_accounts"]},
                    },
                    {
                        "step_id": "publish_digest",
                        "action_type": "emit_notification_event",
                        "config": {
                            "title": "Daily NEXORA Business Digest",
                            "message": "Daily CRM & operations summary compiled.",
                            "channels": ["IN_APP"],
                        },
                    },
                ],
            },
            {
                "id": "tpl-human-approved-sensitive-op",
                "slug": "human-approved-sensitive-operation",
                "category": "Governance & Security",
                "trigger_type": "MANUAL",
                "required_channels": [],
                "title_en": "Human-Approved Sensitive Operation Execution",
                "title_tr": "İnsan Onaylı Hassas Operasyon Yürütme",
                "description_en": "Enforce a cryptographic single-use human approval gate before creating a sensitive CRM record and audit alert.",
                "description_tr": "Hassas kayıt ve dış bildirim öncesinde tek kullanımlık kriptografik insan onay kapısı uygular.",
                "steps": [
                    {
                        "step_id": "approval_gate",
                        "action_type": "human_approval_gate",
                        "config": {"operation": "{{input.operation_summary}}"},
                    },
                    {
                        "step_id": "execute_sensitive_task",
                        "action_type": "ops_create_task",
                        "config": {
                            "title": "Approved Sensitive Op: {{input.operation_summary}}",
                            "description": "Executed after explicit human approval.",
                            "priority": "HIGH",
                        },
                    },
                    {
                        "step_id": "audit_notify",
                        "action_type": "emit_notification_event",
                        "config": {
                            "title": "Sensitive operation completed",
                            "message": "Approved operation recorded in audit trail.",
                            "channels": ["IN_APP"],
                        },
                    },
                ],
            },
        ]

        enriched: list[dict[str, Any]] = []
        for tpl in raw_templates:
            req_channels = list(tpl["required_channels"])
            missing = [ch for ch in req_channels if not connected_map.get(ch, False)]
            enriched.append(
                {
                    **tpl,
                    "missing_channels": missing,
                    "setup_status": "NEEDS_CHANNEL_SETUP" if missing else "READY",
                    "setup_wizard_steps": [
                        {
                            "channel": ch,
                            "route": setup_routes.get(ch, "/integrations"),
                            "connected": False,
                        }
                        for ch in missing
                    ],
                }
            )
        return enriched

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
        start_step_id: str | None = None,
        seed_steps_context: dict[str, Any] | None = None,
        retry_count: int = 0,
        replayed_from_run_id: str | None = None,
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
            retry_count=retry_count,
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
        context: dict[str, Any] = {
            "input": dict(payload.input_payload),
            "steps": dict(seed_steps_context or {}),
        }

        executed_steps: list[AutomationWorkflowStepRun] = []
        final_status = WorkflowRunStatus.SUCCEEDED.value
        final_error: str | None = None

        async def _run_graph() -> None:
            nonlocal final_status, final_error
            if start_step_id is not None:
                if start_step_id not in step_map:
                    final_status = WorkflowRunStatus.FAILED.value
                    final_error = f"Replay target step_id '{start_step_id}' not found in version v{ver.version_number}."
                    return
                current_id: str | None = start_step_id
            else:
                current_id = step_order[0] if step_order else None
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
                    elif action_type == "filter_items":
                        raw_items = resolved_cfg.get("items")
                        if not isinstance(raw_items, list):
                            raw_items = []
                        field_name = str(resolved_cfg.get("field") or "")
                        op = str(resolved_cfg.get("operator") or "eq").lower()
                        target_val = resolved_cfg.get("value")
                        matched_items: list[Any] = []
                        for item in raw_items:
                            candidate = item.get(field_name) if isinstance(item, dict) and field_name else item
                            if op == "eq" and candidate == target_val or op == "neq" and candidate != target_val or op == "contains" and str(target_val or "").lower() in str(candidate or "").lower() or op == "gt" and isinstance(candidate, (int, float)) and isinstance(target_val, (int, float)) and candidate > target_val or op == "lt" and isinstance(candidate, (int, float)) and isinstance(target_val, (int, float)) and candidate < target_val:
                                matched_items.append(item)
                        step_output = {
                            "total_in": len(raw_items),
                            "matched_count": len(matched_items),
                            "items": matched_items,
                        }
                    elif action_type == "merge_outputs":
                        source_keys = resolved_cfg.get("sources")
                        merged: dict[str, Any] = {}
                        step_ctx = context.get("steps") or {}
                        if isinstance(source_keys, list) and source_keys:
                            for sk in source_keys:
                                sk_str = str(sk)
                                if sk_str in step_ctx:
                                    merged[sk_str] = step_ctx[sk_str]
                        else:
                            merged = dict(step_ctx)
                        step_output = {"merged_keys": list(merged.keys()), "merged": merged}
                    elif action_type == "telegram_send_message":
                        from app.modules.channels.schemas import TelegramSendRequest
                        from app.modules.channels.service import TelegramBotService

                        conn_id = str(resolved_cfg.get("connection_id") or "")
                        chat_id = str(resolved_cfg.get("chat_id") or "")
                        msg_text = str(resolved_cfg.get("text") or "")
                        if not conn_id or not chat_id or not msg_text:
                            raise ValidationDomainError(
                                "telegram_send_message requires 'connection_id', 'chat_id', and 'text'."
                            )
                        if vault_cipher is None:
                            raise ValidationDomainError("Vault cipher is required for Telegram delivery.")
                        step_output = await TelegramBotService.send_message(
                            db,
                            ctx=ctx,
                            cipher=vault_cipher,
                            settings=settings,
                            connection_id=conn_id,
                            payload=TelegramSendRequest(chat_id=chat_id, text=msg_text),
                            transport=http_transport_override,
                        )
                    elif action_type == "gmail_create_draft":
                        from app.modules.channels.schemas import GmailDraftRequest
                        from app.modules.channels.service import GmailWorkspaceService

                        conn_id = str(resolved_cfg.get("connection_id") or "")
                        to_email = str(resolved_cfg.get("to_email") or "")
                        subject = str(resolved_cfg.get("subject") or "Re: Customer Inquiry")
                        body_text = str(resolved_cfg.get("body_text") or "")
                        if not conn_id or not to_email or not body_text:
                            raise ValidationDomainError(
                                "gmail_create_draft requires 'connection_id', 'to_email', and 'body_text'."
                            )
                        if vault_cipher is None:
                            raise ValidationDomainError("Vault cipher is required for Gmail draft creation.")
                        draft_resp = await GmailWorkspaceService.create_draft(
                            db,
                            ctx=ctx,
                            cipher=vault_cipher,
                            settings=settings,
                            connection_id=conn_id,
                            payload=GmailDraftRequest(
                                to_email=to_email,
                                subject=subject,
                                body_text=body_text,
                            ),
                            transport=http_transport_override,
                        )
                        step_output = {
                            "draft_message_id": draft_resp.id,
                            "external_draft_id": draft_resp.external_message_id,
                            "approval_status": draft_resp.approval_status,
                            "delivery_status": draft_resp.delivery_status,
                        }
                    elif action_type == "whatsapp_send_message":
                        from app.modules.whatsapp.schemas import (
                            WhatsAppSendMessageRequest,
                        )
                        from app.modules.whatsapp.service import WhatsAppService

                        acct_id = str(resolved_cfg.get("account_id") or "")
                        recipient_phone = str(
                            resolved_cfg.get("recipient_phone") or resolved_cfg.get("to_phone") or ""
                        )
                        body_text = str(resolved_cfg.get("body_text") or "")
                        if not acct_id or not recipient_phone or not body_text:
                            raise ValidationDomainError(
                                "whatsapp_send_message requires 'account_id', 'recipient_phone', and 'body_text'."
                            )
                        wa_resp = await WhatsAppService.send_message(
                            db,
                            ctx=ctx,
                            payload=WhatsAppSendMessageRequest(
                                account_id=acct_id,
                                recipient_phone=recipient_phone,
                                body_text=body_text,
                            ),
                            settings=settings,
                            vault_cipher=vault_cipher,
                            transport_override=http_transport_override,
                        )
                        step_output = {
                            "whatsapp_message_id": wa_resp.id,
                            "status": wa_resp.status,
                            "requires_approval": wa_resp.requires_approval,
                            "execution_mode": wa_resp.execution_mode,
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
                    "retry_count": retry_count,
                    "replayed_from_run_id": replayed_from_run_id,
                },
            )
            await db.commit()

        return _run_to_resp(run, executed_steps)

    @staticmethod
    async def replay_failed_run(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        run_id: str,
        mode: str,
        input_override: dict[str, Any] | None,
        approval_id: str | None,
        settings: Settings,
        vault_cipher: AES256GCMEnvelopeCipher | None = None,
        http_transport_override: httpx.AsyncBaseTransport | None = None,
    ) -> WorkflowRunResponse:
        """Replay a FAILED/CANCELLED workflow run from the failed step without duplicating earlier steps."""
        orig_run = await db.scalar(
            select(AutomationWorkflowRun).where(
                AutomationWorkflowRun.id == run_id,
                AutomationWorkflowRun.organization_id == ctx.organization_id,
            )
        )
        if orig_run is None:
            raise NotFoundError("Workflow run not found in the active organization.")
        if orig_run.status not in {
            WorkflowRunStatus.FAILED.value,
            WorkflowRunStatus.CANCELLED.value,
            WorkflowRunStatus.BLOCKED.value,
        }:
            raise ConflictError(
                f"Only FAILED, BLOCKED, or CANCELLED workflow runs can be replayed (current status: '{orig_run.status}')."
            )

        orig_steps = list(
            (
                await db.scalars(
                    select(AutomationWorkflowStepRun)
                    .where(
                        AutomationWorkflowStepRun.organization_id == ctx.organization_id,
                        AutomationWorkflowStepRun.run_id == orig_run.id,
                    )
                    .order_by(AutomationWorkflowStepRun.step_index.asc())
                )
            ).all()
        )

        start_step_id: str | None = None
        seed_steps: dict[str, Any] = {}
        if mode == "from_failed_step":
            for st in orig_steps:
                if st.status == WorkflowStepStatus.SUCCEEDED.value:
                    seed_steps[st.step_id] = dict(st.output_summary_json or {})
                else:
                    start_step_id = st.step_id
                    break

        merged_input = dict(orig_run.input_payload_json or {})
        if input_override:
            merged_input.update(input_override)

        return await WorkflowService.execute_workflow(
            db,
            ctx=ctx,
            workflow_id=orig_run.workflow_id,
            payload=WorkflowExecuteRequest(
                input_payload=merged_input,
                workspace_id=orig_run.workspace_id,
                version_number=orig_run.version_number,
                requested_environment=orig_run.environment_mode,  # type: ignore[arg-type]
                approval_id=approval_id,
            ),
            settings=settings,
            vault_cipher=vault_cipher,
            trigger_type_override="REPLAY",
            http_transport_override=http_transport_override,
            nesting_depth=orig_run.nesting_depth,
            start_step_id=start_step_id,
            seed_steps_context=seed_steps,
            retry_count=orig_run.retry_count + 1,
            replayed_from_run_id=orig_run.id,
        )
