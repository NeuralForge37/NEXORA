"""Tenant-isolated service layer for Module 5 (AI Agent Engine)."""

from __future__ import annotations

import asyncio
import re
import time
from typing import Any

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.database import new_uuid, utcnow
from app.core.exceptions import (
    AppError,
    ForbiddenError,
    NotFoundError,
    ValidationDomainError,
)
from app.core.rbac import AuthContext
from app.core.security import AES256GCMEnvelopeCipher
from app.modules.agents.models import (
    AgentExecution,
    AgentExecutionStep,
    AgentMemoryMessage,
    AgentMemorySession,
    AgentStatus,
    AIAgent,
    ExecutionStatus,
)
from app.modules.agents.providers import (
    STRUCTURED_OUTPUT_SCHEMAS,
    LLMProvider,
    LLMRequest,
    ProviderConfigurationError,
    ToolDeclarationSpec,
    resolve_llm_provider,
)
from app.modules.agents.schemas import (
    AgentCreateRequest,
    AgentExecutionResponse,
    AgentExecutionStepResponse,
    AgentResponse,
    AgentRunRequest,
)
from app.modules.agents.tools import AgentToolExecutor, ApprovalRequiredError
from app.modules.audit.models import AuditOutcome
from app.modules.audit.service import AuditService
from app.modules.workspaces.models import Workspace

_SECRET_REDACT_RE = re.compile(
    r"(AIza[0-9A-Za-z\-_]{20,}|sk-[0-9A-Za-z]{16,}|Bearer\s+[0-9A-Za-z\-._~+/]+=*)",
    re.IGNORECASE,
)


_API_KEY_REDACT_RE = re.compile(
    r"(AIza[0-9A-Za-z_-]{12,}|sk-[0-9A-Za-z_-]{12,}|ghp_[0-9A-Za-z]{20,})"
)


def _redact_text(value: str, *, max_len: int = 1200) -> str:
    cleaned = _SECRET_REDACT_RE.sub("[REDACTED]", value)
    cleaned = _API_KEY_REDACT_RE.sub("[REDACTED]", cleaned)
    if len(cleaned) > max_len:
        return cleaned[:max_len] + "...[truncated]"
    return cleaned


def _agent_to_resp(agent: AIAgent) -> AgentResponse:
    return AgentResponse(
        id=agent.id,
        organization_id=agent.organization_id,
        workspace_id=agent.workspace_id,
        name=agent.name,
        role_type=agent.role_type,
        description=agent.description,
        provider=agent.provider,
        model_name=agent.model_name,
        prompt_template_id=agent.prompt_template_id,
        system_instructions=agent.system_instructions,
        allowed_tools=list(agent.allowed_tools_json or []),
        max_rounds=agent.max_rounds,
        max_tool_calls=agent.max_tool_calls,
        timeout_seconds=agent.timeout_seconds,
        output_schema_name=agent.output_schema_name,
        status=agent.status,
        created_at=agent.created_at,
        updated_at=agent.updated_at,
    )


def _step_to_resp(step: AgentExecutionStep) -> AgentExecutionStepResponse:
    return AgentExecutionStepResponse(
        id=step.id,
        step_index=step.step_index,
        step_type=step.step_type,
        tool_name=step.tool_name,
        status=step.status,
        input_summary_json=dict(step.input_summary_json or {}),
        output_summary_json=dict(step.output_summary_json or {}),
        error_message=step.error_message,
        created_at=step.created_at,
    )


def _exec_to_resp(
    execution: AgentExecution, steps: list[AgentExecutionStep]
) -> AgentExecutionResponse:
    return AgentExecutionResponse(
        id=execution.id,
        organization_id=execution.organization_id,
        workspace_id=execution.workspace_id,
        agent_id=execution.agent_id,
        provider=execution.provider,
        model_name=execution.model_name,
        execution_mode=execution.execution_mode,
        status=execution.status,
        input_text=execution.input_text,
        output_text=execution.output_text,
        structured_output_json=execution.structured_output_json,
        error_message=execution.error_message,
        rounds_used=execution.rounds_used,
        tool_calls_used=execution.tool_calls_used,
        input_tokens=execution.input_tokens,
        output_tokens=execution.output_tokens,
        duration_ms=execution.duration_ms,
        created_at=execution.created_at,
        completed_at=execution.completed_at,
        steps=[_step_to_resp(s) for s in steps],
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


async def _resolve_linked_prompt_text(
    db: AsyncSession, *, organization_id: str, prompt_template_id: str | None
) -> str | None:
    if not prompt_template_id:
        return None
    from app.modules.prompts.models import (
        PromptTemplate,
        PromptVersion,
        PromptVersionStatus,
    )

    tpl = await db.scalar(
        select(PromptTemplate).where(
            PromptTemplate.id == prompt_template_id,
            PromptTemplate.organization_id == organization_id,
        )
    )
    if tpl is None:
        raise NotFoundError("Referenced prompt template not found in the active organization.")
    published = await db.scalar(
        select(PromptVersion)
        .where(
            PromptVersion.organization_id == organization_id,
            PromptVersion.template_id == tpl.id,
            PromptVersion.status == PromptVersionStatus.PUBLISHED.value,
        )
        .order_by(PromptVersion.version_number.desc())
        .limit(1)
    )
    if published is not None:
        return published.template_text
    latest = await db.scalar(
        select(PromptVersion)
        .where(
            PromptVersion.organization_id == organization_id,
            PromptVersion.template_id == tpl.id,
        )
        .order_by(PromptVersion.version_number.desc())
        .limit(1)
    )
    return latest.template_text if latest is not None else None


class AgentService:
    """Manages tenant-isolated AI agents and controlled agent executions."""

    @staticmethod
    async def create_agent(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        payload: AgentCreateRequest,
        execution_mode: str,
    ) -> AgentResponse:
        ws_id = await _ensure_workspace(
            db, organization_id=ctx.organization_id, workspace_id=payload.workspace_id
        )
        validated_tools = await AgentToolExecutor.validate_allowed_tool_names_for_org(
            db,
            organization_id=ctx.organization_id,
            workspace_id=ws_id,
            tool_names=payload.allowed_tools,
        )
        if payload.prompt_template_id:
            await _resolve_linked_prompt_text(
                db,
                organization_id=ctx.organization_id,
                prompt_template_id=payload.prompt_template_id,
            )

        agent = AIAgent(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            workspace_id=ws_id,
            name=payload.name.strip(),
            role_type=payload.role_type.value,
            description=payload.description.strip(),
            provider=payload.provider,
            model_name=payload.model_name.strip(),
            prompt_template_id=payload.prompt_template_id,
            system_instructions=payload.system_instructions.strip(),
            allowed_tools_json=validated_tools,
            max_rounds=payload.max_rounds,
            max_tool_calls=payload.max_tool_calls,
            timeout_seconds=payload.timeout_seconds,
            output_schema_name=payload.output_schema_name,
            status=AgentStatus.ACTIVE.value,
            created_by=ctx.user_id,
        )
        db.add(agent)
        await db.flush()

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                actor_user_id=ctx.user_id,
                action="agent.created",
                resource_type="ai_agent",
                resource_id=agent.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
                metadata={
                    "name": agent.name,
                    "role_type": agent.role_type,
                    "provider": agent.provider,
                    "allowed_tools": validated_tools,
                },
            )
            await db.commit()

        await db.refresh(agent)
        return _agent_to_resp(agent)

    @staticmethod
    async def list_agents(
        db: AsyncSession,
        *,
        organization_id: str,
        workspace_id: str | None = None,
        role_type: str | None = None,
    ) -> list[AgentResponse]:
        stmt = (
            select(AIAgent)
            .where(
                AIAgent.organization_id == organization_id,
                AIAgent.status == AgentStatus.ACTIVE.value,
            )
            .order_by(AIAgent.created_at.desc())
        )
        if workspace_id is not None:
            stmt = stmt.where(AIAgent.workspace_id == workspace_id)
        if role_type is not None:
            stmt = stmt.where(AIAgent.role_type == role_type)
        rows = (await db.scalars(stmt)).all()
        return [_agent_to_resp(a) for a in rows]

    @staticmethod
    async def get_agent(
        db: AsyncSession, *, organization_id: str, agent_id: str
    ) -> AIAgent:
        agent = await db.scalar(
            select(AIAgent).where(
                AIAgent.id == agent_id,
                AIAgent.organization_id == organization_id,
            )
        )
        if agent is None:
            raise NotFoundError("AI agent not found in the active organization.")
        return agent

    @staticmethod
    async def list_executions(
        db: AsyncSession,
        *,
        organization_id: str,
        agent_id: str | None = None,
        limit: int = 25,
    ) -> list[AgentExecutionResponse]:
        stmt = (
            select(AgentExecution)
            .where(AgentExecution.organization_id == organization_id)
            .order_by(AgentExecution.created_at.desc())
            .limit(limit)
        )
        if agent_id is not None:
            stmt = stmt.where(AgentExecution.agent_id == agent_id)
        execs = (await db.scalars(stmt)).all()
        results: list[AgentExecutionResponse] = []
        for ex in execs:
            step_rows = (
                await db.scalars(
                    select(AgentExecutionStep)
                    .where(
                        AgentExecutionStep.organization_id == organization_id,
                        AgentExecutionStep.execution_id == ex.id,
                    )
                    .order_by(AgentExecutionStep.step_index.asc())
                )
            ).all()
            results.append(_exec_to_resp(ex, list(step_rows)))
        return results

    @staticmethod
    async def run_agent(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        agent_id: str,
        payload: AgentRunRequest,
        settings: Settings,
        provider_override: LLMProvider | None = None,
        output_schema_override: str | None = None,
        vault_cipher: AES256GCMEnvelopeCipher | None = None,
    ) -> AgentExecutionResponse:
        agent = await AgentService.get_agent(
            db, organization_id=ctx.organization_id, agent_id=agent_id
        )
        effective_ws = await _ensure_workspace(
            db,
            organization_id=ctx.organization_id,
            workspace_id=payload.workspace_id if payload.workspace_id is not None else agent.workspace_id,
        )

        # Resolve provider explicitly BEFORE running; never silently fall back to simulation or platform paid key
        started = time.perf_counter()
        try:
            if provider_override is not None:
                provider: LLMProvider = provider_override
            elif agent.provider in (
                "gemini",
                "openai",
                "anthropic",
                "nvidia_nim",
                "openai_compatible",
            ):
                from app.modules.byok.service import BYOKService

                resolved_key, resolved_model, resolved_base_url, _ = (
                    await BYOKService.resolve_provider_connection(
                        db,
                        ctx=ctx,
                        provider_name=agent.provider,
                        settings=settings,
                        cipher=vault_cipher,
                    )
                )
                provider = resolve_llm_provider(
                    agent.provider,
                    settings,
                    api_key_override=resolved_key,
                    default_model_override=resolved_model,
                    base_url_override=resolved_base_url,
                )
            else:
                provider = resolve_llm_provider(agent.provider, settings)
        except ProviderConfigurationError as cfg_err:
            failed_exec = AgentExecution(
                id=new_uuid(),
                organization_id=ctx.organization_id,
                workspace_id=effective_ws,
                agent_id=agent.id,
                actor_user_id=ctx.user_id,
                request_id=ctx.request_id,
                provider=agent.provider,
                model_name=agent.model_name,
                execution_mode="UNCONFIGURED",
                status=ExecutionStatus.FAILED.value,
                input_text=_redact_text(payload.input_text),
                output_text="",
                error_message=str(cfg_err.detail),
                rounds_used=0,
                tool_calls_used=0,
                duration_ms=int((time.perf_counter() - started) * 1000),
                completed_at=utcnow(),
            )
            db.add(failed_exec)
            await db.flush()
            async with AuditService.org_chain_guard(ctx.organization_id):
                await AuditService.append_event(
                    db,
                    organization_id=ctx.organization_id,
                    actor_user_id=ctx.user_id,
                    action="agent.execution.failed",
                    resource_type="agent_execution",
                    resource_id=failed_exec.id,
                    outcome=AuditOutcome.FAILURE,
                    request_id=ctx.request_id,
                    execution_mode="UNCONFIGURED",
                    metadata={
                        "agent_id": agent.id,
                        "provider": agent.provider,
                        "reason": str(cfg_err.detail),
                    },
                )
                await db.commit()
            raise

        linked_prompt = await _resolve_linked_prompt_text(
            db,
            organization_id=ctx.organization_id,
            prompt_template_id=agent.prompt_template_id,
        )
        system_prompt = "\n\n".join(
            part for part in [linked_prompt or "", agent.system_instructions] if part.strip()
        )
        effective_schema = output_schema_override or agent.output_schema_name
        raw_tool_decls = await AgentToolExecutor.resolve_tool_declarations(
            db,
            organization_id=ctx.organization_id,
            workspace_id=effective_ws,
            allowed_tools=list(agent.allowed_tools_json or []),
        )
        tool_declarations = [
            ToolDeclarationSpec(
                name=str(d["name"]),
                wire_name=str(d["wire_name"]),
                description=str(d["description"]),
                parameters_json_schema=dict(d.get("parameters_json_schema") or {}),
            )
            for d in raw_tool_decls
        ]
        canonical_to_wire = {d.name: d.resolved_wire_name for d in tool_declarations}

        # Load bounded tenant-scoped conversation memory when session_id is supplied
        memory_session: AgentMemorySession | None = None
        conversation_history: list[dict[str, str]] = []
        if payload.session_id:
            session_key = payload.session_id.strip()
            memory_session = (
                await db.execute(
                    select(AgentMemorySession).where(
                        AgentMemorySession.organization_id == ctx.organization_id,
                        AgentMemorySession.agent_id == agent.id,
                        AgentMemorySession.session_key == session_key,
                    )
                )
            ).scalar_one_or_none()
            if memory_session is not None and payload.memory_window > 0:
                recent_msgs = list(
                    (
                        await db.scalars(
                            select(AgentMemoryMessage)
                            .where(
                                AgentMemoryMessage.organization_id == ctx.organization_id,
                                AgentMemoryMessage.session_id == memory_session.id,
                            )
                            .order_by(AgentMemoryMessage.created_at.desc())
                            .limit(payload.memory_window)
                        )
                    ).all()
                )
                recent_msgs.reverse()
                conversation_history = [
                    {"role": m.role, "content": m.content_redacted} for m in recent_msgs
                ]

        step_records: list[dict[str, Any]] = []
        observations: list[dict[str, Any]] = []
        provider_history: list[Any] = []
        rounds_used = 0
        tool_calls_used = 0
        total_in_tokens = 0
        total_out_tokens = 0
        final_status = ExecutionStatus.COMPLETED.value
        final_output = ""
        final_structured: dict[str, Any] | None = None
        final_error: str | None = None
        exec_mode = "SIMULATION" if provider.is_simulation else "LIVE"
        model_used = agent.model_name

        async def _bounded_loop() -> None:
            nonlocal rounds_used, tool_calls_used, total_in_tokens, total_out_tokens
            nonlocal final_status, final_output, final_structured, final_error, exec_mode, model_used

            for round_idx in range(1, agent.max_rounds + 1):
                rounds_used = round_idx
                llm_req = LLMRequest(
                    system_prompt=system_prompt,
                    user_prompt=payload.input_text,
                    model_name=agent.model_name,
                    allowed_tools=list(agent.allowed_tools_json or []),
                    tool_declarations=tool_declarations,
                    tool_observations=list(observations),
                    provider_history=list(provider_history),
                    conversation_history=list(conversation_history),
                    output_schema_name=effective_schema,
                    round_index=round_idx,
                    max_rounds=agent.max_rounds,
                )
                llm_resp = await provider.generate(llm_req)
                exec_mode = llm_resp.execution_mode
                model_used = llm_resp.model_name
                if llm_resp.input_tokens:
                    total_in_tokens += llm_resp.input_tokens
                if llm_resp.output_tokens:
                    total_out_tokens += llm_resp.output_tokens

                step_records.append(
                    {
                        "step_type": "LLM_CALL",
                        "tool_name": None,
                        "status": "COMPLETED",
                        "input_summary_json": {
                            "round": round_idx,
                            "provider": llm_resp.provider,
                            "model": llm_resp.model_name,
                            "advertised_tools": [d.name for d in tool_declarations],
                            "observations_count": len(observations),
                        },
                        "output_summary_json": {
                            "planned_tools": [tc.tool_name for tc in llm_resp.tool_calls],
                            "planned_calls": [
                                {"tool_name": tc.tool_name, "arguments": tc.arguments}
                                for tc in llm_resp.tool_calls
                            ],
                            "input_tokens": llm_resp.input_tokens,
                            "output_tokens": llm_resp.output_tokens,
                            "text_preview": _redact_text(llm_resp.text, max_len=240),
                        },
                        "error_message": None,
                    }
                )

                if not llm_resp.tool_calls:
                    if effective_schema is not None:
                        schema_cls = STRUCTURED_OUTPUT_SCHEMAS.get(effective_schema)
                        if schema_cls is not None:
                            try:
                                if llm_resp.structured_data is not None:
                                    validated = schema_cls.model_validate(llm_resp.structured_data)
                                else:
                                    validated = schema_cls.model_validate_json(llm_resp.text)
                                final_structured = validated.model_dump()
                            except (ValidationError, ValueError) as exc:
                                final_status = ExecutionStatus.FAILED.value
                                final_error = (
                                    f"Structured output validation failed for '{effective_schema}': {exc}"
                                )
                                return
                    else:
                        final_structured = llm_resp.structured_data
                    final_output = _redact_text(llm_resp.text, max_len=4000)
                    final_status = ExecutionStatus.COMPLETED.value
                    return

                # Execute planned tool calls with strict guardrails
                round_tool_results: list[tuple[str, dict[str, Any], dict[str, Any]]] = []
                for planned in llm_resp.tool_calls:
                    if tool_calls_used >= agent.max_tool_calls:
                        final_status = ExecutionStatus.FAILED.value
                        final_error = (
                            f"Tool call limit exceeded (max_tool_calls={agent.max_tool_calls})."
                        )
                        step_records.append(
                            {
                                "step_type": "GUARDRAIL",
                                "tool_name": planned.tool_name,
                                "status": "BLOCKED",
                                "input_summary_json": {"max_tool_calls": agent.max_tool_calls},
                                "output_summary_json": {},
                                "error_message": final_error,
                            }
                        )
                        return

                    try:
                        tool_res = await AgentToolExecutor.execute_tool(
                            db,
                            ctx=ctx,
                            workspace_id=effective_ws,
                            settings=settings,
                            allowed_tools=list(agent.allowed_tools_json or []),
                            tool_name=planned.tool_name,
                            raw_arguments=planned.arguments,
                            agent_id=agent.id,
                        )
                    except ApprovalRequiredError as appr_err:
                        final_status = ExecutionStatus.BLOCKED_APPROVAL_REQUIRED.value
                        final_error = appr_err.reason
                        final_output = f"[APPROVAL REQUIRED] {appr_err.reason}"
                        step_records.append(
                            {
                                "step_type": "APPROVAL_GATE",
                                "tool_name": planned.tool_name,
                                "status": "BLOCKED_APPROVAL_REQUIRED",
                                "input_summary_json": {"arguments": planned.arguments},
                                "output_summary_json": {"requires_human_approval": True},
                                "error_message": appr_err.reason,
                            }
                        )
                        return
                    except (ForbiddenError, ValidationDomainError) as sec_err:
                        final_status = ExecutionStatus.FAILED.value
                        final_error = sec_err.detail
                        step_records.append(
                            {
                                "step_type": "TOOL_CALL",
                                "tool_name": planned.tool_name,
                                "status": "DENIED",
                                "input_summary_json": {"arguments": planned.arguments},
                                "output_summary_json": {},
                                "error_message": sec_err.detail,
                            }
                        )
                        return
                    except TimeoutError:
                        final_status = ExecutionStatus.TIMED_OUT.value
                        final_error = f"Tool '{planned.tool_name}' exceeded its execution timeout."
                        step_records.append(
                            {
                                "step_type": "TOOL_CALL",
                                "tool_name": planned.tool_name,
                                "status": "TIMED_OUT",
                                "input_summary_json": {"arguments": planned.arguments},
                                "output_summary_json": {},
                                "error_message": final_error,
                            }
                        )
                        return

                    tool_calls_used += 1
                    observations.append(
                        {
                            "tool_name": planned.tool_name,
                            "arguments": planned.arguments,
                            "call_id": planned.call_id,
                            "result": tool_res,
                        }
                    )
                    round_tool_results.append((planned.tool_name, planned.arguments, tool_res))
                    step_records.append(
                        {
                            "step_type": "TOOL_CALL",
                            "tool_name": planned.tool_name,
                            "status": "COMPLETED",
                            "input_summary_json": {"arguments": planned.arguments},
                            "output_summary_json": {
                                "keys": sorted(tool_res.keys()),
                                "count": len(tool_res.get("items", tool_res.get("matches", []))),
                                "result_preview": _redact_text(str(tool_res), max_len=400),
                            },
                            "error_message": None,
                        }
                    )

                # Append lossless native Gemini turn history (preserving any thought_signature)
                if llm_resp.provider_model_content is not None:
                    from google.genai import types

                    if not provider_history:
                        provider_history.append(
                            types.Content(
                                role="user",
                                parts=[types.Part.from_text(text=payload.input_text)],
                            )
                        )
                    provider_history.append(llm_resp.provider_model_content)
                    response_parts = [
                        types.Part.from_function_response(
                            name=canonical_to_wire.get(t_name, t_name),
                            response=t_res if isinstance(t_res, dict) else {"result": t_res},
                        )
                        for t_name, _t_args, t_res in round_tool_results
                    ]
                    provider_history.append(types.Content(role="user", parts=response_parts))

            # Loop ended without final non-tool response
            final_status = ExecutionStatus.FAILED.value
            final_error = f"Maximum execution rounds exceeded (max_rounds={agent.max_rounds})."
            step_records.append(
                {
                    "step_type": "GUARDRAIL",
                    "tool_name": None,
                    "status": "BLOCKED",
                    "input_summary_json": {"max_rounds": agent.max_rounds},
                    "output_summary_json": {},
                    "error_message": final_error,
                }
            )

        try:
            await asyncio.wait_for(_bounded_loop(), timeout=float(agent.timeout_seconds))
        except TimeoutError:
            final_status = ExecutionStatus.TIMED_OUT.value
            final_error = (
                f"Agent execution timed out after {agent.timeout_seconds} second(s)."
            )
            step_records.append(
                {
                    "step_type": "GUARDRAIL",
                    "tool_name": None,
                    "status": "TIMED_OUT",
                    "input_summary_json": {"timeout_seconds": agent.timeout_seconds},
                    "output_summary_json": {},
                    "error_message": final_error,
                }
            )
        except (AppError, RuntimeError, ValueError, OSError) as exc:
            final_status = ExecutionStatus.FAILED.value
            final_error = f"Provider execution failed: {exc}"
            step_records.append(
                {
                    "step_type": "PROVIDER_ERROR",
                    "tool_name": None,
                    "status": "FAILED",
                    "input_summary_json": {"provider": provider.provider_key},
                    "output_summary_json": {},
                    "error_message": _redact_text(str(exc), max_len=400),
                }
            )

        duration_ms = int((time.perf_counter() - started) * 1000)
        execution = AgentExecution(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            workspace_id=effective_ws,
            agent_id=agent.id,
            actor_user_id=ctx.user_id,
            request_id=ctx.request_id,
            provider=provider.provider_key,
            model_name=model_used,
            execution_mode=exec_mode,
            status=final_status,
            input_text=_redact_text(payload.input_text),
            output_text=final_output,
            structured_output_json=final_structured,
            error_message=final_error,
            rounds_used=rounds_used,
            tool_calls_used=tool_calls_used,
            input_tokens=total_in_tokens or None,
            output_tokens=total_out_tokens or None,
            duration_ms=duration_ms,
            completed_at=utcnow(),
        )
        db.add(execution)
        # Flush parent execution before inserting child steps (SQLite PRAGMA foreign_keys=ON)
        await db.flush()

        # Persist redacted user + assistant turns into tenant-scoped conversation memory
        if payload.session_id and final_status == ExecutionStatus.COMPLETED.value:
            session_key = payload.session_id.strip()
            now_ts = utcnow()
            if memory_session is None:
                memory_session = AgentMemorySession(
                    id=new_uuid(),
                    organization_id=ctx.organization_id,
                    workspace_id=effective_ws,
                    agent_id=agent.id,
                    session_key=session_key,
                    actor_user_id=ctx.user_id,
                    message_count=0,
                    last_message_at=now_ts,
                )
                db.add(memory_session)
                await db.flush()
            user_msg = AgentMemoryMessage(
                id=new_uuid(),
                organization_id=ctx.organization_id,
                session_id=memory_session.id,
                execution_id=execution.id,
                role="user",
                content_redacted=_redact_text(payload.input_text, max_len=2000),
                created_at=now_ts,
            )
            asst_msg = AgentMemoryMessage(
                id=new_uuid(),
                organization_id=ctx.organization_id,
                session_id=memory_session.id,
                execution_id=execution.id,
                role="assistant",
                content_redacted=_redact_text(final_output, max_len=2000),
                created_at=utcnow(),
            )
            db.add_all([user_msg, asst_msg])
            memory_session.message_count += 2
            memory_session.last_message_at = utcnow()
            await db.flush()

        orm_steps: list[AgentExecutionStep] = []
        for idx, rec in enumerate(step_records, start=1):
            step = AgentExecutionStep(
                id=new_uuid(),
                organization_id=ctx.organization_id,
                execution_id=execution.id,
                step_index=idx,
                step_type=rec["step_type"],
                tool_name=rec["tool_name"],
                status=rec["status"],
                input_summary_json=rec["input_summary_json"],
                output_summary_json=rec["output_summary_json"],
                error_message=rec["error_message"],
            )
            db.add(step)
            orm_steps.append(step)

        audit_outcome = (
            AuditOutcome.SUCCESS
            if final_status == ExecutionStatus.COMPLETED.value
            else AuditOutcome.DENIED
            if final_status == ExecutionStatus.BLOCKED_APPROVAL_REQUIRED.value
            else AuditOutcome.FAILURE
        )
        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                actor_user_id=ctx.user_id,
                action="agent.executed",
                resource_type="agent_execution",
                resource_id=execution.id,
                outcome=audit_outcome,
                request_id=ctx.request_id,
                execution_mode=exec_mode,
                metadata={
                    "agent_id": agent.id,
                    "provider": provider.provider_key,
                    "status": final_status,
                    "rounds_used": rounds_used,
                    "tool_calls_used": tool_calls_used,
                    "error": final_error,
                },
            )
            await db.commit()

        return _exec_to_resp(execution, orm_steps)

    @staticmethod
    async def list_memory_sessions(
        db: AsyncSession,
        *,
        organization_id: str,
        agent_id: str,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        await AgentService.get_agent(db, organization_id=organization_id, agent_id=agent_id)
        sessions = list(
            (
                await db.scalars(
                    select(AgentMemorySession)
                    .where(
                        AgentMemorySession.organization_id == organization_id,
                        AgentMemorySession.agent_id == agent_id,
                    )
                    .order_by(AgentMemorySession.last_message_at.desc())
                    .limit(limit)
                )
            ).all()
        )
        out: list[dict[str, Any]] = []
        for sess in sessions:
            msgs = list(
                (
                    await db.scalars(
                        select(AgentMemoryMessage)
                        .where(
                            AgentMemoryMessage.organization_id == organization_id,
                            AgentMemoryMessage.session_id == sess.id,
                        )
                        .order_by(AgentMemoryMessage.created_at.asc())
                        .limit(50)
                    )
                ).all()
            )
            out.append(
                {
                    "id": sess.id,
                    "session_key": sess.session_key,
                    "agent_id": sess.agent_id,
                    "message_count": sess.message_count,
                    "last_message_at": sess.last_message_at.isoformat(),
                    "created_at": sess.created_at.isoformat(),
                    "messages": [
                        {
                            "id": m.id,
                            "role": m.role,
                            "content": m.content_redacted,
                            "execution_id": m.execution_id,
                            "created_at": m.created_at.isoformat(),
                        }
                        for m in msgs
                    ],
                }
            )
        return out

    @staticmethod
    async def clear_memory_session(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        agent_id: str,
        session_key: str,
        execution_mode: str,
    ) -> dict[str, Any]:
        await AgentService.get_agent(db, organization_id=ctx.organization_id, agent_id=agent_id)
        sess = (
            await db.execute(
                select(AgentMemorySession).where(
                    AgentMemorySession.organization_id == ctx.organization_id,
                    AgentMemorySession.agent_id == agent_id,
                    AgentMemorySession.session_key == session_key.strip(),
                )
            )
        ).scalar_one_or_none()
        if sess is None:
            raise NotFoundError("Agent memory session not found in this organization.")
        deleted_msgs = sess.message_count
        sess_id = sess.id
        await db.delete(sess)
        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="agent.memory.cleared",
                resource_type="agent_memory_session",
                resource_id=sess_id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
                metadata={"agent_id": agent_id, "session_key": session_key, "deleted_messages": deleted_msgs},
            )
            await db.commit()
        return {"cleared": True, "session_key": session_key, "deleted_messages": deleted_msgs}
