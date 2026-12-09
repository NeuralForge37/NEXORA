"""Service & FastAPI router for Module 26 (AI Adoption & Training)."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import new_uuid, utcnow
from app.core.exceptions import NotFoundError
from app.core.rbac import AuthContext, Permission, get_db, require_permission
from app.core.schemas import build_envelope
from app.modules.audit.models import AuditOutcome
from app.modules.audit.service import AuditService
from app.modules.auth.models import MembershipStatus, OrganizationMembership
from app.modules.training.models import AdoptionProgress, TrainingModule

BUILTIN_TRAINING_CURRICULUM: list[dict[str, Any]] = [
    {
        "slug": "ai-governance-and-pii-safety",
        "title": "AI Governance, PII Protection & Secrets Hygiene",
        "category": "Security & Privacy",
        "difficulty": "FOUNDATION",
        "estimated_minutes": 15,
        "summary": "Learn how NEXORA isolates tenant data, enforces Secrets Vault boundaries, and prohibits customer PII on external free-tier LLMs.",
        "content_markdown": (
            "## Core Rules\n"
            "1. Never paste API keys, passwords, or customer PII into prompts or free-tier external LLM providers.\n"
            "2. Always distinguish `SIMULATION`, `SANDBOX`, and `LIVE` badges before trusting external actions.\n"
            "3. Store all connector credentials in the AES-256-GCM Secrets Vault."
        ),
        "key_takeaways": [
            "Zero customer PII on Gemini Free Tier",
            "Always verify SIMULATION vs LIVE badges",
            "Credentials belong strictly in Secrets Vault",
        ],
        "is_mandatory": True,
    },
    {
        "slug": "prompt-engineering-and-injection-defense",
        "title": "Prompt Studio Versioning & Prompt Injection Defense",
        "category": "AI Operations",
        "difficulty": "INTERMEDIATE",
        "estimated_minutes": 20,
        "summary": "Build reliable versioned prompts with safe {{variable}} placeholders and defend RAG pipelines against indirect prompt injection.",
        "content_markdown": (
            "## Core Rules\n"
            "1. Publish immutable prompt versions via Prompt Studio rather than editing ad-hoc strings.\n"
            "2. Treat retrieved RAG documents as untrusted data inside `<UNTRUSTED_RETRIEVED_DOCUMENT>` boundaries.\n"
            "3. Require structured JSON schemas (`generic_answer` / `specialist_report`) for downstream automation."
        ),
        "key_takeaways": [
            "Publish immutable prompt versions with diff audits",
            "Treat retrieved documents strictly as untrusted data",
            "Validate outputs with Pydantic schemas",
        ],
        "is_mandatory": True,
    },
    {
        "slug": "human-in-the-loop-approval-duties",
        "title": "Human-in-the-Loop (HITL) Approver Responsibilities",
        "category": "Governance",
        "difficulty": "FOUNDATION",
        "estimated_minutes": 15,
        "summary": "Understand SHA-256 payload binding, self-approval blocking, TTL expiration, and decision accountability in Unified Approvals.",
        "content_markdown": (
            "## Core Rules\n"
            "1. Never approve high-risk writes without inspecting the SHA-256 bound payload preview.\n"
            "2. Requesters cannot self-approve sensitive actions (`403 Forbidden`).\n"
            "3. Expired or consumed approvals cannot be replayed (`409 Conflict`)."
        ),
        "key_takeaways": [
            "Inspect payload preview and risk level before approving",
            "Self-approval is blocked at the API boundary",
            "Every decision is written to the hash-chained Audit Trail",
        ],
        "is_mandatory": True,
    },
    {
        "slug": "mcp-tools-and-reliability-gates",
        "title": "MCP 6-Tier Risk Governance & AI Reliability Lab Gates",
        "category": "Reliability",
        "difficulty": "ADVANCED",
        "estimated_minutes": 25,
        "summary": "Review MCP schema-drift revalidation, 6-tier tool risk classes, and Release Gate decisions (`PROMOTE` / `HOLD_REVIEW` / `BLOCK_RELEASE`).",
        "content_markdown": (
            "## Core Rules\n"
            "1. Newly discovered MCP tools stay `DISABLED` until an admin reviews and approves their SHA-256 schema fingerprint.\n"
            "2. Keep offline `SIMULATION` Reliability Lab gates strictly separate from optional `LIVE` provider verification.\n"
            "3. Investigate DLQ non-idempotent jobs manually rather than forcing blind retries."
        ),
        "key_takeaways": [
            "Approve MCP tool schema fingerprints explicitly",
            "Never mix SIMULATION and LIVE Reliability Lab scores",
            "Use SHA-256 evidence reports for release sign-off",
        ],
        "is_mandatory": False,
    },
]


class TrainingProgressRequest(BaseModel):
    module_id: str | None = Field(default=None, max_length=36)
    module_slug: str | None = Field(default=None, max_length=80)
    department: str = Field(default="General", min_length=1, max_length=80)
    status: Literal["NOT_STARTED", "IN_PROGRESS", "COMPLETED"] = "COMPLETED"
    score_pct: int = Field(default=100, ge=0, le=100)
    notes: str = Field(default="", max_length=1000)


class TrainingModuleWithProgressResponse(BaseModel):
    id: str
    slug: str
    title: str
    category: str
    difficulty: str
    estimated_minutes: int
    summary: str
    content_markdown: str
    key_takeaways: list[str]
    is_mandatory: bool
    is_builtin: bool
    user_status: str
    user_score_pct: int
    user_department: str | None
    user_completed_at: datetime | None


class TrainingService:
    """Manages built-in AI adoption training curriculum and real SQL adoption metrics."""

    @staticmethod
    async def ensure_builtin_modules(
        db: AsyncSession, *, organization_id: str
    ) -> list[TrainingModule]:
        rows = list(
            (
                await db.scalars(
                    select(TrainingModule)
                    .where(TrainingModule.organization_id == organization_id)
                    .order_by(TrainingModule.is_mandatory.desc(), TrainingModule.title.asc())
                )
            ).all()
        )
        existing_slugs = {r.slug for r in rows}
        added = False
        for spec in BUILTIN_TRAINING_CURRICULUM:
            if spec["slug"] in existing_slugs:
                continue
            mod = TrainingModule(
                id=new_uuid(),
                organization_id=organization_id,
                slug=spec["slug"],
                title=spec["title"],
                category=spec["category"],
                difficulty=spec["difficulty"],
                estimated_minutes=spec["estimated_minutes"],
                summary=spec["summary"],
                content_markdown=spec["content_markdown"],
                key_takeaways_json=list(spec["key_takeaways"]),
                is_mandatory=bool(spec["is_mandatory"]),
                is_builtin=True,
            )
            db.add(mod)
            rows.append(mod)
            added = True
        if added:
            try:
                await db.commit()
            except IntegrityError:
                await db.rollback()
                rows = list(
                    (
                        await db.scalars(
                            select(TrainingModule)
                            .where(TrainingModule.organization_id == organization_id)
                            .order_by(TrainingModule.is_mandatory.desc(), TrainingModule.title.asc())
                        )
                    ).all()
                )
        return rows

    @classmethod
    async def list_modules_for_user(
        cls, db: AsyncSession, *, ctx: AuthContext
    ) -> list[TrainingModuleWithProgressResponse]:
        modules = await cls.ensure_builtin_modules(db, organization_id=ctx.organization_id)
        progress_rows = list(
            (
                await db.scalars(
                    select(AdoptionProgress).where(
                        AdoptionProgress.organization_id == ctx.organization_id,
                        AdoptionProgress.user_id == ctx.user_id,
                    )
                )
            ).all()
        )
        prog_by_mod = {p.module_id: p for p in progress_rows}
        out: list[TrainingModuleWithProgressResponse] = []
        for m in modules:
            prog = prog_by_mod.get(m.id)
            out.append(
                TrainingModuleWithProgressResponse(
                    id=m.id,
                    slug=m.slug,
                    title=m.title,
                    category=m.category,
                    difficulty=m.difficulty,
                    estimated_minutes=m.estimated_minutes,
                    summary=m.summary,
                    content_markdown=m.content_markdown,
                    key_takeaways=list(m.key_takeaways_json or []),
                    is_mandatory=m.is_mandatory,
                    is_builtin=m.is_builtin,
                    user_status=prog.status if prog else "NOT_STARTED",
                    user_score_pct=prog.score_pct if prog else 0,
                    user_department=prog.department if prog else None,
                    user_completed_at=prog.completed_at if prog else None,
                )
            )
        return out

    @classmethod
    async def get_module_by_slug(
        cls, db: AsyncSession, *, ctx: AuthContext, slug: str
    ) -> TrainingModuleWithProgressResponse:
        items = await cls.list_modules_for_user(db, ctx=ctx)
        cleaned = slug.strip().lower()
        for item in items:
            if item.slug == cleaned:
                return item
        raise NotFoundError(f"Training module '{slug}' not found.")

    @classmethod
    async def record_progress(
        cls, db: AsyncSession, *, ctx: AuthContext, payload: TrainingProgressRequest
    ) -> dict[str, Any]:
        await cls.ensure_builtin_modules(db, organization_id=ctx.organization_id)
        mod: TrainingModule | None = None
        if payload.module_id:
            mod = await db.scalar(
                select(TrainingModule).where(
                    TrainingModule.id == payload.module_id,
                    TrainingModule.organization_id == ctx.organization_id,
                )
            )
        elif payload.module_slug:
            mod = await db.scalar(
                select(TrainingModule).where(
                    TrainingModule.slug == payload.module_slug.strip().lower(),
                    TrainingModule.organization_id == ctx.organization_id,
                )
            )
        if mod is None:
            raise NotFoundError("Training module not found in the active organization.")

        existing = await db.scalar(
            select(AdoptionProgress).where(
                AdoptionProgress.organization_id == ctx.organization_id,
                AdoptionProgress.user_id == ctx.user_id,
                AdoptionProgress.module_id == mod.id,
            )
        )
        now = utcnow()
        if existing is None:
            existing = AdoptionProgress(
                id=new_uuid(),
                organization_id=ctx.organization_id,
                user_id=ctx.user_id,
                module_id=mod.id,
                department=payload.department.strip() or "General",
                status=payload.status,
                score_pct=payload.score_pct,
                completed_at=now if payload.status == "COMPLETED" else None,
                notes=payload.notes.strip(),
            )
            db.add(existing)
        else:
            existing.department = payload.department.strip() or existing.department
            existing.status = payload.status
            existing.score_pct = payload.score_pct
            existing.notes = payload.notes.strip()
            existing.completed_at = now if payload.status == "COMPLETED" else None

        async with AuditService.org_chain_guard(ctx.organization_id):
            await db.flush()
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=None,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="training.progress.recorded",
                resource_type="adoption_progress",
                resource_id=existing.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode="LIVE",
                metadata={
                    "module_slug": mod.slug,
                    "department": existing.department,
                    "status": existing.status,
                    "score_pct": existing.score_pct,
                },
            )
            await db.commit()

        return {
            "id": existing.id,
            "module_id": mod.id,
            "module_slug": mod.slug,
            "department": existing.department,
            "status": existing.status,
            "score_pct": existing.score_pct,
            "completed_at": existing.completed_at.isoformat() if existing.completed_at else None,
        }

    @classmethod
    async def get_adoption_summary(cls, db: AsyncSession, *, ctx: AuthContext) -> dict[str, Any]:
        modules = await cls.ensure_builtin_modules(db, organization_id=ctx.organization_id)
        total_modules = len(modules)
        mandatory_ids = {m.id for m in modules if m.is_mandatory}
        total_mandatory = len(mandatory_ids)

        active_members = int(
            (
                await db.execute(
                    select(func.count(OrganizationMembership.id)).where(
                        OrganizationMembership.organization_id == ctx.organization_id,
                        OrganizationMembership.status == MembershipStatus.ACTIVE.value,
                    )
                )
            ).scalar_one()
        )
        all_progress = list(
            (
                await db.scalars(
                    select(AdoptionProgress).where(
                        AdoptionProgress.organization_id == ctx.organization_id
                    )
                )
            ).all()
        )
        user_completed = sum(
            1 for p in all_progress if p.user_id == ctx.user_id and p.status == "COMPLETED"
        )
        user_mandatory_completed = sum(
            1
            for p in all_progress
            if p.user_id == ctx.user_id
            and p.status == "COMPLETED"
            and p.module_id in mandatory_ids
        )
        total_completed_records = sum(1 for p in all_progress if p.status == "COMPLETED")
        total_possible = active_members * total_modules
        org_adoption_pct = (
            round((total_completed_records / total_possible) * 100.0, 1)
            if total_possible > 0
            else 0.0
        )

        # Department breakdown based strictly on recorded progress rows
        dept_stats: dict[str, dict[str, Any]] = {}
        for p in all_progress:
            bucket = dept_stats.setdefault(
                p.department,
                {"department": p.department, "users": set(), "completed_modules": 0, "total_records": 0},
            )
            bucket["users"].add(p.user_id)
            bucket["total_records"] += 1
            if p.status == "COMPLETED":
                bucket["completed_modules"] += 1

        departments = [
            {
                "department": d["department"],
                "active_learners": len(d["users"]),
                "completed_modules": d["completed_modules"],
                "adoption_pct": round(
                    (d["completed_modules"] / (len(d["users"]) * total_modules)) * 100.0, 1
                )
                if (len(d["users"]) * total_modules) > 0
                else 0.0,
            }
            for d in sorted(dept_stats.values(), key=lambda x: x["department"])
        ]

        return {
            "organization_id": ctx.organization_id,
            "active_members": active_members,
            "total_modules": total_modules,
            "mandatory_modules": total_mandatory,
            "user_completed_modules": user_completed,
            "user_completion_pct": round((user_completed / total_modules) * 100.0, 1)
            if total_modules > 0
            else 0.0,
            "user_mandatory_completed": user_mandatory_completed,
            "org_adoption_pct": org_adoption_pct,
            "departments": departments,
        }


router = APIRouter(prefix="/training", tags=["AI Adoption & Training"])


@router.get("/modules")
async def list_training_modules(
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.TRAINING_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    items = await TrainingService.list_modules_for_user(db, ctx=ctx)
    return build_envelope(
        {"items": [i.model_dump(mode="json") for i in items], "total": len(items)},
        request_id=ctx.request_id,
        execution_mode="LIVE",
    )


@router.get("/modules/{slug}")
async def get_training_module(
    slug: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.TRAINING_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    item = await TrainingService.get_module_by_slug(db, ctx=ctx, slug=slug)
    return build_envelope(
        item.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode="LIVE",
    )


@router.post("/progress")
async def record_training_progress(
    payload: TrainingProgressRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.TRAINING_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await TrainingService.record_progress(db, ctx=ctx, payload=payload)
    return build_envelope(result, request_id=ctx.request_id, execution_mode="LIVE")


@router.get("/adoption-summary")
async def get_training_adoption_summary(
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.TRAINING_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    summary = await TrainingService.get_adoption_summary(db, ctx=ctx)
    return build_envelope(summary, request_id=ctx.request_id, execution_mode="LIVE")
