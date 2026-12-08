"""Tenant-isolated business logic for Module 3 (Business Operations Management)."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import new_uuid, utcnow
from app.core.exceptions import ConflictError, NotFoundError, ValidationDomainError
from app.core.rbac import AuthContext
from app.core.schemas import PaginationMeta
from app.modules.audit.models import AuditOutcome
from app.modules.audit.service import AuditService
from app.modules.auth.models import MembershipStatus, OrganizationMembership
from app.modules.operations.models import (
    DEFAULT_TASK_TRANSITIONS,
    OpsNotificationEvent,
    OpsProject,
    OpsTask,
    OpsTaskActivity,
    OpsTaskComment,
    OpsWorkflow,
    ProjectStatus,
    TaskStatus,
)
from app.modules.operations.notifications import (
    NotificationDispatcher,
    default_notification_dispatcher,
)
from app.modules.operations.schemas import (
    ProjectCreateRequest,
    ProjectResponse,
    ProjectUpdateRequest,
    TaskActivityResponse,
    TaskAssignRequest,
    TaskCommentCreateRequest,
    TaskCommentResponse,
    TaskCreateRequest,
    TaskDetailResponse,
    TaskResponse,
    TaskTransitionRequest,
    TaskUpdateRequest,
    WorkflowCreateRequest,
    WorkflowResponse,
)
from app.modules.workspaces.models import Workspace


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def _compute_overdue(task: OpsTask, now: datetime | None = None) -> bool:
    due = _ensure_utc(task.due_at)
    if due is None:
        return False
    if task.status in (TaskStatus.DONE.value, TaskStatus.CANCELLED.value):
        return False
    ref = now or utcnow()
    return due < ref


def _task_to_resp(
    task: OpsTask, *, transition_map: dict[str, list[str]] | None = None
) -> TaskResponse:
    tmap = transition_map or DEFAULT_TASK_TRANSITIONS
    return TaskResponse(
        id=task.id,
        organization_id=task.organization_id,
        workspace_id=task.workspace_id,
        project_id=task.project_id,
        parent_task_id=task.parent_task_id,
        workflow_id=task.workflow_id,
        related_entity_type=task.related_entity_type,
        related_entity_id=task.related_entity_id,
        title=task.title,
        description=task.description,
        status=task.status,
        priority=task.priority,
        assignee_user_id=task.assignee_user_id,
        reporter_user_id=task.reporter_user_id,
        due_at=task.due_at,
        completed_at=task.completed_at,
        is_overdue=_compute_overdue(task),
        allowed_next_statuses=list(tmap.get(task.status, [])),
        created_at=task.created_at,
        updated_at=task.updated_at,
    )


def _workflow_to_resp(wf: OpsWorkflow) -> WorkflowResponse:
    return WorkflowResponse(
        id=wf.id,
        organization_id=wf.organization_id,
        workspace_id=wf.workspace_id,
        name=wf.name,
        description=wf.description,
        statuses_json=wf.statuses_json,
        transitions_json=wf.transitions_json,
        is_default=wf.is_default,
        created_at=wf.created_at,
    )


def _project_to_resp(proj: OpsProject) -> ProjectResponse:
    return ProjectResponse(
        id=proj.id,
        organization_id=proj.organization_id,
        workspace_id=proj.workspace_id,
        workflow_id=proj.workflow_id,
        name=proj.name,
        description=proj.description,
        status=proj.status,
        owner_user_id=proj.owner_user_id,
        created_at=proj.created_at,
        updated_at=proj.updated_at,
    )


class OperationsService:
    """Tenant-isolated business operations engine."""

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
    async def _validate_org_member(
        db: AsyncSession, *, organization_id: str, user_id: str | None
    ) -> None:
        if user_id is None:
            return
        mem = (
            await db.execute(
                select(OrganizationMembership.id).where(
                    OrganizationMembership.organization_id == organization_id,
                    OrganizationMembership.user_id == user_id,
                    OrganizationMembership.status == MembershipStatus.ACTIVE.value,
                )
            )
        ).scalar_one_or_none()
        if mem is None:
            raise NotFoundError("Target user is not an active member of this organization.")

    @staticmethod
    async def _get_org_workflow(
        db: AsyncSession, *, organization_id: str, workflow_id: str
    ) -> OpsWorkflow:
        wf = (
            await db.execute(
                select(OpsWorkflow).where(
                    OpsWorkflow.id == workflow_id,
                    OpsWorkflow.organization_id == organization_id,
                )
            )
        ).scalar_one_or_none()
        if wf is None:
            raise NotFoundError("Operational workflow not found.")
        return wf

    @staticmethod
    async def _get_org_project(
        db: AsyncSession, *, organization_id: str, project_id: str
    ) -> OpsProject:
        proj = (
            await db.execute(
                select(OpsProject).where(
                    OpsProject.id == project_id,
                    OpsProject.organization_id == organization_id,
                )
            )
        ).scalar_one_or_none()
        if proj is None:
            raise NotFoundError("Project not found.")
        return proj

    @staticmethod
    async def _get_org_task(db: AsyncSession, *, organization_id: str, task_id: str) -> OpsTask:
        task = (
            await db.execute(
                select(OpsTask).where(
                    OpsTask.id == task_id,
                    OpsTask.organization_id == organization_id,
                )
            )
        ).scalar_one_or_none()
        if task is None:
            raise NotFoundError("Task not found.")
        return task

    # ---------------- WORKFLOWS ----------------

    @staticmethod
    async def list_workflows(
        db: AsyncSession, *, organization_id: str, workspace_id: str | None = None
    ) -> list[WorkflowResponse]:
        filters = [OpsWorkflow.organization_id == organization_id]
        if workspace_id:
            filters.append(OpsWorkflow.workspace_id == workspace_id)
        rows = list(
            (
                await db.execute(
                    select(OpsWorkflow).where(*filters).order_by(OpsWorkflow.created_at.desc())
                )
            )
            .scalars()
            .all()
        )
        return [_workflow_to_resp(wf) for wf in rows]

    @classmethod
    async def create_workflow(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        payload: WorkflowCreateRequest,
        execution_mode: str,
    ) -> WorkflowResponse:
        await cls._validate_workspace(
            db, organization_id=ctx.organization_id, workspace_id=payload.workspace_id
        )
        valid_statuses = {s.value for s in TaskStatus}
        statuses = payload.statuses_json or [s.value for s in TaskStatus]
        transitions = payload.transitions_json or DEFAULT_TASK_TRANSITIONS
        for st in statuses:
            if st not in valid_statuses:
                raise ValidationDomainError(f"Unsupported task status '{st}' in workflow.")
        for src, targets in transitions.items():
            if src not in valid_statuses or any(t not in valid_statuses for t in targets):
                raise ValidationDomainError("Workflow transitions contain unsupported status.")

        wf = OpsWorkflow(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            workspace_id=payload.workspace_id,
            name=payload.name.strip(),
            description=payload.description.strip(),
            statuses_json=statuses,
            transitions_json=transitions,
            is_default=payload.is_default,
            created_by=ctx.user_id,
        )
        async with AuditService.org_chain_guard(ctx.organization_id):
            db.add(wf)
            await db.flush()
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=wf.workspace_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="OPS_WORKFLOW_CREATED",
                resource_type="ops_workflow",
                resource_id=wf.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
                metadata={"name": wf.name},
            )
            await db.commit()
            await db.refresh(wf)
        return _workflow_to_resp(wf)

    # ---------------- PROJECTS ----------------

    @staticmethod
    async def list_projects(
        db: AsyncSession, *, organization_id: str, workspace_id: str | None = None
    ) -> list[ProjectResponse]:
        filters = [OpsProject.organization_id == organization_id]
        if workspace_id:
            filters.append(OpsProject.workspace_id == workspace_id)
        rows = list(
            (
                await db.execute(
                    select(OpsProject).where(*filters).order_by(OpsProject.created_at.desc())
                )
            )
            .scalars()
            .all()
        )
        return [_project_to_resp(p) for p in rows]

    @classmethod
    async def create_project(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        payload: ProjectCreateRequest,
        execution_mode: str,
    ) -> ProjectResponse:
        await cls._validate_workspace(
            db, organization_id=ctx.organization_id, workspace_id=payload.workspace_id
        )
        if payload.workflow_id:
            await cls._get_org_workflow(
                db, organization_id=ctx.organization_id, workflow_id=payload.workflow_id
            )
        owner_id = payload.owner_user_id or ctx.user_id
        await cls._validate_org_member(db, organization_id=ctx.organization_id, user_id=owner_id)

        proj = OpsProject(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            workspace_id=payload.workspace_id,
            workflow_id=payload.workflow_id,
            name=payload.name.strip(),
            description=payload.description.strip(),
            status=ProjectStatus.ACTIVE.value,
            owner_user_id=owner_id,
        )
        async with AuditService.org_chain_guard(ctx.organization_id):
            db.add(proj)
            await db.flush()
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=proj.workspace_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="OPS_PROJECT_CREATED",
                resource_type="ops_project",
                resource_id=proj.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
                metadata={"name": proj.name},
            )
            await db.commit()
            await db.refresh(proj)
        return _project_to_resp(proj)

    @classmethod
    async def update_project(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        project_id: str,
        payload: ProjectUpdateRequest,
        execution_mode: str,
    ) -> ProjectResponse:
        proj = await cls._get_org_project(
            db, organization_id=ctx.organization_id, project_id=project_id
        )
        if payload.owner_user_id is not None:
            await cls._validate_org_member(
                db, organization_id=ctx.organization_id, user_id=payload.owner_user_id
            )
            proj.owner_user_id = payload.owner_user_id
        if payload.name is not None:
            proj.name = payload.name.strip()
        if payload.description is not None:
            proj.description = payload.description.strip()
        if payload.status is not None:
            proj.status = payload.status.value

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=proj.workspace_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="OPS_PROJECT_UPDATED",
                resource_type="ops_project",
                resource_id=proj.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
                metadata={"status": proj.status},
            )
            await db.commit()
            await db.refresh(proj)
        return _project_to_resp(proj)

    # ---------------- TASKS & SUBTASKS ----------------

    @staticmethod
    async def list_tasks(
        db: AsyncSession,
        *,
        organization_id: str,
        workspace_id: str | None = None,
        project_id: str | None = None,
        parent_task_id: str | None = None,
        status: str | None = None,
        priority: str | None = None,
        assignee_user_id: str | None = None,
        overdue_only: bool = False,
        search: str | None = None,
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[TaskResponse], PaginationMeta]:
        filters = [OpsTask.organization_id == organization_id]
        if workspace_id:
            filters.append(OpsTask.workspace_id == workspace_id)
        if project_id:
            filters.append(OpsTask.project_id == project_id)
        if parent_task_id:
            filters.append(OpsTask.parent_task_id == parent_task_id)
        if status:
            filters.append(OpsTask.status == status)
        if priority:
            filters.append(OpsTask.priority == priority)
        if assignee_user_id:
            filters.append(OpsTask.assignee_user_id == assignee_user_id)
        if overdue_only:
            now = utcnow()
            filters.append(OpsTask.due_at.is_not(None))
            filters.append(OpsTask.due_at < now)
            filters.append(OpsTask.status.notin_([TaskStatus.DONE.value, TaskStatus.CANCELLED.value]))
        if search:
            like = f"%{search.strip()}%"
            filters.append(or_(OpsTask.title.ilike(like), OpsTask.description.ilike(like)))

        total = int((await db.execute(select(func.count(OpsTask.id)).where(*filters))).scalar_one())
        rows = list(
            (
                await db.execute(
                    select(OpsTask)
                    .where(*filters)
                    .order_by(OpsTask.created_at.desc())
                    .offset((page - 1) * page_size)
                    .limit(page_size)
                )
            )
            .scalars()
            .all()
        )
        pagination = PaginationMeta(
            page=page,
            page_size=page_size,
            total_items=total,
            total_pages=max(1, (total + page_size - 1) // page_size),
        )
        return [_task_to_resp(t) for t in rows], pagination

    @classmethod
    async def create_task(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        payload: TaskCreateRequest,
        execution_mode: str,
        dispatcher: NotificationDispatcher = default_notification_dispatcher,
    ) -> TaskResponse:
        await cls._validate_workspace(
            db, organization_id=ctx.organization_id, workspace_id=payload.workspace_id
        )
        workflow_id = payload.workflow_id
        if payload.project_id:
            proj = await cls._get_org_project(
                db, organization_id=ctx.organization_id, project_id=payload.project_id
            )
            workflow_id = workflow_id or proj.workflow_id
        if workflow_id:
            await cls._get_org_workflow(
                db, organization_id=ctx.organization_id, workflow_id=workflow_id
            )
        if payload.parent_task_id:
            await cls._get_org_task(
                db, organization_id=ctx.organization_id, task_id=payload.parent_task_id
            )
        if payload.assignee_user_id:
            await cls._validate_org_member(
                db, organization_id=ctx.organization_id, user_id=payload.assignee_user_id
            )

        task = OpsTask(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            workspace_id=payload.workspace_id,
            project_id=payload.project_id,
            parent_task_id=payload.parent_task_id,
            workflow_id=workflow_id,
            related_entity_type=payload.related_entity_type,
            related_entity_id=payload.related_entity_id,
            title=payload.title.strip(),
            description=payload.description.strip(),
            status=TaskStatus.TODO.value,
            priority=payload.priority.value,
            assignee_user_id=payload.assignee_user_id,
            reporter_user_id=ctx.user_id,
            due_at=_ensure_utc(payload.due_at),
        )
        activity = OpsTaskActivity(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            workspace_id=task.workspace_id,
            task_id=task.id,
            actor_user_id=ctx.user_id,
            action="TASK_CREATED",
            to_status=task.status,
            summary=f"Task '{task.title}' created with priority {task.priority}.",
        )

        async with AuditService.org_chain_guard(ctx.organization_id):
            db.add(task)
            await db.flush()
            db.add(activity)
            if task.assignee_user_id:
                await dispatcher.dispatch(
                    db,
                    organization_id=ctx.organization_id,
                    workspace_id=task.workspace_id,
                    task_id=task.id,
                    recipient_user_id=task.assignee_user_id,
                    event_type="TASK_ASSIGNED",
                    message=f"You were assigned task '{task.title}'.",
                )
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=task.workspace_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="OPS_TASK_CREATED",
                resource_type="ops_task",
                resource_id=task.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
                metadata={
                    "priority": task.priority,
                    "assignee_user_id": task.assignee_user_id,
                    "parent_task_id": task.parent_task_id,
                },
            )
            await db.commit()
            await db.refresh(task)
        return _task_to_resp(task)

    @classmethod
    async def get_task_detail(
        cls, db: AsyncSession, *, organization_id: str, task_id: str
    ) -> TaskDetailResponse:
        task = await cls._get_org_task(db, organization_id=organization_id, task_id=task_id)
        tmap = DEFAULT_TASK_TRANSITIONS
        if task.workflow_id:
            wf = await db.get(OpsWorkflow, task.workflow_id)
            if wf and wf.transitions_json:
                tmap = wf.transitions_json

        subtasks = list(
            (
                await db.execute(
                    select(OpsTask)
                    .where(
                        OpsTask.organization_id == organization_id,
                        OpsTask.parent_task_id == task.id,
                    )
                    .order_by(OpsTask.created_at.asc())
                )
            )
            .scalars()
            .all()
        )
        comments = list(
            (
                await db.execute(
                    select(OpsTaskComment)
                    .where(
                        OpsTaskComment.organization_id == organization_id,
                        OpsTaskComment.task_id == task.id,
                    )
                    .order_by(OpsTaskComment.created_at.asc())
                )
            )
            .scalars()
            .all()
        )
        activities = list(
            (
                await db.execute(
                    select(OpsTaskActivity)
                    .where(
                        OpsTaskActivity.organization_id == organization_id,
                        OpsTaskActivity.task_id == task.id,
                    )
                    .order_by(OpsTaskActivity.created_at.desc())
                )
            )
            .scalars()
            .all()
        )

        base = _task_to_resp(task, transition_map=tmap)
        return TaskDetailResponse(
            **base.model_dump(),
            subtasks=[_task_to_resp(st) for st in subtasks],
            comments=[
                TaskCommentResponse(
                    id=c.id,
                    task_id=c.task_id,
                    author_user_id=c.author_user_id,
                    body=c.body,
                    created_at=c.created_at,
                )
                for c in comments
            ],
            activities=[
                TaskActivityResponse(
                    id=a.id,
                    task_id=a.task_id,
                    actor_user_id=a.actor_user_id,
                    action=a.action,
                    from_status=a.from_status,
                    to_status=a.to_status,
                    summary=a.summary,
                    created_at=a.created_at,
                )
                for a in activities
            ],
        )

    @classmethod
    async def update_task(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        task_id: str,
        payload: TaskUpdateRequest,
        execution_mode: str,
    ) -> TaskResponse:
        task = await cls._get_org_task(db, organization_id=ctx.organization_id, task_id=task_id)
        if payload.project_id is not None:
            await cls._get_org_project(
                db, organization_id=ctx.organization_id, project_id=payload.project_id
            )
            task.project_id = payload.project_id
        if payload.title is not None:
            task.title = payload.title.strip()
        if payload.description is not None:
            task.description = payload.description.strip()
        if payload.priority is not None:
            task.priority = payload.priority.value
        if payload.due_at is not None:
            task.due_at = _ensure_utc(payload.due_at)

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=task.workspace_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="OPS_TASK_UPDATED",
                resource_type="ops_task",
                resource_id=task.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
                metadata={"priority": task.priority},
            )
            await db.commit()
            await db.refresh(task)
        return _task_to_resp(task)

    @classmethod
    async def transition_task(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        task_id: str,
        payload: TaskTransitionRequest,
        execution_mode: str,
        dispatcher: NotificationDispatcher = default_notification_dispatcher,
    ) -> TaskResponse:
        task = await cls._get_org_task(db, organization_id=ctx.organization_id, task_id=task_id)
        tmap = DEFAULT_TASK_TRANSITIONS
        if task.workflow_id:
            wf = await db.get(OpsWorkflow, task.workflow_id)
            if wf and wf.transitions_json:
                tmap = wf.transitions_json

        allowed = tmap.get(task.status, [])
        if payload.to_status.value not in allowed:
            raise ConflictError(
                f"Invalid task transition from '{task.status}' to '{payload.to_status.value}'."
            )

        old_status = task.status
        task.status = payload.to_status.value
        if payload.to_status == TaskStatus.DONE:
            task.completed_at = utcnow()
        elif old_status == TaskStatus.DONE.value:
            task.completed_at = None

        activity = OpsTaskActivity(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            workspace_id=task.workspace_id,
            task_id=task.id,
            actor_user_id=ctx.user_id,
            action="TASK_STATUS_CHANGED",
            from_status=old_status,
            to_status=task.status,
            summary=payload.note.strip() or f"Status moved {old_status} -> {task.status}.",
        )

        async with AuditService.org_chain_guard(ctx.organization_id):
            db.add(activity)
            if task.assignee_user_id:
                await dispatcher.dispatch(
                    db,
                    organization_id=ctx.organization_id,
                    workspace_id=task.workspace_id,
                    task_id=task.id,
                    recipient_user_id=task.assignee_user_id,
                    event_type="TASK_STATUS_CHANGED",
                    message=f"Task '{task.title}' moved from {old_status} to {task.status}.",
                    metadata={"from_status": old_status, "to_status": task.status},
                )
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=task.workspace_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="OPS_TASK_TRANSITIONED",
                resource_type="ops_task",
                resource_id=task.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
                metadata={"from_status": old_status, "to_status": task.status},
            )
            await db.commit()
            await db.refresh(task)
        return _task_to_resp(task, transition_map=tmap)

    @classmethod
    async def assign_task(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        task_id: str,
        payload: TaskAssignRequest,
        execution_mode: str,
        dispatcher: NotificationDispatcher = default_notification_dispatcher,
    ) -> TaskResponse:
        task = await cls._get_org_task(db, organization_id=ctx.organization_id, task_id=task_id)
        await cls._validate_org_member(
            db, organization_id=ctx.organization_id, user_id=payload.assignee_user_id
        )
        old_assignee = task.assignee_user_id
        task.assignee_user_id = payload.assignee_user_id

        activity = OpsTaskActivity(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            workspace_id=task.workspace_id,
            task_id=task.id,
            actor_user_id=ctx.user_id,
            action="TASK_ASSIGNED",
            summary=f"Assignee changed from {old_assignee or 'unassigned'} to {payload.assignee_user_id or 'unassigned'}.",
        )
        async with AuditService.org_chain_guard(ctx.organization_id):
            db.add(activity)
            if payload.assignee_user_id:
                await dispatcher.dispatch(
                    db,
                    organization_id=ctx.organization_id,
                    workspace_id=task.workspace_id,
                    task_id=task.id,
                    recipient_user_id=payload.assignee_user_id,
                    event_type="TASK_ASSIGNED",
                    message=f"Task '{task.title}' was assigned to you.",
                )
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=task.workspace_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="OPS_TASK_ASSIGNED",
                resource_type="ops_task",
                resource_id=task.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
                metadata={
                    "old_assignee_user_id": old_assignee,
                    "new_assignee_user_id": payload.assignee_user_id,
                },
            )
            await db.commit()
            await db.refresh(task)
        return _task_to_resp(task)

    @classmethod
    async def add_comment(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        task_id: str,
        payload: TaskCommentCreateRequest,
        execution_mode: str,
    ) -> TaskCommentResponse:
        task = await cls._get_org_task(db, organization_id=ctx.organization_id, task_id=task_id)
        comment = OpsTaskComment(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            task_id=task.id,
            author_user_id=ctx.user_id,
            body=payload.body.strip(),
        )
        activity = OpsTaskActivity(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            workspace_id=task.workspace_id,
            task_id=task.id,
            actor_user_id=ctx.user_id,
            action="TASK_COMMENTED",
            summary="Added a comment to task.",
        )
        async with AuditService.org_chain_guard(ctx.organization_id):
            db.add_all([comment, activity])
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=task.workspace_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="OPS_TASK_COMMENTED",
                resource_type="ops_task",
                resource_id=task.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
            )
            await db.commit()
            await db.refresh(comment)
        return TaskCommentResponse(
            id=comment.id,
            task_id=comment.task_id,
            author_user_id=comment.author_user_id,
            body=comment.body,
            created_at=comment.created_at,
        )

    @classmethod
    async def list_task_notifications(
        cls, db: AsyncSession, *, organization_id: str, task_id: str
    ) -> list[dict[str, object]]:
        await cls._get_org_task(db, organization_id=organization_id, task_id=task_id)
        rows = list(
            (
                await db.execute(
                    select(OpsNotificationEvent)
                    .where(
                        OpsNotificationEvent.organization_id == organization_id,
                        OpsNotificationEvent.task_id == task_id,
                    )
                    .order_by(OpsNotificationEvent.created_at.desc())
                )
            )
            .scalars()
            .all()
        )
        return [
            {
                "id": r.id,
                "task_id": r.task_id,
                "recipient_user_id": r.recipient_user_id,
                "event_type": r.event_type,
                "message": r.message,
                "delivery_mode": r.delivery_mode,
                "external_delivered": r.external_delivered,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
