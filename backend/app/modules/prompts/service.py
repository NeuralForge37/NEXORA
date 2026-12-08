"""Tenant-isolated service layer for Module 7 (Prompt Engineering Studio)."""

from __future__ import annotations

import difflib
import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.database import new_uuid, utcnow
from app.core.exceptions import ConflictError, NotFoundError, ValidationDomainError
from app.core.rbac import AuthContext
from app.modules.agents.providers import LLMRequest, resolve_llm_provider
from app.modules.audit.models import AuditOutcome
from app.modules.audit.service import AuditService
from app.modules.prompts.models import (
    PromptTemplate,
    PromptVersion,
    PromptVersionStatus,
)
from app.modules.prompts.schemas import (
    PromptDiffResponse,
    PromptRenderRequest,
    PromptRenderResponse,
    PromptTemplateCreateRequest,
    PromptTemplateResponse,
    PromptTestRequest,
    PromptTestResponse,
    PromptVersionCreateRequest,
    PromptVersionResponse,
    PromptVersionUpdateRequest,
    VariableDefinition,
)
from app.modules.workspaces.models import Workspace

_PLACEHOLDER_RE = re.compile(r"\{\{\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*\}\}")
_FORBIDDEN_CODE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\{%.*?%\}", re.DOTALL),
    re.compile(r"__import__\s*\(", re.IGNORECASE),
    re.compile(r"\b(eval|exec)\s*\(", re.IGNORECASE),
)
_SECRET_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"AIza[0-9A-Za-z\-_]{20,}"),
    re.compile(r"sk-[0-9A-Za-z]{16,}"),
    re.compile(r"-----BEGIN\s+[A-Z ]+PRIVATE KEY-----"),
    re.compile(r"ghp_[0-9A-Za-z]{20,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
)


def extract_variables(template_text: str) -> list[str]:
    found: list[str] = []
    for match in _PLACEHOLDER_RE.finditer(template_text):
        var = match.group(1)
        if var not in found:
            found.append(var)
    return found


def validate_template_safety(template_text: str) -> None:
    """Reject embedded secrets and executable template constructs."""
    for pat in _SECRET_PATTERNS:
        if pat.search(template_text):
            raise ValidationDomainError(
                "Prompt templates must never contain API keys, tokens, or private keys."
            )
    for pat in _FORBIDDEN_CODE_PATTERNS:
        if pat.search(template_text):
            raise ValidationDomainError(
                "Prompt templates only support safe data-only {{variable}} placeholders (no code execution tags)."
            )


def render_safe_template(
    template_text: str,
    variables_schema: dict[str, Any],
    provided_values: dict[str, str],
) -> tuple[str, dict[str, str]]:
    """Data-only variable rendering with strict schema & length validation."""
    placeholders = extract_variables(template_text)
    schema_keys = set(variables_schema.keys())
    all_expected = sorted(set(placeholders) | schema_keys)

    resolved: dict[str, str] = {}
    for key in all_expected:
        spec_raw = variables_schema.get(key)
        spec = (
            VariableDefinition.model_validate(spec_raw)
            if isinstance(spec_raw, dict)
            else VariableDefinition(required=True)
        )
        raw_val = provided_values.get(key)
        if raw_val is None:
            if spec.default is not None:
                raw_val = spec.default
            elif spec.required:
                raise ValidationDomainError(f"Missing required prompt variable: '{key}'.")
            else:
                raw_val = ""
        str_val = str(raw_val)
        if len(str_val) > spec.max_length:
            raise ValidationDomainError(
                f"Prompt variable '{key}' exceeds max length ({spec.max_length})."
            )
        resolved[key] = str_val

    def _replace(match: re.Match[str]) -> str:
        return resolved.get(match.group(1), "")

    rendered = _PLACEHOLDER_RE.sub(_replace, template_text)
    return rendered, resolved


def _ver_to_resp(ver: PromptVersion) -> PromptVersionResponse:
    return PromptVersionResponse(
        id=ver.id,
        template_id=ver.template_id,
        version_number=ver.version_number,
        status=ver.status,
        template_text=ver.template_text,
        variables_schema=dict(ver.variables_schema_json or {}),
        detected_variables=extract_variables(ver.template_text),
        changelog=ver.changelog,
        published_at=ver.published_at,
        created_at=ver.created_at,
    )


def _tpl_to_resp(
    tpl: PromptTemplate, versions: list[PromptVersion] | None = None
) -> PromptTemplateResponse:
    return PromptTemplateResponse(
        id=tpl.id,
        organization_id=tpl.organization_id,
        workspace_id=tpl.workspace_id,
        name=tpl.name,
        slug=tpl.slug,
        description=tpl.description,
        category=tpl.category,
        tags=list(tpl.tags_json or []),
        latest_version=tpl.latest_version,
        published_version=tpl.published_version,
        created_at=tpl.created_at,
        updated_at=tpl.updated_at,
        versions=[_ver_to_resp(v) for v in (versions or [])],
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


class PromptService:
    """Manages versioned, immutable-on-publish prompt templates."""

    @staticmethod
    async def create_template(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        payload: PromptTemplateCreateRequest,
        execution_mode: str,
    ) -> PromptTemplateResponse:
        ws_id = await _ensure_workspace(
            db, organization_id=ctx.organization_id, workspace_id=payload.workspace_id
        )
        validate_template_safety(payload.initial_template_text)

        existing = await db.scalar(
            select(PromptTemplate).where(
                PromptTemplate.organization_id == ctx.organization_id,
                PromptTemplate.slug == payload.slug,
            )
        )
        if existing is not None:
            raise ConflictError(f"Prompt template slug '{payload.slug}' already exists.")

        schema_dict = {k: v.model_dump() for k, v in payload.variables_schema.items()}
        tpl = PromptTemplate(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            workspace_id=ws_id,
            name=payload.name.strip(),
            slug=payload.slug.strip().lower(),
            description=payload.description.strip(),
            category=payload.category.strip().lower(),
            tags_json=[t.strip().lower() for t in payload.tags if t.strip()],
            latest_version=1,
            published_version=None,
            created_by=ctx.user_id,
        )
        db.add(tpl)
        # Flush parent template before adding v1 (SQLite FK integrity)
        await db.flush()

        ver = PromptVersion(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            template_id=tpl.id,
            version_number=1,
            status=PromptVersionStatus.DRAFT.value,
            template_text=payload.initial_template_text,
            variables_schema_json=schema_dict,
            changelog=payload.changelog.strip() or "Initial version",
            created_by=ctx.user_id,
        )
        db.add(ver)

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                actor_user_id=ctx.user_id,
                action="prompt.template.created",
                resource_type="prompt_template",
                resource_id=tpl.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
                metadata={"slug": tpl.slug, "version": 1},
            )
            await db.commit()

        await db.refresh(tpl)
        await db.refresh(ver)
        return _tpl_to_resp(tpl, [ver])

    @staticmethod
    async def list_templates(
        db: AsyncSession,
        *,
        organization_id: str,
        category: str | None = None,
        search: str | None = None,
    ) -> list[PromptTemplateResponse]:
        stmt = (
            select(PromptTemplate)
            .where(PromptTemplate.organization_id == organization_id)
            .order_by(PromptTemplate.updated_at.desc())
        )
        if category:
            stmt = stmt.where(PromptTemplate.category == category.strip().lower())
        templates = (await db.scalars(stmt)).all()
        if search:
            needle = search.strip().lower()
            templates = [
                t
                for t in templates
                if needle in t.name.lower()
                or needle in t.slug.lower()
                or needle in t.description.lower()
            ]
        out: list[PromptTemplateResponse] = []
        for tpl in templates:
            vers = (
                await db.scalars(
                    select(PromptVersion)
                    .where(
                        PromptVersion.organization_id == organization_id,
                        PromptVersion.template_id == tpl.id,
                    )
                    .order_by(PromptVersion.version_number.asc())
                )
            ).all()
            out.append(_tpl_to_resp(tpl, list(vers)))
        return out

    @staticmethod
    async def get_template_with_versions(
        db: AsyncSession, *, organization_id: str, template_id: str
    ) -> tuple[PromptTemplate, list[PromptVersion]]:
        tpl = await db.scalar(
            select(PromptTemplate).where(
                PromptTemplate.id == template_id,
                PromptTemplate.organization_id == organization_id,
            )
        )
        if tpl is None:
            raise NotFoundError("Prompt template not found in the active organization.")
        vers = (
            await db.scalars(
                select(PromptVersion)
                .where(
                    PromptVersion.organization_id == organization_id,
                    PromptVersion.template_id == tpl.id,
                )
                .order_by(PromptVersion.version_number.asc())
            )
        ).all()
        return tpl, list(vers)

    @staticmethod
    async def create_version(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        template_id: str,
        payload: PromptVersionCreateRequest,
        execution_mode: str,
    ) -> PromptVersionResponse:
        validate_template_safety(payload.template_text)
        tpl, _ = await PromptService.get_template_with_versions(
            db, organization_id=ctx.organization_id, template_id=template_id
        )
        next_num = tpl.latest_version + 1
        tpl.latest_version = next_num
        tpl.updated_at = utcnow()
        ver = PromptVersion(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            template_id=tpl.id,
            version_number=next_num,
            status=PromptVersionStatus.DRAFT.value,
            template_text=payload.template_text,
            variables_schema_json={k: v.model_dump() for k, v in payload.variables_schema.items()},
            changelog=payload.changelog.strip() or f"Draft v{next_num}",
            created_by=ctx.user_id,
        )
        db.add(ver)

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                actor_user_id=ctx.user_id,
                action="prompt.version.created",
                resource_type="prompt_version",
                resource_id=ver.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
                metadata={"template_id": tpl.id, "version_number": next_num},
            )
            await db.commit()

        await db.refresh(ver)
        return _ver_to_resp(ver)

    @staticmethod
    async def update_draft_version(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        template_id: str,
        version_number: int,
        payload: PromptVersionUpdateRequest,
        execution_mode: str,
    ) -> PromptVersionResponse:
        validate_template_safety(payload.template_text)
        tpl, versions = await PromptService.get_template_with_versions(
            db, organization_id=ctx.organization_id, template_id=template_id
        )
        target = next((v for v in versions if v.version_number == version_number), None)
        if target is None:
            raise NotFoundError(f"Prompt version v{version_number} not found.")
        if target.status != PromptVersionStatus.DRAFT.value:
            raise ConflictError(
                f"Prompt version v{version_number} has status '{target.status}' and is immutable. "
                "Create a new draft version instead."
            )

        target.template_text = payload.template_text
        if payload.variables_schema is not None:
            target.variables_schema_json = {
                k: v.model_dump() for k, v in payload.variables_schema.items()
            }
        if payload.changelog is not None:
            target.changelog = payload.changelog.strip()
        tpl.updated_at = utcnow()

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                actor_user_id=ctx.user_id,
                action="prompt.version.updated",
                resource_type="prompt_version",
                resource_id=target.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
                metadata={"template_id": tpl.id, "version_number": version_number},
            )
            await db.commit()

        await db.refresh(target)
        return _ver_to_resp(target)

    @staticmethod
    async def publish_version(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        template_id: str,
        version_number: int,
        execution_mode: str,
    ) -> PromptVersionResponse:
        tpl, versions = await PromptService.get_template_with_versions(
            db, organization_id=ctx.organization_id, template_id=template_id
        )
        target = next((v for v in versions if v.version_number == version_number), None)
        if target is None:
            raise NotFoundError(f"Prompt version v{version_number} not found.")
        if target.status == PromptVersionStatus.ARCHIVED.value:
            raise ConflictError("Archived prompt versions cannot be published.")
        if target.status == PromptVersionStatus.PUBLISHED.value:
            return _ver_to_resp(target)

        target.status = PromptVersionStatus.PUBLISHED.value
        target.published_at = utcnow()
        tpl.published_version = target.version_number
        tpl.updated_at = utcnow()

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                actor_user_id=ctx.user_id,
                action="prompt.version.published",
                resource_type="prompt_version",
                resource_id=target.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
                metadata={"template_id": tpl.id, "version_number": target.version_number},
            )
            await db.commit()

        await db.refresh(target)
        return _ver_to_resp(target)

    @staticmethod
    async def _pick_version(
        db: AsyncSession, *, organization_id: str, template_id: str, version_number: int | None
    ) -> tuple[PromptTemplate, PromptVersion]:
        tpl, versions = await PromptService.get_template_with_versions(
            db, organization_id=organization_id, template_id=template_id
        )
        if not versions:
            raise NotFoundError("Prompt template has no versions.")
        if version_number is not None:
            found = next((v for v in versions if v.version_number == version_number), None)
            if found is None:
                raise NotFoundError(f"Prompt version v{version_number} not found.")
            return tpl, found
        if tpl.published_version is not None:
            pub = next((v for v in versions if v.version_number == tpl.published_version), None)
            if pub is not None:
                return tpl, pub
        return tpl, versions[-1]

    @staticmethod
    async def render_template(
        db: AsyncSession,
        *,
        organization_id: str,
        template_id: str,
        payload: PromptRenderRequest,
    ) -> PromptRenderResponse:
        tpl, ver = await PromptService._pick_version(
            db,
            organization_id=organization_id,
            template_id=template_id,
            version_number=payload.version_number,
        )
        rendered, used = render_safe_template(
            ver.template_text, dict(ver.variables_schema_json or {}), payload.variables
        )
        return PromptRenderResponse(
            template_id=tpl.id,
            version_number=ver.version_number,
            status=ver.status,
            rendered_text=rendered,
            used_variables=used,
        )

    @staticmethod
    async def compare_versions(
        db: AsyncSession,
        *,
        organization_id: str,
        template_id: str,
        from_version: int,
        to_version: int,
    ) -> PromptDiffResponse:
        tpl, versions = await PromptService.get_template_with_versions(
            db, organization_id=organization_id, template_id=template_id
        )
        v_from = next((v for v in versions if v.version_number == from_version), None)
        v_to = next((v for v in versions if v.version_number == to_version), None)
        if v_from is None or v_to is None:
            raise NotFoundError("Requested prompt version(s) for comparison were not found.")

        diff_lines = list(
            difflib.unified_diff(
                v_from.template_text.splitlines(),
                v_to.template_text.splitlines(),
                fromfile=f"{tpl.slug}@v{from_version}",
                tofile=f"{tpl.slug}@v{to_version}",
                lineterm="",
            )
        )
        vars_from = set(extract_variables(v_from.template_text))
        vars_to = set(extract_variables(v_to.template_text))
        return PromptDiffResponse(
            template_id=tpl.id,
            from_version=from_version,
            to_version=to_version,
            unified_diff=diff_lines,
            added_variables=sorted(vars_to - vars_from),
            removed_variables=sorted(vars_from - vars_to),
        )

    @staticmethod
    async def test_prompt(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        template_id: str,
        payload: PromptTestRequest,
        settings: Settings,
    ) -> PromptTestResponse:
        provider = resolve_llm_provider(payload.provider, settings)
        tpl, ver = await PromptService._pick_version(
            db,
            organization_id=ctx.organization_id,
            template_id=template_id,
            version_number=payload.version_number,
        )
        rendered, _ = render_safe_template(
            ver.template_text, dict(ver.variables_schema_json or {}), payload.variables
        )
        resp = await provider.generate(
            LLMRequest(
                system_prompt=f"Prompt Studio Test Execution for template '{tpl.slug}' v{ver.version_number}.",
                user_prompt=rendered,
                model_name=(
                    "nexora-sim-deterministic-v1"
                    if provider.is_simulation
                    else settings.gemini_model
                ),
                output_schema_name=payload.output_schema_name,
            )
        )
        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                actor_user_id=ctx.user_id,
                action="prompt.version.tested",
                resource_type="prompt_version",
                resource_id=ver.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=resp.execution_mode,
                metadata={
                    "template_id": tpl.id,
                    "version_number": ver.version_number,
                    "provider": resp.provider,
                },
            )
            await db.commit()

        return PromptTestResponse(
            template_id=tpl.id,
            version_number=ver.version_number,
            provider=resp.provider,
            model_name=resp.model_name,
            execution_mode=resp.execution_mode,
            rendered_prompt=rendered,
            output_text=resp.text,
            structured_output=resp.structured_data,
            input_tokens=resp.input_tokens,
            output_tokens=resp.output_tokens,
        )
