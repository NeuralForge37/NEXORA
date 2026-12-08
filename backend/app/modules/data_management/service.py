"""Safe CSV import (preview, validation, transactional commit/rollback) and export service."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import new_uuid, utcnow
from app.core.exceptions import NotFoundError, ValidationDomainError
from app.core.rbac import AuthContext
from app.modules.audit.models import AuditOutcome
from app.modules.audit.service import AuditService
from app.modules.crm.models import (
    CRMCompany,
    CRMContact,
    CRMLead,
    CRMOpportunity,
    LeadStatus,
    RecordStatus,
)
from app.modules.data_management.csv_security import (
    parse_and_validate_csv,
    render_safe_csv,
    validate_upload_filename,
)
from app.modules.data_management.models import (
    DataExportJob,
    DataImportJob,
    DuplicateStrategy,
    ExportEntityType,
    ImportEntityType,
    ImportJobStatus,
)
from app.modules.data_management.schemas import (
    ExportJobResponse,
    ImportJobResponse,
    ImportPreviewResponse,
    ImportRowError,
)
from app.modules.operations.models import OpsTask, TaskPriority, TaskStatus
from app.modules.workspaces.models import Workspace

MAX_ERRORS_RECORDED = 50


@dataclass
class _EvaluatedImport:
    headers: list[str]
    mapping: dict[str, str]
    total_rows: int
    valid_records: list[dict[str, Any]]
    duplicate_count: int
    errors: list[ImportRowError]
    sample_rows: list[dict[str, Any]]


def _apply_column_mapping(
    row: dict[str, str], mapping: dict[str, str]
) -> dict[str, str]:
    """Translate CSV headers into canonical target fields."""
    if not mapping:
        return {k.lower(): v for k, v in row.items()}
    mapped: dict[str, str] = {}
    for source_col, value in row.items():
        target = mapping.get(source_col, source_col).strip().lower()
        mapped[target] = value
    return mapped


def _is_valid_email(value: str) -> bool:
    return "@" in value and "." in value.split("@", 1)[1] and " " not in value


def _job_to_resp(job: DataImportJob) -> ImportJobResponse:
    return ImportJobResponse(
        id=job.id,
        organization_id=job.organization_id,
        workspace_id=job.workspace_id,
        entity_type=job.entity_type,
        filename=job.filename,
        duplicate_strategy=job.duplicate_strategy,
        status=job.status,
        total_rows=job.total_rows,
        valid_rows=job.valid_rows,
        imported_rows=job.imported_rows,
        skipped_rows=job.skipped_rows,
        error_rows=job.error_rows,
        errors_json=job.errors_json,
        created_by=job.created_by,
        created_at=job.created_at,
        completed_at=job.completed_at,
    )


class DataManagementService:
    """Tenant-isolated CSV import/export engine with strict validation and rollback."""

    @staticmethod
    async def _validate_workspace(
        db: AsyncSession, *, organization_id: str, workspace_id: str | None
    ) -> None:
        if workspace_id is None:
            return
        ws = (
            await db.execute(
                select(Workspace.id).where(
                    Workspace.id == workspace_id,
                    Workspace.organization_id == organization_id,
                )
            )
        ).scalar_one_or_none()
        if ws is None:
            raise NotFoundError("Workspace not found in this organization.")

    @staticmethod
    async def _existing_keys(
        db: AsyncSession, *, organization_id: str, entity_type: ImportEntityType
    ) -> set[str]:
        if entity_type == ImportEntityType.CRM_COMPANIES:
            comp_res = await db.execute(
                select(CRMCompany.name).where(
                    CRMCompany.organization_id == organization_id,
                    CRMCompany.status == RecordStatus.ACTIVE.value,
                )
            )
            return {name.lower() for name in comp_res.scalars().all() if name}
        if entity_type == ImportEntityType.CRM_CONTACTS:
            ct_res = await db.execute(
                select(CRMContact.email).where(
                    CRMContact.organization_id == organization_id,
                    CRMContact.status == RecordStatus.ACTIVE.value,
                    CRMContact.email.is_not(None),
                )
            )
            return {email.lower() for email in ct_res.scalars().all() if email}
        if entity_type == ImportEntityType.CRM_LEADS:
            lead_res = await db.execute(
                select(CRMLead.email).where(
                    CRMLead.organization_id == organization_id,
                    CRMLead.email.is_not(None),
                )
            )
            return {email.lower() for email in lead_res.scalars().all() if email}
        return set()

    @classmethod
    async def _evaluate_rows(
        cls,
        db: AsyncSession,
        *,
        organization_id: str,
        entity_type: ImportEntityType,
        raw_bytes: bytes,
        column_mapping: dict[str, str],
        duplicate_strategy: DuplicateStrategy,
    ) -> _EvaluatedImport:
        headers, raw_rows = parse_and_validate_csv(raw_bytes)
        existing_keys = await cls._existing_keys(
            db, organization_id=organization_id, entity_type=entity_type
        )
        seen_in_file: set[str] = set()
        valid_records: list[dict[str, Any]] = []
        errors: list[ImportRowError] = []
        duplicate_count = 0
        sample_rows: list[dict[str, Any]] = []

        for idx, raw_row in enumerate(raw_rows, start=1):
            mapped = _apply_column_mapping(raw_row, column_mapping)
            if len(sample_rows) < 5:
                sample_rows.append(mapped)

            row_errors: list[ImportRowError] = []
            dedup_key: str | None = None

            if entity_type == ImportEntityType.CRM_COMPANIES:
                name = mapped.get("name", "").strip()
                if len(name) < 2:
                    row_errors.append(
                        ImportRowError(row_number=idx, field="name", message="Company name must be at least 2 characters.")
                    )
                else:
                    dedup_key = name.lower()
                record: dict[str, Any] = {
                    "name": name,
                    "domain": mapped.get("domain", "").strip().lower() or None,
                    "industry": mapped.get("industry", "").strip() or None,
                    "website": mapped.get("website", "").strip() or None,
                    "size": mapped.get("size", "").strip() or None,
                    "notes": mapped.get("notes", "").strip(),
                }
            elif entity_type == ImportEntityType.CRM_CONTACTS:
                first_name = mapped.get("first_name", "").strip()
                last_name = mapped.get("last_name", "").strip()
                email = mapped.get("email", "").strip().lower() or None
                if not first_name:
                    row_errors.append(
                        ImportRowError(row_number=idx, field="first_name", message="first_name is required.")
                    )
                if not last_name:
                    row_errors.append(
                        ImportRowError(row_number=idx, field="last_name", message="last_name is required.")
                    )
                if email:
                    if not _is_valid_email(email):
                        row_errors.append(
                            ImportRowError(row_number=idx, field="email", message="Invalid email format.")
                        )
                    else:
                        dedup_key = email
                record = {
                    "first_name": first_name,
                    "last_name": last_name,
                    "email": email,
                    "phone": mapped.get("phone", "").strip() or None,
                    "title": mapped.get("title", "").strip() or None,
                }
            elif entity_type == ImportEntityType.CRM_LEADS:
                full_name = mapped.get("full_name", "").strip()
                email = mapped.get("email", "").strip().lower() or None
                score_raw = mapped.get("score", "0").strip() or "0"
                if len(full_name) < 2:
                    row_errors.append(
                        ImportRowError(row_number=idx, field="full_name", message="full_name must be at least 2 characters.")
                    )
                if email:
                    if not _is_valid_email(email):
                        row_errors.append(
                            ImportRowError(row_number=idx, field="email", message="Invalid email format.")
                        )
                    else:
                        dedup_key = email
                try:
                    score = int(score_raw)
                    if not 0 <= score <= 100:
                        raise ValueError("out of range")
                except ValueError:
                    row_errors.append(
                        ImportRowError(row_number=idx, field="score", message="score must be an integer between 0 and 100.")
                    )
                    score = 0
                record = {
                    "full_name": full_name,
                    "email": email,
                    "phone": mapped.get("phone", "").strip() or None,
                    "company_name": mapped.get("company_name", "").strip() or None,
                    "source": (mapped.get("source", "").strip() or "csv_import").lower(),
                    "score": score,
                    "notes": mapped.get("notes", "").strip(),
                }
            else:  # OPS_TASKS
                title = mapped.get("title", "").strip()
                priority = (mapped.get("priority", "").strip() or TaskPriority.MEDIUM.value).upper()
                if len(title) < 2:
                    row_errors.append(
                        ImportRowError(row_number=idx, field="title", message="Task title must be at least 2 characters.")
                    )
                if priority not in {p.value for p in TaskPriority}:
                    row_errors.append(
                        ImportRowError(row_number=idx, field="priority", message=f"Unsupported priority '{priority}'.")
                    )
                record = {
                    "title": title,
                    "description": mapped.get("description", "").strip(),
                    "priority": priority,
                }

            if row_errors:
                errors.extend(row_errors)
                continue

            if dedup_key and (dedup_key in existing_keys or dedup_key in seen_in_file):
                duplicate_count += 1
                if duplicate_strategy == DuplicateStrategy.ERROR:
                    errors.append(
                        ImportRowError(
                            row_number=idx,
                            field="duplicate",
                            message=f"Duplicate record detected for key '{dedup_key}'.",
                        )
                    )
                continue

            if dedup_key:
                seen_in_file.add(dedup_key)
            valid_records.append(record)

        return _EvaluatedImport(
            headers=headers,
            mapping=column_mapping,
            total_rows=len(raw_rows),
            valid_records=valid_records,
            duplicate_count=duplicate_count,
            errors=errors[:MAX_ERRORS_RECORDED],
            sample_rows=sample_rows,
        )

    @classmethod
    async def preview_import(
        cls,
        db: AsyncSession,
        *,
        organization_id: str,
        entity_type: ImportEntityType,
        filename: str | None,
        raw_bytes: bytes,
        column_mapping: dict[str, str],
        duplicate_strategy: DuplicateStrategy,
    ) -> ImportPreviewResponse:
        safe_name = validate_upload_filename(filename)
        evaluated = await cls._evaluate_rows(
            db,
            organization_id=organization_id,
            entity_type=entity_type,
            raw_bytes=raw_bytes,
            column_mapping=column_mapping,
            duplicate_strategy=duplicate_strategy,
        )
        return ImportPreviewResponse(
            entity_type=entity_type.value,
            filename=safe_name,
            detected_headers=evaluated.headers,
            applied_mapping=evaluated.mapping,
            total_rows=evaluated.total_rows,
            valid_rows=len(evaluated.valid_records),
            duplicate_rows=evaluated.duplicate_count,
            error_rows=len(evaluated.errors),
            sample_rows=evaluated.sample_rows,
            errors=evaluated.errors,
        )

    @classmethod
    async def commit_import(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        entity_type: ImportEntityType,
        workspace_id: str | None,
        filename: str | None,
        raw_bytes: bytes,
        column_mapping: dict[str, str],
        duplicate_strategy: DuplicateStrategy,
        transactional: bool,
        execution_mode: str,
    ) -> ImportJobResponse:
        safe_name = validate_upload_filename(filename)
        await cls._validate_workspace(
            db, organization_id=ctx.organization_id, workspace_id=workspace_id
        )
        evaluated = await cls._evaluate_rows(
            db,
            organization_id=ctx.organization_id,
            entity_type=entity_type,
            raw_bytes=raw_bytes,
            column_mapping=column_mapping,
            duplicate_strategy=duplicate_strategy,
        )

        # If transactional mode is on and any validation/duplicate error exists, rollback cleanly (0 rows written)
        if transactional and evaluated.errors:
            job = DataImportJob(
                id=new_uuid(),
                organization_id=ctx.organization_id,
                workspace_id=workspace_id,
                entity_type=entity_type.value,
                filename=safe_name,
                duplicate_strategy=duplicate_strategy.value,
                status=ImportJobStatus.ROLLED_BACK.value,
                total_rows=evaluated.total_rows,
                valid_rows=len(evaluated.valid_records),
                imported_rows=0,
                skipped_rows=evaluated.duplicate_count
                if duplicate_strategy == DuplicateStrategy.SKIP
                else 0,
                error_rows=len(evaluated.errors),
                errors_json=[e.model_dump() for e in evaluated.errors],
                created_by=ctx.user_id,
                completed_at=utcnow(),
            )
            async with AuditService.org_chain_guard(ctx.organization_id):
                db.add(job)
                await db.flush()
                await AuditService.append_event(
                    db,
                    organization_id=ctx.organization_id,
                    workspace_id=workspace_id,
                    actor_user_id=ctx.user_id,
                    actor_email=ctx.email,
                    action="DATA_IMPORT_ROLLED_BACK",
                    resource_type="data_import_job",
                    resource_id=job.id,
                    outcome=AuditOutcome.FAILURE,
                    request_id=ctx.request_id,
                    execution_mode=execution_mode,
                    metadata={
                        "entity_type": entity_type.value,
                        "total_rows": evaluated.total_rows,
                        "error_rows": len(evaluated.errors),
                    },
                )
                await db.commit()
                await db.refresh(job)
            return _job_to_resp(job)

        # Transactional insert of valid records
        objects: list[Any] = []
        for rec in evaluated.valid_records:
            if entity_type == ImportEntityType.CRM_COMPANIES:
                objects.append(
                    CRMCompany(
                        id=new_uuid(),
                        organization_id=ctx.organization_id,
                        workspace_id=workspace_id,
                        name=rec["name"],
                        domain=rec["domain"],
                        industry=rec["industry"],
                        website=rec["website"],
                        size=rec["size"],
                        status=RecordStatus.ACTIVE.value,
                        owner_user_id=ctx.user_id,
                        notes=rec["notes"],
                    )
                )
            elif entity_type == ImportEntityType.CRM_CONTACTS:
                objects.append(
                    CRMContact(
                        id=new_uuid(),
                        organization_id=ctx.organization_id,
                        workspace_id=workspace_id,
                        first_name=rec["first_name"],
                        last_name=rec["last_name"],
                        email=rec["email"],
                        phone=rec["phone"],
                        title=rec["title"],
                        status=RecordStatus.ACTIVE.value,
                        owner_user_id=ctx.user_id,
                    )
                )
            elif entity_type == ImportEntityType.CRM_LEADS:
                objects.append(
                    CRMLead(
                        id=new_uuid(),
                        organization_id=ctx.organization_id,
                        workspace_id=workspace_id,
                        full_name=rec["full_name"],
                        email=rec["email"],
                        phone=rec["phone"],
                        company_name=rec["company_name"],
                        source=rec["source"],
                        status=LeadStatus.NEW.value,
                        score=rec["score"],
                        owner_user_id=ctx.user_id,
                        notes=rec["notes"],
                    )
                )
            else:
                objects.append(
                    OpsTask(
                        id=new_uuid(),
                        organization_id=ctx.organization_id,
                        workspace_id=workspace_id,
                        title=rec["title"],
                        description=rec["description"],
                        status=TaskStatus.TODO.value,
                        priority=rec["priority"],
                        reporter_user_id=ctx.user_id,
                    )
                )

        job = DataImportJob(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            workspace_id=workspace_id,
            entity_type=entity_type.value,
            filename=safe_name,
            duplicate_strategy=duplicate_strategy.value,
            status=ImportJobStatus.COMPLETED.value,
            total_rows=evaluated.total_rows,
            valid_rows=len(evaluated.valid_records),
            imported_rows=len(objects),
            skipped_rows=evaluated.duplicate_count
            if duplicate_strategy == DuplicateStrategy.SKIP
            else 0,
            error_rows=len(evaluated.errors),
            errors_json=[e.model_dump() for e in evaluated.errors],
            created_by=ctx.user_id,
            completed_at=utcnow(),
        )

        async with AuditService.org_chain_guard(ctx.organization_id):
            db.add_all(objects)
            db.add(job)
            await db.flush()
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=workspace_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="DATA_IMPORT_COMPLETED",
                resource_type="data_import_job",
                resource_id=job.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
                metadata={
                    "entity_type": entity_type.value,
                    "imported_rows": job.imported_rows,
                    "skipped_rows": job.skipped_rows,
                    "error_rows": job.error_rows,
                },
            )
            await db.commit()
            await db.refresh(job)

        return _job_to_resp(job)

    @classmethod
    async def export_csv(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        entity_type: ExportEntityType,
        workspace_id: str | None,
        limit: int,
        execution_mode: str,
    ) -> tuple[str, str]:
        if limit < 1 or limit > 5000:
            raise ValidationDomainError("Export limit must be between 1 and 5000 rows.")
        await cls._validate_workspace(
            db, organization_id=ctx.organization_id, workspace_id=workspace_id
        )

        headers: list[str]
        rows_out: list[dict[str, Any]] = []

        if entity_type == ExportEntityType.CRM_COMPANIES:
            headers = ["id", "name", "domain", "industry", "website", "size", "status", "created_at"]
            q_comp = select(CRMCompany).where(CRMCompany.organization_id == ctx.organization_id)
            if workspace_id:
                q_comp = q_comp.where(CRMCompany.workspace_id == workspace_id)
            for c in (
                await db.execute(q_comp.order_by(CRMCompany.created_at.desc()).limit(limit))
            ).scalars():
                rows_out.append(
                    {
                        "id": c.id,
                        "name": c.name,
                        "domain": c.domain or "",
                        "industry": c.industry or "",
                        "website": c.website or "",
                        "size": c.size or "",
                        "status": c.status,
                        "created_at": c.created_at.isoformat(),
                    }
                )
        elif entity_type == ExportEntityType.CRM_CONTACTS:
            headers = ["id", "first_name", "last_name", "email", "phone", "title", "status", "created_at"]
            q_ct = select(CRMContact).where(CRMContact.organization_id == ctx.organization_id)
            if workspace_id:
                q_ct = q_ct.where(CRMContact.workspace_id == workspace_id)
            for ct in (
                await db.execute(q_ct.order_by(CRMContact.created_at.desc()).limit(limit))
            ).scalars():
                rows_out.append(
                    {
                        "id": ct.id,
                        "first_name": ct.first_name,
                        "last_name": ct.last_name,
                        "email": ct.email or "",
                        "phone": ct.phone or "",
                        "title": ct.title or "",
                        "status": ct.status,
                        "created_at": ct.created_at.isoformat(),
                    }
                )
        elif entity_type == ExportEntityType.CRM_LEADS:
            headers = ["id", "full_name", "email", "company_name", "source", "status", "score", "created_at"]
            q_ld = select(CRMLead).where(CRMLead.organization_id == ctx.organization_id)
            if workspace_id:
                q_ld = q_ld.where(CRMLead.workspace_id == workspace_id)
            for ld in (
                await db.execute(q_ld.order_by(CRMLead.created_at.desc()).limit(limit))
            ).scalars():
                rows_out.append(
                    {
                        "id": ld.id,
                        "full_name": ld.full_name,
                        "email": ld.email or "",
                        "company_name": ld.company_name or "",
                        "source": ld.source,
                        "status": ld.status,
                        "score": ld.score,
                        "created_at": ld.created_at.isoformat(),
                    }
                )
        elif entity_type == ExportEntityType.CRM_OPPORTUNITIES:
            headers = ["id", "title", "stage", "status", "amount", "currency", "probability", "expected_close_date"]
            q_opp = select(CRMOpportunity).where(CRMOpportunity.organization_id == ctx.organization_id)
            if workspace_id:
                q_opp = q_opp.where(CRMOpportunity.workspace_id == workspace_id)
            for opp in (
                await db.execute(q_opp.order_by(CRMOpportunity.created_at.desc()).limit(limit))
            ).scalars():
                rows_out.append(
                    {
                        "id": opp.id,
                        "title": opp.title,
                        "stage": opp.stage,
                        "status": opp.status,
                        "amount": f"{Decimal(opp.amount):.2f}",
                        "currency": opp.currency,
                        "probability": opp.probability,
                        "expected_close_date": opp.expected_close_date.isoformat()
                        if opp.expected_close_date
                        else "",
                    }
                )
        else:
            headers = ["id", "title", "status", "priority", "assignee_user_id", "due_at", "created_at"]
            q_task = select(OpsTask).where(OpsTask.organization_id == ctx.organization_id)
            if workspace_id:
                q_task = q_task.where(OpsTask.workspace_id == workspace_id)
            for t in (
                await db.execute(q_task.order_by(OpsTask.created_at.desc()).limit(limit))
            ).scalars():
                rows_out.append(
                    {
                        "id": t.id,
                        "title": t.title,
                        "status": t.status,
                        "priority": t.priority,
                        "assignee_user_id": t.assignee_user_id or "",
                        "due_at": t.due_at.isoformat() if t.due_at else "",
                        "created_at": t.created_at.isoformat(),
                    }
                )

        csv_body = render_safe_csv(headers, rows_out)
        export_job = DataExportJob(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            workspace_id=workspace_id,
            entity_type=entity_type.value,
            row_count=len(rows_out),
            status="COMPLETED",
            created_by=ctx.user_id,
        )
        async with AuditService.org_chain_guard(ctx.organization_id):
            db.add(export_job)
            await db.flush()
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=workspace_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="DATA_EXPORTED",
                resource_type="data_export_job",
                resource_id=export_job.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
                metadata={"entity_type": entity_type.value, "row_count": len(rows_out)},
            )
            await db.commit()

        filename = f"nexora_{entity_type.value}.csv"
        return filename, csv_body

    @staticmethod
    async def list_jobs(
        db: AsyncSession, *, organization_id: str
    ) -> dict[str, list[dict[str, Any]]]:
        imports = list(
            (
                await db.execute(
                    select(DataImportJob)
                    .where(DataImportJob.organization_id == organization_id)
                    .order_by(DataImportJob.created_at.desc())
                    .limit(30)
                )
            )
            .scalars()
            .all()
        )
        exports = list(
            (
                await db.execute(
                    select(DataExportJob)
                    .where(DataExportJob.organization_id == organization_id)
                    .order_by(DataExportJob.created_at.desc())
                    .limit(30)
                )
            )
            .scalars()
            .all()
        )
        return {
            "imports": [_job_to_resp(j).model_dump(mode="json") for j in imports],
            "exports": [
                ExportJobResponse(
                    id=e.id,
                    organization_id=e.organization_id,
                    workspace_id=e.workspace_id,
                    entity_type=e.entity_type,
                    row_count=e.row_count,
                    status=e.status,
                    created_by=e.created_by,
                    created_at=e.created_at,
                ).model_dump(mode="json")
                for e in exports
            ],
        }
