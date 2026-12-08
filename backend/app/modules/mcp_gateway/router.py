"""API router for Module 9 (MCP Gateway, Tool Governance, Approvals & Exposure)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rbac import AuthContext, Permission, get_db, require_permission
from app.core.schemas import build_envelope
from app.modules.mcp_gateway.schemas import (
    MCPApprovalDecisionRequest,
    MCPExposureUpdateRequest,
    MCPServerApprovalDecisionRequest,
    MCPServerCreateRequest,
    MCPServerUpdateRequest,
    MCPToolExecuteRequest,
    MCPToolPolicyUpdateRequest,
)
from app.modules.mcp_gateway.service import MCPGatewayService, _server_to_resp

router = APIRouter(prefix="/mcp", tags=["MCP Gateway"])


@router.get("/servers")
async def list_servers(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.MCP_SERVERS_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: Annotated[str | None, Query()] = None,
):
    items = await MCPGatewayService.list_servers(
        db, organization_id=ctx.organization_id, workspace_id=workspace_id
    )
    return build_envelope(
        [i.model_dump(mode="json") for i in items],
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/servers", status_code=status.HTTP_201_CREATED)
async def register_server(
    request: Request,
    payload: MCPServerCreateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.MCP_SERVERS_REGISTER))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await MCPGatewayService.register_server(
        db, ctx=ctx, payload=payload, settings=request.app.state.settings
    )
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.get("/servers/{server_id}")
async def get_server(
    request: Request,
    server_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.MCP_SERVERS_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    srv = await MCPGatewayService.get_server(
        db, organization_id=ctx.organization_id, server_id=server_id
    )
    return build_envelope(
        _server_to_resp(srv).model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.patch("/servers/{server_id}")
async def update_server(
    request: Request,
    server_id: str,
    payload: MCPServerUpdateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.MCP_SERVERS_CONFIGURE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await MCPGatewayService.update_server(
        db,
        ctx=ctx,
        server_id=server_id,
        payload=payload,
        settings=request.app.state.settings,
    )
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/servers/{server_id}/submit-review")
async def submit_server_for_review(
    request: Request,
    server_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.MCP_SERVERS_CONFIGURE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await MCPGatewayService.submit_for_review(db, ctx=ctx, server_id=server_id)
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/servers/{server_id}/approve")
async def approve_server(
    request: Request,
    server_id: str,
    payload: MCPServerApprovalDecisionRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.MCP_SERVERS_APPROVE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await MCPGatewayService.approve_server(
        db, ctx=ctx, server_id=server_id, payload=payload
    )
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/servers/{server_id}/reject")
async def reject_server(
    request: Request,
    server_id: str,
    payload: MCPServerApprovalDecisionRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.MCP_SERVERS_APPROVE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await MCPGatewayService.reject_server(
        db, ctx=ctx, server_id=server_id, reason=payload.reason
    )
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/servers/{server_id}/disable")
async def disable_server(
    request: Request,
    server_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.MCP_SERVERS_DISABLE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await MCPGatewayService.disable_server(db, ctx=ctx, server_id=server_id)
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/servers/{server_id}/discover")
async def discover_server(
    request: Request,
    server_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.MCP_TOOLS_DISCOVER))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await MCPGatewayService.discover_server(
        db,
        ctx=ctx,
        server_id=server_id,
        settings=request.app.state.settings,
        vault_cipher=request.app.state.vault_cipher,
    )
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.get("/tools")
async def list_tools(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.MCP_SERVERS_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
    server_id: Annotated[str | None, Query()] = None,
    workspace_id: Annotated[str | None, Query()] = None,
):
    items = await MCPGatewayService.list_tools(
        db,
        organization_id=ctx.organization_id,
        server_id=server_id,
        workspace_id=workspace_id,
    )
    return build_envelope(
        [i.model_dump(mode="json") for i in items],
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.patch("/tools/{tool_id}/policy")
async def update_tool_policy(
    request: Request,
    tool_id: str,
    payload: MCPToolPolicyUpdateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.MCP_POLICIES_MANAGE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await MCPGatewayService.update_tool_policy(
        db, ctx=ctx, tool_id=tool_id, payload=payload
    )
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/tools/{tool_id}/execute", status_code=status.HTTP_201_CREATED)
async def execute_tool(
    request: Request,
    tool_id: str,
    payload: MCPToolExecuteRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.MCP_TOOLS_EXECUTE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await MCPGatewayService.execute_tool(
        db,
        ctx=ctx,
        tool_id=tool_id,
        payload=payload,
        settings=request.app.state.settings,
        vault_cipher=request.app.state.vault_cipher,
    )
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.get("/approvals")
async def list_approvals(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.MCP_HISTORY_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
    status_filter: Annotated[str | None, Query(alias="status")] = None,
):
    items = await MCPGatewayService.list_approvals(
        db, organization_id=ctx.organization_id, status=status_filter
    )
    return build_envelope(
        [i.model_dump(mode="json") for i in items],
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/approvals/{approval_id}/decide")
async def decide_approval(
    request: Request,
    approval_id: str,
    payload: MCPApprovalDecisionRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.MCP_APPROVALS_DECIDE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await MCPGatewayService.decide_approval(
        db, ctx=ctx, approval_id=approval_id, payload=payload
    )
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.get("/executions")
async def list_executions(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.MCP_HISTORY_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
    server_id: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
):
    items = await MCPGatewayService.list_executions(
        db, organization_id=ctx.organization_id, server_id=server_id, limit=limit
    )
    return build_envelope(
        [i.model_dump(mode="json") for i in items],
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.get("/exposures")
async def list_exposures(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.MCP_SERVERS_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    items = await MCPGatewayService.list_exposures(
        db, organization_id=ctx.organization_id, settings=request.app.state.settings
    )
    return build_envelope(
        [i.model_dump(mode="json") for i in items],
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.put("/exposures/{capability_key}")
async def update_exposure(
    request: Request,
    capability_key: str,
    payload: MCPExposureUpdateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.MCP_EXPOSURE_MANAGE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await MCPGatewayService.update_exposure(
        db,
        ctx=ctx,
        capability_key=capability_key,
        payload=payload,
        settings=request.app.state.settings,
    )
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
