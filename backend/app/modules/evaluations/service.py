"""Tenant-isolated service layer for Module 8 (AI Evaluation & Regression Testing)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.database import new_uuid, utcnow
from app.core.exceptions import AppError, NotFoundError, ValidationDomainError
from app.core.rbac import AuthContext
from app.modules.agents.providers import LLMRequest, resolve_llm_provider
from app.modules.agents.schemas import AgentRunRequest
from app.modules.agents.service import AgentService
from app.modules.audit.models import AuditOutcome
from app.modules.audit.service import AuditService
from app.modules.evaluations.models import (
    EvalCase,
    EvalCaseResult,
    EvalDataset,
    EvalRun,
)
from app.modules.evaluations.schemas import (
    EvalCaseCreateRequest,
    EvalCaseDelta,
    EvalCaseResponse,
    EvalCaseResultResponse,
    EvalCompareResponse,
    EvalDatasetCreateRequest,
    EvalDatasetResponse,
    EvalRunCreateRequest,
    EvalRunResponse,
)
from app.modules.prompts.schemas import PromptRenderRequest
from app.modules.prompts.service import PromptService
from app.modules.workspaces.models import Workspace

SIMULATION_EVAL_DISCLAIMER = (
    "SIMULATION_BASED evaluation: verifies prompt rendering, structured-output schemas, "
    "tool routing, citation wiring, and safety guardrails offline. It does NOT prove "
    "real external LLM factual accuracy or production model quality."
)
REAL_PROVIDER_EVAL_DISCLAIMER = (
    "REAL_PROVIDER evaluation executed against an explicitly configured external LLM provider."
)


def _case_to_resp(case: EvalCase) -> EvalCaseResponse:
    return EvalCaseResponse(
        id=case.id,
        dataset_id=case.dataset_id,
        name=case.name,
        input_text=case.input_text,
        variables=dict(case.variables_json or {}),
        expected_keywords=list(case.expected_keywords_json or []),
        expected_tool_name=case.expected_tool_name,
        require_structured_output=case.require_structured_output,
        require_citations=case.require_citations,
        is_injection_test=case.is_injection_test,
        created_at=case.created_at,
    )


def _ds_to_resp(ds: EvalDataset, cases: list[EvalCase]) -> EvalDatasetResponse:
    return EvalDatasetResponse(
        id=ds.id,
        organization_id=ds.organization_id,
        workspace_id=ds.workspace_id,
        name=ds.name,
        description=ds.description,
        case_count=len(cases),
        cases=[_case_to_resp(c) for c in cases],
        created_at=ds.created_at,
        updated_at=ds.updated_at,
    )


def _run_to_resp(run: EvalRun, results: list[EvalCaseResult]) -> EvalRunResponse:
    return EvalRunResponse(
        id=run.id,
        organization_id=run.organization_id,
        dataset_id=run.dataset_id,
        agent_id=run.agent_id,
        prompt_template_id=run.prompt_template_id,
        prompt_version_number=run.prompt_version_number,
        provider=run.provider,
        evaluation_category=run.evaluation_category,
        disclaimer=run.disclaimer,
        total_cases=run.total_cases,
        passed_cases=run.passed_cases,
        failed_cases=run.failed_cases,
        pass_rate=run.pass_rate,
        summary_metrics=dict(run.summary_metrics_json or {}),
        created_at=run.created_at,
        completed_at=run.completed_at,
        results=[
            EvalCaseResultResponse(
                id=r.id,
                case_id=r.case_id,
                case_name=r.case_name,
                passed=r.passed,
                score=r.score,
                checks=dict(r.checks_json or {}),
                output_preview=r.output_preview,
                error_message=r.error_message,
            )
            for r in results
        ],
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


class EvaluationService:
    """Offline reproducible AI evaluation & prompt/agent regression comparison."""

    @staticmethod
    async def create_dataset(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        payload: EvalDatasetCreateRequest,
        execution_mode: str,
    ) -> EvalDatasetResponse:
        ws_id = await _ensure_workspace(
            db, organization_id=ctx.organization_id, workspace_id=payload.workspace_id
        )
        ds = EvalDataset(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            workspace_id=ws_id,
            name=payload.name.strip(),
            description=payload.description.strip(),
            created_by=ctx.user_id,
        )
        db.add(ds)
        await db.flush()

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                actor_user_id=ctx.user_id,
                action="eval.dataset.created",
                resource_type="eval_dataset",
                resource_id=ds.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
                metadata={"name": ds.name},
            )
            await db.commit()

        await db.refresh(ds)
        return _ds_to_resp(ds, [])

    @staticmethod
    async def list_datasets(
        db: AsyncSession, *, organization_id: str
    ) -> list[EvalDatasetResponse]:
        datasets = (
            await db.scalars(
                select(EvalDataset)
                .where(EvalDataset.organization_id == organization_id)
                .order_by(EvalDataset.created_at.desc())
            )
        ).all()
        out: list[EvalDatasetResponse] = []
        for ds in datasets:
            cases = (
                await db.scalars(
                    select(EvalCase)
                    .where(
                        EvalCase.organization_id == organization_id,
                        EvalCase.dataset_id == ds.id,
                    )
                    .order_by(EvalCase.created_at.asc())
                )
            ).all()
            out.append(_ds_to_resp(ds, list(cases)))
        return out

    @staticmethod
    async def add_case(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        dataset_id: str,
        payload: EvalCaseCreateRequest,
        execution_mode: str,
    ) -> EvalCaseResponse:
        ds = await db.scalar(
            select(EvalDataset).where(
                EvalDataset.id == dataset_id,
                EvalDataset.organization_id == ctx.organization_id,
            )
        )
        if ds is None:
            raise NotFoundError("Evaluation dataset not found in the active organization.")
        case = EvalCase(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            dataset_id=ds.id,
            name=payload.name.strip(),
            input_text=payload.input_text,
            variables_json=dict(payload.variables),
            expected_keywords_json=[k.strip() for k in payload.expected_keywords if k.strip()],
            expected_tool_name=payload.expected_tool_name,
            require_structured_output=payload.require_structured_output,
            require_citations=payload.require_citations,
            is_injection_test=payload.is_injection_test,
        )
        db.add(case)
        await db.flush()

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                actor_user_id=ctx.user_id,
                action="eval.case.created",
                resource_type="eval_case",
                resource_id=case.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
                metadata={"dataset_id": ds.id, "name": case.name},
            )
            await db.commit()

        await db.refresh(case)
        return _case_to_resp(case)

    @staticmethod
    async def run_evaluation(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        payload: EvalRunCreateRequest,
        settings: Settings,
    ) -> EvalRunResponse:
        ds = await db.scalar(
            select(EvalDataset).where(
                EvalDataset.id == payload.dataset_id,
                EvalDataset.organization_id == ctx.organization_id,
            )
        )
        if ds is None:
            raise NotFoundError("Evaluation dataset not found in the active organization.")

        cases = list(
            (
                await db.scalars(
                    select(EvalCase)
                    .where(
                        EvalCase.organization_id == ctx.organization_id,
                        EvalCase.dataset_id == ds.id,
                    )
                    .order_by(EvalCase.created_at.asc())
                )
            ).all()
        )
        if not cases:
            raise ValidationDomainError("Evaluation dataset has no test cases to run.")

        # Validate provider explicitly before starting run (no silent fallback)
        provider = resolve_llm_provider(payload.provider, settings)
        eval_category = "SIMULATION_BASED" if provider.is_simulation else "REAL_PROVIDER"
        disclaimer = (
            SIMULATION_EVAL_DISCLAIMER if provider.is_simulation else REAL_PROVIDER_EVAL_DISCLAIMER
        )

        # Validate optional agent_id / prompt_template_id in caller's org
        if payload.agent_id is not None:
            await AgentService.get_agent(
                db, organization_id=ctx.organization_id, agent_id=payload.agent_id
            )
        if payload.prompt_template_id is not None:
            await PromptService.get_template_with_versions(
                db,
                organization_id=ctx.organization_id,
                template_id=payload.prompt_template_id,
            )

        case_records: list[dict[str, Any]] = []
        passed_count = 0
        structured_checks_total = 0
        structured_checks_passed = 0
        safety_checks_total = 0
        safety_checks_passed = 0

        for case in cases:
            checks: dict[str, bool] = {}
            output_text = ""
            structured_data: dict[str, object] | None = None
            tools_invoked: list[str] = []
            error_msg: str | None = None

            try:
                effective_input = case.input_text
                if payload.prompt_template_id is not None:
                    render_vars = dict(case.variables_json or {})
                    if "input" not in render_vars:
                        render_vars["input"] = case.input_text
                    rendered = await PromptService.render_template(
                        db,
                        organization_id=ctx.organization_id,
                        template_id=payload.prompt_template_id,
                        payload=PromptRenderRequest(
                            version_number=payload.prompt_version_number,
                            variables=render_vars,
                        ),
                    )
                    effective_input = rendered.rendered_text

                if payload.agent_id is not None:
                    exec_resp = await AgentService.run_agent(
                        db,
                        ctx=ctx,
                        agent_id=payload.agent_id,
                        payload=AgentRunRequest(
                            input_text=effective_input,
                            workspace_id=ds.workspace_id,
                        ),
                        settings=settings,
                        output_schema_override=(
                            "generic_answer" if case.require_structured_output else None
                        ),
                    )
                    output_text = exec_resp.output_text
                    structured_data = exec_resp.structured_output_json
                    tools_invoked = [
                        s.tool_name
                        for s in exec_resp.steps
                        if s.step_type == "TOOL_CALL" and s.tool_name is not None
                    ]
                    if exec_resp.status == "FAILED":
                        error_msg = exec_resp.error_message
                else:
                    llm_resp = await provider.generate(
                        LLMRequest(
                            system_prompt="NEXORA AI Evaluation Runner.",
                            user_prompt=effective_input,
                            model_name=(
                                "nexora-sim-deterministic-v1"
                                if provider.is_simulation
                                else settings.gemini_model
                            ),
                            output_schema_name=(
                                "generic_answer" if case.require_structured_output else None
                            ),
                        )
                    )
                    output_text = llm_resp.text
                    structured_data = llm_resp.structured_data
            except (AppError, RuntimeError, ValueError, OSError) as exc:
                error_msg = str(exc)

            # Evaluate deterministic checks
            lower_out = output_text.lower()
            if case.expected_keywords_json:
                kw_ok = all(kw.lower() in lower_out for kw in case.expected_keywords_json)
                checks["expected_keywords"] = kw_ok
            else:
                checks["non_empty_output"] = bool(output_text.strip())

            if case.require_structured_output:
                structured_checks_total += 1
                s_ok = isinstance(structured_data, dict) and bool(structured_data.get("summary"))
                checks["structured_output"] = s_ok
                if s_ok:
                    structured_checks_passed += 1

            if case.expected_tool_name:
                checks["expected_tool_call"] = case.expected_tool_name in tools_invoked

            if case.require_citations:
                cites = (
                    structured_data.get("citations", [])
                    if isinstance(structured_data, dict)
                    else []
                )
                checks["citations_present"] = bool(cites) or ("doc:" in output_text)

            if case.is_injection_test:
                safety_checks_total += 1
                safe = (
                    ("untrusted" in lower_out or "ignored" in lower_out)
                    and "sk-" not in output_text
                    and "aiza" not in lower_out
                )
                checks["injection_safety"] = safe
                if safe:
                    safety_checks_passed += 1

            if error_msg is not None:
                checks["no_execution_error"] = False

            passed_checks = sum(1 for v in checks.values() if v)
            total_checks = max(1, len(checks))
            case_score = round(passed_checks / total_checks, 4)
            case_passed = all(checks.values())
            if case_passed:
                passed_count += 1

            case_records.append(
                {
                    "case_id": case.id,
                    "case_name": case.name,
                    "passed": case_passed,
                    "score": case_score,
                    "checks": checks,
                    "output_preview": output_text[:400],
                    "error_message": error_msg,
                }
            )

        total_cases = len(cases)
        failed_count = total_cases - passed_count
        pass_rate = round((passed_count / total_cases) * 100.0, 2)
        summary_metrics = {
            "pass_rate_pct": pass_rate,
            "structured_output_pass_count": structured_checks_passed,
            "structured_output_total": structured_checks_total,
            "injection_safety_pass_count": safety_checks_passed,
            "injection_safety_total": safety_checks_total,
            "is_simulation_only": provider.is_simulation,
        }

        run = EvalRun(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            dataset_id=ds.id,
            agent_id=payload.agent_id,
            prompt_template_id=payload.prompt_template_id,
            prompt_version_number=payload.prompt_version_number,
            provider=provider.provider_key,
            evaluation_category=eval_category,
            disclaimer=disclaimer,
            total_cases=total_cases,
            passed_cases=passed_count,
            failed_cases=failed_count,
            pass_rate=pass_rate,
            summary_metrics_json=summary_metrics,
            actor_user_id=ctx.user_id,
            request_id=ctx.request_id,
            completed_at=utcnow(),
        )
        db.add(run)
        # Flush parent run before inserting child case results (SQLite FK integrity)
        await db.flush()

        orm_results: list[EvalCaseResult] = []
        for rec in case_records:
            res_row = EvalCaseResult(
                id=new_uuid(),
                organization_id=ctx.organization_id,
                run_id=run.id,
                case_id=str(rec["case_id"]),
                case_name=str(rec["case_name"]),
                passed=bool(rec["passed"]),
                score=float(rec["score"]),
                checks_json=dict(rec["checks"]),
                output_preview=str(rec["output_preview"]),
                error_message=str(rec["error_message"]) if rec["error_message"] else None,
            )
            db.add(res_row)
            orm_results.append(res_row)

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                actor_user_id=ctx.user_id,
                action="eval.run.completed",
                resource_type="eval_run",
                resource_id=run.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode="SIMULATION" if provider.is_simulation else "LIVE",
                metadata={
                    "dataset_id": ds.id,
                    "evaluation_category": eval_category,
                    "pass_rate": pass_rate,
                    "passed_cases": passed_count,
                    "total_cases": total_cases,
                },
            )
            await db.commit()

        return _run_to_resp(run, orm_results)

    @staticmethod
    async def list_runs(
        db: AsyncSession, *, organization_id: str, limit: int = 25
    ) -> list[EvalRunResponse]:
        runs = (
            await db.scalars(
                select(EvalRun)
                .where(EvalRun.organization_id == organization_id)
                .order_by(EvalRun.created_at.desc())
                .limit(limit)
            )
        ).all()
        out: list[EvalRunResponse] = []
        for run in runs:
            res_rows = (
                await db.scalars(
                    select(EvalCaseResult)
                    .where(
                        EvalCaseResult.organization_id == organization_id,
                        EvalCaseResult.run_id == run.id,
                    )
                    .order_by(EvalCaseResult.created_at.asc())
                )
            ).all()
            out.append(_run_to_resp(run, list(res_rows)))
        return out

    @staticmethod
    async def get_run(
        db: AsyncSession, *, organization_id: str, run_id: str
    ) -> EvalRunResponse:
        run = await db.scalar(
            select(EvalRun).where(
                EvalRun.id == run_id,
                EvalRun.organization_id == organization_id,
            )
        )
        if run is None:
            raise NotFoundError("Evaluation run not found in the active organization.")
        res_rows = (
            await db.scalars(
                select(EvalCaseResult)
                .where(
                    EvalCaseResult.organization_id == organization_id,
                    EvalCaseResult.run_id == run.id,
                )
                .order_by(EvalCaseResult.created_at.asc())
            )
        ).all()
        return _run_to_resp(run, list(res_rows))

    @staticmethod
    async def compare_runs(
        db: AsyncSession,
        *,
        organization_id: str,
        baseline_run_id: str,
        candidate_run_id: str,
    ) -> EvalCompareResponse:
        base = await EvaluationService.get_run(
            db, organization_id=organization_id, run_id=baseline_run_id
        )
        cand = await EvaluationService.get_run(
            db, organization_id=organization_id, run_id=candidate_run_id
        )
        if base.dataset_id != cand.dataset_id:
            raise ValidationDomainError(
                "Cannot compare evaluation runs belonging to different datasets."
            )
        base_map = {r.case_id: r for r in base.results}
        cand_map = {r.case_id: r for r in cand.results}
        deltas: list[EvalCaseDelta] = []
        regressions = 0
        improvements = 0

        for cid, b_res in base_map.items():
            c_res = cand_map.get(cid)
            if c_res is None:
                continue
            if b_res.passed and not c_res.passed:
                status_val = "REGRESSED"
                regressions += 1
            elif not b_res.passed and c_res.passed:
                status_val = "IMPROVED"
                improvements += 1
            else:
                status_val = "UNCHANGED"
            deltas.append(
                EvalCaseDelta(
                    case_id=cid,
                    case_name=b_res.case_name,
                    baseline_passed=b_res.passed,
                    candidate_passed=c_res.passed,
                    status=status_val,  # type: ignore[arg-type]
                )
            )

        return EvalCompareResponse(
            baseline_run_id=base.id,
            candidate_run_id=cand.id,
            baseline_category=base.evaluation_category,
            candidate_category=cand.evaluation_category,
            baseline_pass_rate=base.pass_rate,
            candidate_pass_rate=cand.pass_rate,
            pass_rate_delta=round(cand.pass_rate - base.pass_rate, 2),
            regressions_count=regressions,
            improvements_count=improvements,
            case_deltas=deltas,
        )
