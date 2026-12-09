"""Service, curated articles, and router for Module 24 (Documentation & Onboarding)."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import new_uuid, utcnow
from app.core.exceptions import NotFoundError
from app.core.i18n import localize_doc_articles, localize_onboarding_items, resolve_lang
from app.core.rbac import AuthContext, Permission, get_db, require_permission
from app.core.schemas import build_envelope
from app.modules.audit.models import AuditOutcome
from app.modules.audit.service import AuditService
from app.modules.docs_onboarding.models import OnboardingChecklistItem

BUILTIN_DOC_ARTICLES: list[dict[str, Any]] = [
    {
        "slug": "getting-started-tenant-setup",
        "title": "Tenant, Workspace & RBAC Quickstart",
        "category": "Onboarding",
        "audience": "TENANT_ADMIN / OPS_MANAGER",
        "summary": "Configure isolated workspaces, invite team members with least-privilege RBAC roles, and verify active organization context.",
        "doc_ref": "docs/user-guide/DEVELOPER_GUIDE.md",
        "body_markdown": (
            "## 1. Organization & Workspace Isolation\n"
            "Every record in NEXORA is strictly scoped by `organization_id` and optionally `workspace_id`. "
            "Header spoofing (`X-Organization-ID`) for an unauthorized tenant is rejected with `403 Forbidden`.\n\n"
            "## 2. Least-Privilege RBAC Roles\n"
            "Assign `VIEWER` or `AGENT_OPERATOR` for day-to-day usage, `AI_ENGINEER` for prompt/RAG/evaluation management, "
            "`OPS_MANAGER` for operational approvals, and `AUDITOR` for read-only audit chain verification."
        ),
    },
    {
        "slug": "security-and-hitl-governance",
        "title": "Secrets Vault, HITL Approvals & Hash-Chained Audit Trail",
        "category": "Security",
        "audience": "SECURITY / AUDITOR / ADMIN",
        "summary": "Store external credentials in AES-256-GCM Secrets Vault, enforce self-approval prevention, and verify SHA-256 audit integrity.",
        "doc_ref": "SECURITY_STANDARDS.md",
        "body_markdown": (
            "## 1. AES-256-GCM Secrets Vault\n"
            "Never place raw API keys inside prompts, connector JSON configs, or logs. Store credentials in `/vault` "
            "and reference only `vault_secret_id`.\n\n"
            "## 2. Unified Human Approval Center\n"
            "High-risk write operations bind arguments with SHA-256 (`payload_sha256`), block self-approval (`403`), "
            "enforce TTL expiration, and reject replayed decisions (`409`).\n\n"
            "## 3. Audit Trail Verification\n"
            "Run `GET /api/v1/audit/verify-chain` or click **Verify Hash Chain** in `/audit` to confirm tamper-evident log continuity."
        ),
    },
    {
        "slug": "ai-agents-and-rag-playbook",
        "title": "Governed AI Agents, Native Function Calling & RAG Grounding",
        "category": "AI Operations",
        "audience": "AI_ENGINEER / OPS_MANAGER",
        "summary": "Operate bounded agents with allowlisted tools, extra='forbid' parameter validation, untrusted RAG delimiters, and honest citations.",
        "doc_ref": "docs/user-guide/STAGE4_AI_CORE_GUIDE.md",
        "body_markdown": (
            "## 1. Safe Tool Execution\n"
            "Agents can call only tools explicitly listed in `allowed_tools` and authorized by the caller's RBAC permissions. "
            "Native Gemini function calling disables SDK automatic execution (`AutomaticFunctionCallingConfig(disable=True)`) "
            "so NEXORA enforces `extra='forbid'` validation and Human Approval Gates.\n\n"
            "## 2. PII & Free-Tier Safety\n"
            "Never transmit real customer PII to Gemini Free Tier endpoints. Use `SIMULATION` mode or synthetic PII-free datasets during local testing."
        ),
    },
    {
        "slug": "integrations-and-mcp-safety",
        "title": "Integration SDK, Signed Webhooks & MCP 6-Tier Risk Governance",
        "category": "Integrations",
        "audience": "DEVELOPER / AI_ENGINEER",
        "summary": "Connect REST APIs, HMAC-SHA256 webhooks, MCP servers, and n8n/Make/Zapier adapters with SSRF and mode honesty safeguards.",
        "doc_ref": "docs/integrations/INTEGRATION_GUIDES.md",
        "body_markdown": (
            "## 1. Mode Honesty (`SIMULATION` / `LOCAL` / `SANDBOX` / `LIVE`)\n"
            "External automation, WhatsApp, and telephony calls are disabled by default (`*_EXTERNAL_*_ENABLED=false`).\n\n"
            "## 2. MCP Gateway\n"
            "Discovered MCP tools default to `DISABLED` and require schema-fingerprint approval. Outbound NEXORA MCP exposure is restricted to `LOCAL_ONLY` read-only capabilities."
        ),
    },
    {
        "slug": "reliability-lab-release-gate",
        "title": "AI Reliability Lab (RL-1/RL-2/RL-3 & Live Gemini Gate)",
        "category": "Reliability",
        "audience": "QA / AI_ENGINEER / ADMIN",
        "summary": "Run protocol-isolated security, groundedness, latency, chaos, and separated live Gemini gates with SHA-256 evidence artifacts.",
        "doc_ref": "docs/architecture/NEXORA_AI_RELIABILITY_LAB_BLUEPRINT.md",
        "body_markdown": (
            "## 1. Strict SIMULATION vs LIVE Separation\n"
            "Offline suites (`rl1-*`, `rl2-*`, `rl3-*`) validate platform guardrails deterministically without network calls. "
            "The optional `rl-gemini-live-acceptance` suite evaluates `LIVE-01–LIVE-07` in an isolated synthetic database and never mixes into offline scores.\n\n"
            "## 2. CLI Verification\n"
            "Run `python -m app.modules.reliability_lab.cli run --suite all --format json` in CI to enforce deterministic exit codes (`0`/`1`/`2`/`3`)."
        ),
    },
]

DEFAULT_ONBOARDING_STEPS: list[dict[str, Any]] = [
    {
        "step_key": "create_workspace",
        "title": "Verify or Create Operational Workspace",
        "category": "Foundation",
        "description": "Create at least one isolated operational workspace for your team inside Workspaces.",
        "route_path": "/workspaces",
        "sort_order": 1,
    },
    {
        "step_key": "configure_rbac_team",
        "title": "Configure RBAC Roles & Team Members",
        "category": "Security",
        "description": "Add team members in Settings with least-privilege roles (OPS_MANAGER, AI_ENGINEER, AUDITOR, VIEWER).",
        "route_path": "/settings",
        "sort_order": 2,
    },
    {
        "step_key": "store_vault_secret",
        "title": "Store Integration Credentials in Secrets Vault",
        "category": "Security",
        "description": "Register webhook HMAC secrets or external provider credentials inside the AES-256-GCM Secrets Vault.",
        "route_path": "/vault",
        "sort_order": 3,
    },
    {
        "step_key": "index_first_rag_doc",
        "title": "Index First Company Policy in Knowledge (RAG)",
        "category": "AI Operations",
        "description": "Upload a company SOP or policy document and verify grounded, citation-backed retrieval.",
        "route_path": "/knowledge",
        "sort_order": 4,
    },
    {
        "step_key": "verify_audit_chain",
        "title": "Verify Tamper-Evident Audit Hash Chain",
        "category": "Compliance",
        "description": "Open Audit Trail and confirm SHA-256 hash chain continuity across recorded organization events.",
        "route_path": "/audit",
        "sort_order": 5,
    },
    {
        "step_key": "run_reliability_gate",
        "title": "Execute AI Reliability Lab Release Gate",
        "category": "Reliability",
        "description": "Run built-in RL-1/RL-2/RL-3 evaluation suites and review the SHA-256 evidence summary.",
        "route_path": "/reliability-lab",
        "sort_order": 6,
    },
]


class OnboardingStepUpdateRequest(BaseModel):
    is_completed: bool
    notes: str = Field(default="", max_length=1000)


class OnboardingStepResponse(BaseModel):
    id: str
    step_key: str
    title: str
    category: str
    description: str
    route_path: str
    is_completed: bool
    completed_by: str | None
    completed_at: datetime | None
    notes: str
    sort_order: int


def _step_to_resp(row: OnboardingChecklistItem) -> OnboardingStepResponse:
    return OnboardingStepResponse(
        id=row.id,
        step_key=row.step_key,
        title=row.title,
        category=row.category,
        description=row.description,
        route_path=row.route_path,
        is_completed=row.is_completed,
        completed_by=row.completed_by,
        completed_at=row.completed_at,
        notes=row.notes,
        sort_order=row.sort_order,
    )


class DocsOnboardingService:
    """Manages curated in-app documentation and persistent organization onboarding checklists."""

    @staticmethod
    def list_articles(*, category: str | None = None, search: str | None = None) -> list[dict[str, Any]]:
        results = list(BUILTIN_DOC_ARTICLES)
        if category and category.strip():
            cat_l = category.strip().lower()
            results = [a for a in results if a["category"].lower() == cat_l]
        if search and search.strip():
            q = search.strip().lower()
            results = [
                a
                for a in results
                if q in a["title"].lower()
                or q in a["summary"].lower()
                or q in a["body_markdown"].lower()
            ]
        return results

    @staticmethod
    def get_article(slug: str) -> dict[str, Any]:
        cleaned = slug.strip().lower()
        for article in BUILTIN_DOC_ARTICLES:
            if article["slug"] == cleaned:
                return article
        raise NotFoundError(f"Documentation article '{slug}' not found.")

    @staticmethod
    async def ensure_checklist(
        db: AsyncSession, *, organization_id: str
    ) -> list[OnboardingChecklistItem]:
        rows = list(
            (
                await db.scalars(
                    select(OnboardingChecklistItem)
                    .where(OnboardingChecklistItem.organization_id == organization_id)
                    .order_by(OnboardingChecklistItem.sort_order.asc())
                )
            ).all()
        )
        existing_keys = {r.step_key for r in rows}
        added = False
        for spec in DEFAULT_ONBOARDING_STEPS:
            if spec["step_key"] in existing_keys:
                continue
            item = OnboardingChecklistItem(
                id=new_uuid(),
                organization_id=organization_id,
                step_key=spec["step_key"],
                title=spec["title"],
                category=spec["category"],
                description=spec["description"],
                route_path=spec["route_path"],
                sort_order=spec["sort_order"],
                is_completed=False,
            )
            db.add(item)
            rows.append(item)
            added = True
        if added:
            try:
                await db.commit()
            except IntegrityError:
                await db.rollback()
                rows = list(
                    (
                        await db.scalars(
                            select(OnboardingChecklistItem)
                            .where(OnboardingChecklistItem.organization_id == organization_id)
                            .order_by(OnboardingChecklistItem.sort_order.asc())
                        )
                    ).all()
                )
            rows.sort(key=lambda r: r.sort_order)
        return rows

    @classmethod
    async def get_checklist_summary(
        cls, db: AsyncSession, *, organization_id: str
    ) -> dict[str, Any]:
        rows = await cls.ensure_checklist(db, organization_id=organization_id)
        total = len(rows)
        completed = sum(1 for r in rows if r.is_completed)
        pct = round((completed / total) * 100.0, 1) if total > 0 else 0.0
        return {
            "total_steps": total,
            "completed_steps": completed,
            "completion_pct": pct,
            "items": [_step_to_resp(r).model_dump(mode="json") for r in rows],
        }

    @classmethod
    async def update_step(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        step_key: str,
        payload: OnboardingStepUpdateRequest,
    ) -> OnboardingStepResponse:
        await cls.ensure_checklist(db, organization_id=ctx.organization_id)
        row = await db.scalar(
            select(OnboardingChecklistItem).where(
                OnboardingChecklistItem.organization_id == ctx.organization_id,
                OnboardingChecklistItem.step_key == step_key.strip(),
            )
        )
        if row is None:
            raise NotFoundError(f"Onboarding checklist step '{step_key}' not found.")

        row.is_completed = payload.is_completed
        row.notes = payload.notes.strip()
        row.completed_by = ctx.user_id if payload.is_completed else None
        row.completed_at = utcnow() if payload.is_completed else None

        async with AuditService.org_chain_guard(ctx.organization_id):
            await db.flush()
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=None,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="onboarding.step.updated",
                resource_type="onboarding_checklist",
                resource_id=row.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode="LIVE",
                metadata={"step_key": row.step_key, "is_completed": row.is_completed},
            )
            await db.commit()
        return _step_to_resp(row)


router = APIRouter(tags=["Documentation & Onboarding"])


@router.get("/docs-hub/articles")
async def list_docs_hub_articles(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.DOCS_READ))],
    category: str | None = Query(default=None, max_length=64),
    search: str | None = Query(default=None, max_length=120),
):
    lang = resolve_lang(request)
    items = localize_doc_articles(
        DocsOnboardingService.list_articles(category=category, search=search), lang
    )
    return build_envelope(
        {"items": items, "total": len(items)},
        request_id=ctx.request_id,
        execution_mode="LIVE",
    )


@router.get("/docs-hub/articles/{slug}")
async def get_docs_hub_article(
    slug: str,
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.DOCS_READ))],
):
    lang = resolve_lang(request)
    article = localize_doc_articles([DocsOnboardingService.get_article(slug)], lang)[0]
    return build_envelope(article, request_id=ctx.request_id, execution_mode="LIVE")


@router.get("/onboarding/checklist")
async def get_onboarding_checklist(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.DOCS_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    lang = resolve_lang(request)
    summary = await DocsOnboardingService.get_checklist_summary(
        db, organization_id=ctx.organization_id
    )
    summary["items"] = localize_onboarding_items(summary["items"], lang)
    return build_envelope(summary, request_id=ctx.request_id, execution_mode="LIVE")


@router.patch("/onboarding/checklist/{step_key}")
async def update_onboarding_step(
    step_key: str,
    payload: OnboardingStepUpdateRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.ONBOARDING_MANAGE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    updated = await DocsOnboardingService.update_step(
        db, ctx=ctx, step_key=step_key, payload=payload
    )
    return build_envelope(
        updated.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode="LIVE",
    )
