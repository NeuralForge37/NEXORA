"""Permission-aware Agent Tool Registry with Pydantic validation, timeouts, and approval gates.

SECURITY POLICY:
- NO arbitrary shell, Python eval/exec, unrestricted filesystem, or unrestricted HTTP tools.
- Every tool must be explicitly registered, listed in the agent's allowlist, permitted by
  caller RBAC, scoped strictly to the caller's organization/workspace, and audited.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import ForbiddenError, ValidationDomainError
from app.core.rbac import AuthContext, Permission
from app.modules.crm.service import CRMService
from app.modules.operations.service import OperationsService
from app.modules.rag.embeddings import resolve_embedding_provider
from app.modules.rag.vector_store import resolve_vector_store

MAX_TOOL_INPUT_BYTES = 4096
MAX_TOOL_OUTPUT_BYTES = 16384


class CRMSearchCompaniesArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    search: str | None = Field(default=None, max_length=120)
    limit: int = Field(default=5, ge=1, le=20)


class OpsListTasksArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: str | None = Field(default=None, max_length=24)
    overdue_only: bool = False
    limit: int = Field(default=5, ge=1, le=20)


class RAGSearchKnowledgeArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=2, max_length=300)
    top_k: int = Field(default=3, ge=1, le=10)


class OpsCreateFollowupTaskArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=3, max_length=180)
    priority: str = Field(default="MEDIUM", pattern="^(LOW|MEDIUM|HIGH|URGENT)$")


ToolHandler = Callable[
    [AsyncSession, AuthContext, str | None, Settings, BaseModel],
    Awaitable[dict[str, Any]],
]


@dataclass(frozen=True)
class RegisteredTool:
    name: str
    description: str
    required_permission: Permission
    args_schema: type[BaseModel]
    requires_human_approval: bool
    timeout_seconds: int
    handler: ToolHandler


async def _handle_crm_search_companies(
    db: AsyncSession,
    ctx: AuthContext,
    workspace_id: str | None,
    _settings: Settings,
    args: BaseModel,
) -> dict[str, Any]:
    parsed = CRMSearchCompaniesArgs.model_validate(args.model_dump())
    items, _ = await CRMService.list_companies(
        db,
        organization_id=ctx.organization_id,
        workspace_id=workspace_id,
        search=parsed.search,
        page=1,
        page_size=parsed.limit,
    )
    return {
        "items": [
            {"id": c.id, "name": c.name, "industry": c.industry, "status": c.status}
            for c in items
        ]
    }


async def _handle_ops_list_tasks(
    db: AsyncSession,
    ctx: AuthContext,
    workspace_id: str | None,
    _settings: Settings,
    args: BaseModel,
) -> dict[str, Any]:
    parsed = OpsListTasksArgs.model_validate(args.model_dump())
    items, _ = await OperationsService.list_tasks(
        db,
        organization_id=ctx.organization_id,
        workspace_id=workspace_id,
        status=parsed.status,
        overdue_only=parsed.overdue_only,
        page=1,
        page_size=parsed.limit,
    )
    return {
        "items": [
            {
                "id": t.id,
                "title": t.title,
                "status": t.status,
                "priority": t.priority,
                "is_overdue": t.is_overdue,
            }
            for t in items
        ]
    }


async def _handle_rag_search_knowledge(
    db: AsyncSession,
    ctx: AuthContext,
    workspace_id: str | None,
    settings: Settings,
    args: BaseModel,
) -> dict[str, Any]:
    parsed = RAGSearchKnowledgeArgs.model_validate(args.model_dump())
    embedder = resolve_embedding_provider("deterministic_test", settings)
    vectors = await embedder.embed_texts([parsed.query])
    store = resolve_vector_store(settings.database_backend)
    hits = await store.search(
        db,
        organization_id=ctx.organization_id,
        workspace_id=workspace_id,
        query_vector=vectors[0],
        top_k=parsed.top_k,
        min_score=0.05,
    )
    return {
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


async def _handle_ops_create_followup_task(
    _db: AsyncSession,
    _ctx: AuthContext,
    _workspace_id: str | None,
    _settings: Settings,
    _args: BaseModel,
) -> dict[str, Any]:
    # Never executed autonomously without human approval (blocked before reaching handler)
    raise ForbiddenError("Human approval is required before agents can create operational tasks.")


BUILTIN_AGENT_TOOLS: dict[str, RegisteredTool] = {
    "crm_search_companies": RegisteredTool(
        name="crm_search_companies",
        description="Read-only search of authorized customer companies in the active organization/workspace.",
        required_permission=Permission.CRM_READ,
        args_schema=CRMSearchCompaniesArgs,
        requires_human_approval=False,
        timeout_seconds=5,
        handler=_handle_crm_search_companies,
    ),
    "ops_list_tasks": RegisteredTool(
        name="ops_list_tasks",
        description="Read-only listing of authorized operational tasks and overdue status.",
        required_permission=Permission.OPS_READ,
        args_schema=OpsListTasksArgs,
        requires_human_approval=False,
        timeout_seconds=5,
        handler=_handle_ops_list_tasks,
    ),
    "rag_search_knowledge": RegisteredTool(
        name="rag_search_knowledge",
        description="Read-only similarity search across authorized organization/workspace knowledge chunks.",
        required_permission=Permission.RAG_READ,
        args_schema=RAGSearchKnowledgeArgs,
        requires_human_approval=False,
        timeout_seconds=5,
        handler=_handle_rag_search_knowledge,
    ),
    "ops_create_followup_task": RegisteredTool(
        name="ops_create_followup_task",
        description="Sensitive write tool: proposes a follow-up task (blocked for Human-in-the-Loop approval).",
        required_permission=Permission.OPS_WRITE,
        args_schema=OpsCreateFollowupTaskArgs,
        requires_human_approval=True,
        timeout_seconds=5,
        handler=_handle_ops_create_followup_task,
    ),
}


class ApprovalRequiredError(Exception):
    """Signals that a tool requires human approval before execution."""

    def __init__(self, tool_name: str, reason: str) -> None:
        super().__init__(reason)
        self.tool_name = tool_name
        self.reason = reason


class AgentToolExecutor:
    """Validates and executes strictly bounded, permission-checked agent tools."""

    @staticmethod
    def list_catalog() -> list[dict[str, Any]]:
        return [
            {
                "name": tool.name,
                "description": tool.description,
                "required_permission": tool.required_permission.value,
                "requires_human_approval": tool.requires_human_approval,
                "timeout_seconds": tool.timeout_seconds,
                "args_schema": tool.args_schema.model_json_schema(),
            }
            for tool in BUILTIN_AGENT_TOOLS.values()
        ]

    @staticmethod
    async def validate_allowed_tool_names_for_org(
        db: AsyncSession,
        *,
        organization_id: str,
        workspace_id: str | None,
        tool_names: list[str],
    ) -> list[str]:
        """Validate built-in safe tools AND explicitly approved/enabled MCP tools (`mcp::<ns>`)."""
        from sqlalchemy import select

        from app.modules.mcp_gateway.models import (
            MCPApprovalStatus,
            MCPDiscoveredTool,
            MCPServerRegistration,
            MCPServerStatus,
        )

        cleaned: list[str] = []
        for name in tool_names:
            if name in BUILTIN_AGENT_TOOLS:
                if name not in cleaned:
                    cleaned.append(name)
                continue
            if name.startswith("mcp::"):
                namespaced = name.removeprefix("mcp::")
                row = (
                    await db.execute(
                        select(MCPDiscoveredTool, MCPServerRegistration)
                        .join(
                            MCPServerRegistration,
                            MCPServerRegistration.id == MCPDiscoveredTool.server_id,
                        )
                        .where(
                            MCPDiscoveredTool.organization_id == organization_id,
                            MCPDiscoveredTool.namespaced_name == namespaced,
                        )
                    )
                ).first()
                if row is None:
                    raise ValidationDomainError(
                        f"MCP tool '{name}' not found in the active organization."
                    )
                tool_row, server_row = row
                if (
                    server_row.approval_status != MCPApprovalStatus.APPROVED.value
                    or server_row.status == MCPServerStatus.DISABLED.value
                ):
                    raise ForbiddenError(
                        f"MCP tool '{name}' belongs to an unapproved or disabled MCP server."
                    )
                if not tool_row.is_enabled or tool_row.revalidation_required:
                    raise ForbiddenError(
                        f"MCP tool '{name}' must be enabled and schema-validated before assignment to an agent."
                    )
                if tool_row.workspace_id is not None and workspace_id != tool_row.workspace_id:
                    raise ForbiddenError(
                        f"MCP tool '{name}' is scoped to a different workspace."
                    )
                if name not in cleaned:
                    cleaned.append(name)
                continue
            raise ValidationDomainError(
                f"Tool '{name}' is not registered in NEXORA's safe tool registry."
            )
        return cleaned

    @staticmethod
    def validate_allowed_tool_names(tool_names: list[str]) -> list[str]:
        cleaned: list[str] = []
        for name in tool_names:
            if name not in BUILTIN_AGENT_TOOLS:
                raise ValidationDomainError(
                    f"Tool '{name}' is not registered in NEXORA's safe tool registry."
                )
            if name not in cleaned:
                cleaned.append(name)
        return cleaned

    @staticmethod
    async def resolve_tool_declarations(
        db: AsyncSession,
        *,
        organization_id: str,
        workspace_id: str | None,
        allowed_tools: list[str],
    ) -> list[dict[str, Any]]:
        """Build schema declarations strictly for tools assigned to this agent."""
        from sqlalchemy import select

        from app.modules.mcp_gateway.models import (
            MCPApprovalStatus,
            MCPDiscoveredTool,
            MCPServerRegistration,
            MCPServerStatus,
        )

        declarations: list[dict[str, Any]] = []
        seen: set[str] = set()
        for name in allowed_tools:
            if name in seen:
                continue
            seen.add(name)
            builtin = BUILTIN_AGENT_TOOLS.get(name)
            if builtin is not None:
                declarations.append(
                    {
                        "name": builtin.name,
                        "wire_name": builtin.name,
                        "description": builtin.description,
                        "parameters_json_schema": builtin.args_schema.model_json_schema(),
                    }
                )
                continue
            if name.startswith("mcp::"):
                namespaced = name.removeprefix("mcp::")
                row = (
                    await db.execute(
                        select(MCPDiscoveredTool, MCPServerRegistration)
                        .join(
                            MCPServerRegistration,
                            MCPServerRegistration.id == MCPDiscoveredTool.server_id,
                        )
                        .where(
                            MCPDiscoveredTool.organization_id == organization_id,
                            MCPDiscoveredTool.namespaced_name == namespaced,
                        )
                    )
                ).first()
                if row is None:
                    continue
                tool_row, server_row = row
                if (
                    server_row.approval_status != MCPApprovalStatus.APPROVED.value
                    or server_row.status == MCPServerStatus.DISABLED.value
                    or not tool_row.is_enabled
                    or tool_row.revalidation_required
                ):
                    continue
                if tool_row.workspace_id is not None and workspace_id != tool_row.workspace_id:
                    continue
                wire_name = "mcp__" + namespaced.replace("::", "__")
                declarations.append(
                    {
                        "name": name,
                        "wire_name": wire_name,
                        "description": tool_row.description or f"MCP tool {namespaced}",
                        "parameters_json_schema": dict(tool_row.input_schema_json or {}),
                    }
                )
        return declarations

    @staticmethod
    async def execute_tool(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        workspace_id: str | None,
        settings: Settings,
        allowed_tools: list[str],
        tool_name: str,
        raw_arguments: dict[str, Any],
        agent_id: str | None = None,
    ) -> dict[str, Any]:
        # Route approved MCP tools (`mcp::<server_slug>::<tool_name>`) through MCPGatewayService
        if tool_name.startswith("mcp::"):
            if tool_name not in allowed_tools:
                raise ForbiddenError(
                    f"MCP tool '{tool_name}' is not in this agent's explicit allowed tool list."
                )
            from sqlalchemy import select

            from app.modules.mcp_gateway.models import (
                MCPDiscoveredTool,
                MCPExecutionStatus,
            )
            from app.modules.mcp_gateway.schemas import MCPToolExecuteRequest
            from app.modules.mcp_gateway.service import MCPGatewayService

            namespaced = tool_name.removeprefix("mcp::")
            mcp_tool = await db.scalar(
                select(MCPDiscoveredTool).where(
                    MCPDiscoveredTool.organization_id == ctx.organization_id,
                    MCPDiscoveredTool.namespaced_name == namespaced,
                )
            )
            if mcp_tool is None:
                raise ForbiddenError(
                    f"MCP tool '{tool_name}' is not available in this organization."
                )
            exec_res = await MCPGatewayService.execute_tool(
                db,
                ctx=ctx,
                tool_id=mcp_tool.id,
                payload=MCPToolExecuteRequest(
                    arguments=raw_arguments,
                    workspace_id=workspace_id,
                    agent_id=agent_id,
                ),
                settings=settings,
            )
            if exec_res.status == MCPExecutionStatus.BLOCKED_APPROVAL_REQUIRED.value:
                raise ApprovalRequiredError(
                    tool_name=tool_name,
                    reason=exec_res.error_message
                    or f"MCP tool '{tool_name}' requires human approval.",
                )
            if exec_res.status != MCPExecutionStatus.COMPLETED.value:
                raise ValidationDomainError(
                    exec_res.error_message or f"MCP tool '{tool_name}' failed ({exec_res.status})."
                )
            return {"mcp_tool": namespaced, "result": exec_res.result_summary}

        tool = BUILTIN_AGENT_TOOLS.get(tool_name)
        if tool is None:
            raise ValidationDomainError(f"Unregistered tool '{tool_name}' is denied.")
        if tool_name not in allowed_tools:
            raise ForbiddenError(
                f"Tool '{tool_name}' is not in this agent's allowed tool list."
            )
        if not ctx.has(tool.required_permission):
            raise ForbiddenError(
                f"Caller role '{ctx.role.value}' lacks permission '{tool.required_permission.value}' for tool '{tool_name}'."
            )

        encoded_in = json.dumps(raw_arguments, default=str).encode()
        if len(encoded_in) > MAX_TOOL_INPUT_BYTES:
            raise ValidationDomainError(
                f"Tool '{tool_name}' input exceeds max allowed size ({MAX_TOOL_INPUT_BYTES} bytes)."
            )

        try:
            validated_args = tool.args_schema.model_validate(raw_arguments)
        except ValidationError as exc:
            raise ValidationDomainError(
                f"Invalid parameters for tool '{tool_name}': {exc.errors()[0]['msg']}"
            ) from exc

        if tool.requires_human_approval:
            raise ApprovalRequiredError(
                tool_name=tool_name,
                reason=f"Tool '{tool_name}' is a consequential write action requiring human approval.",
            )

        result = await asyncio.wait_for(
            tool.handler(db, ctx, workspace_id, settings, validated_args),
            timeout=tool.timeout_seconds,
        )
        encoded_out = json.dumps(result, default=str).encode()
        if len(encoded_out) > MAX_TOOL_OUTPUT_BYTES:
            raise ValidationDomainError(
                f"Tool '{tool_name}' output exceeded size limit ({MAX_TOOL_OUTPUT_BYTES} bytes)."
            )
        return result
