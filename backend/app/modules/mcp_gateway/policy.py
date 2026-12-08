"""Centralized MCP Tool Risk Classification & Authorization Policy Engine."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.core.rbac import AuthContext, Permission
from app.modules.mcp_gateway.models import (
    MCPApprovalStatus,
    MCPDiscoveredTool,
    MCPServerRegistration,
    MCPServerStatus,
    PolicyDecision,
    ToolRiskClass,
)

_FINANCIAL_RE = re.compile(
    r"\b(pay|payment|payments|transfer_funds|charge_card|wire_transfer|invoice_pay|financial|refund_money)\b",
    re.IGNORECASE,
)
_DESTRUCTIVE_RE = re.compile(
    r"\b(delete|drop|purge|destroy|wipe|remove_record|terminate)\b",
    re.IGNORECASE,
)
_EXTERNAL_COMM_RE = re.compile(
    r"\b(send_email|whatsapp|sms|notify_customer|publish_external|broadcast)\b",
    re.IGNORECASE,
)
_SENSITIVE_WRITE_RE = re.compile(
    r"\b(update|modify|bulk|reassign|write_customer|mutate)\b",
    re.IGNORECASE,
)
_LOW_RISK_WRITE_RE = re.compile(
    r"\b(create_draft|create_internal_draft|add_note|create_note)\b",
    re.IGNORECASE,
)
_READ_ONLY_RE = re.compile(
    r"\b(search|list|get|read|fetch|lookup|metric|ping)\b|^(search_|list_|get_|read_|fetch_)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class PolicyEvaluationResult:
    decision: PolicyDecision
    reason: str
    risk_class: ToolRiskClass


def default_requires_approval_for_risk(risk_class: ToolRiskClass) -> bool:
    """Return safe default approval requirement per risk class."""
    return risk_class in {
        ToolRiskClass.SENSITIVE_WRITE,
        ToolRiskClass.DESTRUCTIVE,
        ToolRiskClass.EXTERNAL_COMMUNICATION,
        ToolRiskClass.FINANCIAL_OR_HIGH_IMPACT,
    }


def classify_discovered_tool_risk(tool_name: str, description: str) -> ToolRiskClass:
    """Conservative heuristic risk classifier for newly discovered untrusted tools."""
    combined = f"{tool_name} {description}"
    if _FINANCIAL_RE.search(combined):
        return ToolRiskClass.FINANCIAL_OR_HIGH_IMPACT
    if _DESTRUCTIVE_RE.search(combined):
        return ToolRiskClass.DESTRUCTIVE
    if _EXTERNAL_COMM_RE.search(combined):
        return ToolRiskClass.EXTERNAL_COMMUNICATION
    if _SENSITIVE_WRITE_RE.search(combined):
        return ToolRiskClass.SENSITIVE_WRITE
    if _LOW_RISK_WRITE_RE.search(combined):
        return ToolRiskClass.LOW_RISK_WRITE
    if _READ_ONLY_RE.search(tool_name) or _READ_ONLY_RE.search(combined):
        return ToolRiskClass.READ_ONLY
    # Conservative default: treat unknown tools as SENSITIVE_WRITE until reviewed
    return ToolRiskClass.SENSITIVE_WRITE


class MCPPolicyEngine:
    """Centralized policy engine; external MCP servers NEVER decide NEXORA authorization."""

    @staticmethod
    def evaluate(
        *,
        ctx: AuthContext,
        server: MCPServerRegistration,
        tool: MCPDiscoveredTool,
        workspace_id: str | None,
    ) -> PolicyEvaluationResult:
        risk = ToolRiskClass(tool.risk_class)

        # 1. Tenant isolation check
        if server.organization_id != ctx.organization_id or tool.organization_id != ctx.organization_id:
            return PolicyEvaluationResult(
                decision=PolicyDecision.DENY,
                reason="Cross-organization MCP execution is prohibited.",
                risk_class=risk,
            )

        # 2. Workspace scoping check (if server/tool is scoped to a workspace, caller must match)
        if server.workspace_id is not None and workspace_id != server.workspace_id:
            return PolicyEvaluationResult(
                decision=PolicyDecision.DENY,
                reason="Workspace mismatch: MCP server is restricted to a different workspace.",
                risk_class=risk,
            )
        if tool.workspace_id is not None and workspace_id != tool.workspace_id:
            return PolicyEvaluationResult(
                decision=PolicyDecision.DENY,
                reason="Workspace mismatch: MCP tool is restricted to a different workspace.",
                risk_class=risk,
            )

        # 3. Server approval & lifecycle state check
        if server.approval_status != MCPApprovalStatus.APPROVED.value:
            return PolicyEvaluationResult(
                decision=PolicyDecision.DENY,
                reason=f"MCP server '{server.slug}' is not approved (approval_status={server.approval_status}).",
                risk_class=risk,
            )
        if server.status in {
            MCPServerStatus.DRAFT.value,
            MCPServerStatus.PENDING_REVIEW.value,
            MCPServerStatus.DISABLED.value,
            MCPServerStatus.FAILED.value,
        }:
            return PolicyEvaluationResult(
                decision=PolicyDecision.DENY,
                reason=f"MCP server '{server.slug}' cannot execute tools in status '{server.status}'.",
                risk_class=risk,
            )

        # 4. Tool enabled & schema revalidation checks
        if not tool.is_enabled:
            return PolicyEvaluationResult(
                decision=PolicyDecision.DENY,
                reason=f"MCP tool '{tool.namespaced_name}' is disabled and must be explicitly enabled before execution.",
                risk_class=risk,
            )
        if tool.revalidation_required or (
            tool.approved_schema_fingerprint is not None
            and tool.approved_schema_fingerprint != tool.schema_fingerprint
        ):
            return PolicyEvaluationResult(
                decision=PolicyDecision.DENY,
                reason=(
                    f"MCP tool '{tool.namespaced_name}' schema changed or requires revalidation "
                    "before execution is permitted."
                ),
                risk_class=risk,
            )

        # 5. Caller RBAC permissions
        if not ctx.has(Permission.MCP_TOOLS_EXECUTE):
            return PolicyEvaluationResult(
                decision=PolicyDecision.DENY,
                reason=f"Caller role '{ctx.role.value}' lacks 'mcp:tools:execute'.",
                risk_class=risk,
            )
        try:
            req_perm = Permission(tool.required_permission)
        except ValueError:
            return PolicyEvaluationResult(
                decision=PolicyDecision.DENY,
                reason=f"Tool requires unrecognized permission '{tool.required_permission}'.",
                risk_class=risk,
            )
        if not ctx.has(req_perm):
            return PolicyEvaluationResult(
                decision=PolicyDecision.DENY,
                reason=f"Caller role '{ctx.role.value}' lacks required tool permission '{req_perm.value}'.",
                risk_class=risk,
            )

        # 6. Risk-class governance rules
        if risk == ToolRiskClass.FINANCIAL_OR_HIGH_IMPACT:
            return PolicyEvaluationResult(
                decision=PolicyDecision.DENY,
                reason="FINANCIAL_OR_HIGH_IMPACT MCP tools are blocked by policy in Stage 5 (no autonomous financial execution).",
                risk_class=risk,
            )
        if risk == ToolRiskClass.DESTRUCTIVE:
            return PolicyEvaluationResult(
                decision=PolicyDecision.DENY,
                reason="DESTRUCTIVE MCP tools are blocked by default unless a separately authorized workflow exists.",
                risk_class=risk,
            )
        if risk == ToolRiskClass.EXTERNAL_COMMUNICATION:
            return PolicyEvaluationResult(
                decision=PolicyDecision.REQUIRE_APPROVAL,
                reason="EXTERNAL_COMMUNICATION tools require explicit human approval before execution.",
                risk_class=risk,
            )
        if risk == ToolRiskClass.SENSITIVE_WRITE:
            return PolicyEvaluationResult(
                decision=PolicyDecision.REQUIRE_APPROVAL,
                reason="SENSITIVE_WRITE tools require explicit human approval before execution.",
                risk_class=risk,
            )
        if tool.requires_approval:
            return PolicyEvaluationResult(
                decision=PolicyDecision.REQUIRE_APPROVAL,
                reason=f"Tool '{tool.namespaced_name}' is configured to require human approval.",
                risk_class=risk,
            )

        # READ_ONLY and LOW_RISK_WRITE (when requires_approval=False) permitted with audit
        return PolicyEvaluationResult(
            decision=PolicyDecision.ALLOW,
            reason=f"Authorized {risk.value} execution within organization/workspace policy.",
            risk_class=risk,
        )
