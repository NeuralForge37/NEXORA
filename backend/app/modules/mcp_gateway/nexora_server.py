"""NEXORA Outbound MCP Server (Section 10): Strictly Allowlisted Read-Only Exposure.

SECURITY BOUNDARY:
- Separate explicit allowlist (`EXPOSABLE_NEXORA_CAPABILITIES`); internal FastAPI endpoints
  are NEVER exposed automatically.
- NEVER exposes Secrets Vault values, raw database access, unrestricted audit data,
  arbitrary filesystem/shell execution, unapproved writes, or cross-tenant records.
- Restricted to `LOCAL_ONLY` mode until a remote MCP caller authentication protocol
  (e.g. OAuth 2.1 / mTLS) is deployed and audited.
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass
from typing import Any

import mcp.shared.memory as mcp_memory
from mcp.client.session import ClientSession
from mcp.server.mcpserver import MCPServer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import ForbiddenError
from app.core.rbac import AuthContext, Permission
from app.modules.audit.models import AuditOutcome
from app.modules.audit.service import AuditService
from app.modules.crm.service import CRMService
from app.modules.dashboard.service import DashboardService
from app.modules.mcp_gateway.models import MCPExposurePolicy, ToolRiskClass
from app.modules.operations.service import OperationsService
from app.modules.rag.embeddings import resolve_embedding_provider
from app.modules.rag.vector_store import resolve_vector_store
from app.modules.reports.service import ReportingService


@dataclass(frozen=True)
class ExposableCapabilitySpec:
    capability_key: str
    exposed_tool_name: str
    description: str
    risk_class: ToolRiskClass
    required_permission: Permission


EXPOSABLE_NEXORA_CAPABILITIES: dict[str, ExposableCapabilitySpec] = {
    "crm_search_companies": ExposableCapabilitySpec(
        capability_key="crm_search_companies",
        exposed_tool_name="nexora_crm_search_companies",
        description="Read-only search of authorized CRM companies within caller organization & workspace.",
        risk_class=ToolRiskClass.READ_ONLY,
        required_permission=Permission.CRM_READ,
    ),
    "ops_list_tasks": ExposableCapabilitySpec(
        capability_key="ops_list_tasks",
        exposed_tool_name="nexora_ops_list_tasks",
        description="Read-only listing of authorized operational tasks within caller organization & workspace.",
        risk_class=ToolRiskClass.READ_ONLY,
        required_permission=Permission.OPS_READ,
    ),
    "dashboard_summary": ExposableCapabilitySpec(
        capability_key="dashboard_summary",
        exposed_tool_name="nexora_dashboard_summary",
        description="Read-only executive dashboard metrics aggregated from caller organization data.",
        risk_class=ToolRiskClass.READ_ONLY,
        required_permission=Permission.DASHBOARD_READ,
    ),
    "rag_search_knowledge": ExposableCapabilitySpec(
        capability_key="rag_search_knowledge",
        exposed_tool_name="nexora_rag_search_knowledge",
        description="Read-only tenant-isolated knowledge search returning cited excerpts.",
        risk_class=ToolRiskClass.READ_ONLY,
        required_permission=Permission.RAG_READ,
    ),
    "business_report_sales_pipeline": ExposableCapabilitySpec(
        capability_key="business_report_sales_pipeline",
        exposed_tool_name="nexora_report_sales_pipeline",
        description="Read-only standardized sales pipeline report for the authorized organization.",
        risk_class=ToolRiskClass.READ_ONLY,
        required_permission=Permission.REPORTS_READ,
    ),
}


def build_nexora_mcp_server(
    db: AsyncSession,
    *,
    ctx: AuthContext,
    workspace_id: str | None,
    settings: Settings,
    enabled_policies: list[MCPExposurePolicy],
) -> MCPServer:
    """Build a caller-scoped official `MCPServer` exposing ONLY enabled allowlisted capabilities."""
    if settings.mcp_server_exposure_mode == "DISABLED":
        raise ForbiddenError("NEXORA outbound MCP server exposure is disabled by server configuration.")

    srv = MCPServer(
        name="nexora-authorized-mcp-server",
        instructions=(
            "Authorized NEXORA read-only MCP server (LOCAL_ONLY). "
            "Every tool enforces organization, workspace, RBAC, and audit logging."
        ),
    )

    enabled_keys = {
        p.capability_key
        for p in enabled_policies
        if p.is_enabled and p.organization_id == ctx.organization_id
    }

    async def _audit_outbound(tool_name: str, outcome: AuditOutcome, meta: dict[str, Any]) -> None:
        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=workspace_id,
                actor_user_id=ctx.user_id,
                action="mcp.outbound_server.tool_called",
                resource_type="mcp_exposure",
                resource_id=tool_name,
                outcome=outcome,
                request_id=ctx.request_id,
                execution_mode="LOCAL",
                metadata=meta,
            )
            await db.commit()

    if "crm_search_companies" in enabled_keys:
        spec = EXPOSABLE_NEXORA_CAPABILITIES["crm_search_companies"]

        @srv.tool(name=spec.exposed_tool_name, description=spec.description)
        async def nexora_crm_search_companies(search: str | None = None, limit: int = 5) -> str:
            if not ctx.has(spec.required_permission):
                await _audit_outbound(spec.exposed_tool_name, AuditOutcome.DENIED, {"reason": "rbac"})
                raise ForbiddenError(f"Caller lacks '{spec.required_permission.value}'.")
            bounded_limit = max(1, min(20, int(limit)))
            items, _ = await CRMService.list_companies(
                db,
                organization_id=ctx.organization_id,
                workspace_id=workspace_id,
                search=search,
                page=1,
                page_size=bounded_limit,
            )
            payload = {
                "organization_id": ctx.organization_id,
                "items": [
                    {"id": c.id, "name": c.name, "industry": c.industry, "status": c.status}
                    for c in items
                ],
            }
            await _audit_outbound(spec.exposed_tool_name, AuditOutcome.SUCCESS, {"count": len(items)})
            return json.dumps(payload)

    if "ops_list_tasks" in enabled_keys:
        spec = EXPOSABLE_NEXORA_CAPABILITIES["ops_list_tasks"]

        @srv.tool(name=spec.exposed_tool_name, description=spec.description)
        async def nexora_ops_list_tasks(status: str | None = None, limit: int = 5) -> str:
            if not ctx.has(spec.required_permission):
                await _audit_outbound(spec.exposed_tool_name, AuditOutcome.DENIED, {"reason": "rbac"})
                raise ForbiddenError(f"Caller lacks '{spec.required_permission.value}'.")
            bounded_limit = max(1, min(20, int(limit)))
            items, _ = await OperationsService.list_tasks(
                db,
                organization_id=ctx.organization_id,
                workspace_id=workspace_id,
                status=status,
                page=1,
                page_size=bounded_limit,
            )
            payload = {
                "organization_id": ctx.organization_id,
                "items": [
                    {"id": t.id, "title": t.title, "status": t.status, "priority": t.priority}
                    for t in items
                ],
            }
            await _audit_outbound(spec.exposed_tool_name, AuditOutcome.SUCCESS, {"count": len(items)})
            return json.dumps(payload)

    if "dashboard_summary" in enabled_keys:
        spec = EXPOSABLE_NEXORA_CAPABILITIES["dashboard_summary"]

        @srv.tool(name=spec.exposed_tool_name, description=spec.description)
        async def nexora_dashboard_summary() -> str:
            if not ctx.has(spec.required_permission):
                await _audit_outbound(spec.exposed_tool_name, AuditOutcome.DENIED, {"reason": "rbac"})
                raise ForbiddenError(f"Caller lacks '{spec.required_permission.value}'.")
            summary = await DashboardService.get_summary(
                db, organization_id=ctx.organization_id, workspace_id=workspace_id
            )
            await _audit_outbound(spec.exposed_tool_name, AuditOutcome.SUCCESS, {"workspace_id": workspace_id})
            return json.dumps(summary, default=str)

    if "rag_search_knowledge" in enabled_keys:
        spec = EXPOSABLE_NEXORA_CAPABILITIES["rag_search_knowledge"]

        @srv.tool(name=spec.exposed_tool_name, description=spec.description)
        async def nexora_rag_search_knowledge(query: str, top_k: int = 3) -> str:
            if not ctx.has(spec.required_permission):
                await _audit_outbound(spec.exposed_tool_name, AuditOutcome.DENIED, {"reason": "rbac"})
                raise ForbiddenError(f"Caller lacks '{spec.required_permission.value}'.")
            bounded_k = max(1, min(10, int(top_k)))
            embedder = resolve_embedding_provider("deterministic_test", settings)
            vecs = await embedder.embed_texts([query[:300]])
            store = resolve_vector_store(settings.database_backend)
            hits = await store.search(
                db,
                organization_id=ctx.organization_id,
                workspace_id=workspace_id,
                query_vector=vecs[0],
                top_k=bounded_k,
                min_score=0.05,
            )
            payload = {
                "matches": [
                    {
                        "document_id": h.document_id,
                        "document_title": h.document_title,
                        "chunk_index": h.chunk_index,
                        "score": h.score,
                        "excerpt": h.content[:240],
                    }
                    for h in hits
                ]
            }
            await _audit_outbound(spec.exposed_tool_name, AuditOutcome.SUCCESS, {"matches": len(hits)})
            return json.dumps(payload)

    if "business_report_sales_pipeline" in enabled_keys:
        spec = EXPOSABLE_NEXORA_CAPABILITIES["business_report_sales_pipeline"]

        @srv.tool(name=spec.exposed_tool_name, description=spec.description)
        async def nexora_report_sales_pipeline() -> str:
            if not ctx.has(spec.required_permission):
                await _audit_outbound(spec.exposed_tool_name, AuditOutcome.DENIED, {"reason": "rbac"})
                raise ForbiddenError(f"Caller lacks '{spec.required_permission.value}'.")
            report = await ReportingService.sales_pipeline_report(
                db, organization_id=ctx.organization_id, workspace_id=workspace_id
            )
            await _audit_outbound(spec.exposed_tool_name, AuditOutcome.SUCCESS, {"report": "sales_pipeline"})
            return json.dumps(report, default=str)

    return srv


async def call_nexora_mcp_server_in_memory(
    srv: MCPServer, *, tool_name: str | None = None, arguments: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Run a real `mcp.ClientSession` against NEXORA's `MCPServer` over in-memory JSON-RPC streams."""
    async with mcp_memory.create_client_server_memory_streams() as (client_streams, server_streams):
        c_read, c_write = client_streams
        s_read, s_write = server_streams
        low = srv._lowlevel_server
        task = asyncio.create_task(low.run(s_read, s_write, low.create_initialization_options()))
        try:
            async with ClientSession(c_read, c_write) as session:
                init_res = await session.initialize()
                tools_res = await session.list_tools()
                listed = [t.name for t in tools_res.tools]
                call_out: dict[str, Any] | None = None
                if tool_name is not None:
                    res = await session.call_tool(tool_name, arguments or {})
                    text_parts = [str(getattr(b, "text", b)) for b in (res.content or [])]
                    call_out = {
                        "is_error": bool(res.is_error),
                        "text": "\n".join(text_parts),
                    }
                return {
                    "protocol_version": str(init_res.protocol_version),
                    "server_name": init_res.server_info.name if init_res.server_info else "unknown",
                    "exposed_tools": listed,
                    "call_result": call_out,
                }
        finally:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
