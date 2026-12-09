"""API router for Module 5 (AI Agent Engine & Workflow 5 Multi-Agent Operations)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rate_limit import apply_scoped_rate_limit
from app.core.rbac import AuthContext, Permission, get_db, require_permission
from app.core.schemas import build_envelope
from app.modules.agents.multi_agent import MultiAgentService
from app.modules.agents.schemas import (
    AgentCreateRequest,
    AgentRunRequest,
    MultiAgentRunRequest,
)
from app.modules.agents.service import AgentService
from app.modules.agents.tools import AgentToolExecutor
from app.modules.beta_controls.service import BetaControlsService

router = APIRouter(prefix="/agents", tags=["AI Agent Engine"])


@router.get("/tools/catalog")
async def list_agent_tool_catalog(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_READ))],
):
    return build_envelope(
        AgentToolExecutor.list_catalog(),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.get("")
async def list_agents(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: Annotated[str | None, Query()] = None,
    role_type: Annotated[str | None, Query()] = None,
):
    items = await AgentService.list_agents(
        db,
        organization_id=ctx.organization_id,
        workspace_id=workspace_id,
        role_type=role_type,
    )
    return build_envelope(
        [i.model_dump(mode="json") for i in items],
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_agent(
    request: Request,
    payload: AgentCreateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_MANAGE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await AgentService.create_agent(
        db,
        ctx=ctx,
        payload=payload,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.get("/executions")
async def list_executions(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
    agent_id: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
):
    items = await AgentService.list_executions(
        db, organization_id=ctx.organization_id, agent_id=agent_id, limit=limit
    )
    return build_envelope(
        [i.model_dump(mode="json") for i in items],
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.get("/multi-runs")
async def list_multi_agent_runs(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
):
    items = await MultiAgentService.list_runs(
        db, organization_id=ctx.organization_id, limit=limit
    )
    return build_envelope(
        [i.model_dump(mode="json") for i in items],
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post(
    "/multi-run",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(apply_scoped_rate_limit("agent_multi_run", scope="expensive"))],
)
async def run_multi_agent(
    request: Request,
    payload: MultiAgentRunRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_RUN))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    async with BetaControlsService.guard_execution(
        db,
        ctx=ctx,
        settings=request.app.state.settings,
        metric_key="agent_runs",
    ):
        result = await MultiAgentService.run_multi_agent(
            db,
            ctx=ctx,
            payload=payload,
            settings=request.app.state.settings,
            vault_cipher=request.app.state.vault_cipher,
        )
    return build_envelope(
        result.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=result.execution_mode,
    )


@router.get("/{agent_id}")
async def get_agent(
    request: Request,
    agent_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    from app.modules.agents.service import _agent_to_resp

    agent = await AgentService.get_agent(
        db, organization_id=ctx.organization_id, agent_id=agent_id
    )
    return build_envelope(
        _agent_to_resp(agent).model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post(
    "/{agent_id}/run",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(apply_scoped_rate_limit("agent_run", scope="expensive"))],
)
async def run_agent(
    request: Request,
    agent_id: str,
    payload: AgentRunRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_RUN))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    async with BetaControlsService.guard_execution(
        db,
        ctx=ctx,
        settings=request.app.state.settings,
        metric_key="agent_runs",
    ):
        result = await AgentService.run_agent(
            db,
            ctx=ctx,
            agent_id=agent_id,
            payload=payload,
            settings=request.app.state.settings,
            vault_cipher=request.app.state.vault_cipher,
        )
    return build_envelope(
        result.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=result.execution_mode,
    )


@router.get("/{agent_id}/sessions")
async def list_agent_memory_sessions(
    request: Request,
    agent_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
):
    sessions = await AgentService.list_memory_sessions(
        db, organization_id=ctx.organization_id, agent_id=agent_id, limit=limit
    )
    return build_envelope(
        sessions,
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.delete("/{agent_id}/sessions/{session_key}")
async def clear_agent_memory_session(
    request: Request,
    agent_id: str,
    session_key: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.AGENTS_MANAGE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    res = await AgentService.clear_memory_session(
        db,
        ctx=ctx,
        agent_id=agent_id,
        session_key=session_key,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
    return build_envelope(
        res,
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
