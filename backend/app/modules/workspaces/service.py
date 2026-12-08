"""Tenant-scoped business logic for Module 4 (Workspace Management)."""

from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import new_uuid
from app.core.exceptions import ConflictError, NotFoundError, ValidationDomainError
from app.core.rbac import AuthContext
from app.modules.audit.models import AuditOutcome
from app.modules.audit.service import AuditService
from app.modules.auth.models import MembershipStatus, OrganizationMembership, User
from app.modules.workspaces.models import (
    Workspace,
    WorkspaceAccessLevel,
    WorkspaceActivity,
    WorkspaceMember,
    WorkspaceStatus,
)
from app.modules.workspaces.schemas import (
    WorkspaceActivityResponse,
    WorkspaceCreateRequest,
    WorkspaceMemberAddRequest,
    WorkspaceMemberResponse,
    WorkspaceResponse,
    WorkspaceUpdateRequest,
)


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.strip().lower()).strip("-")
    if not slug:
        raise ValidationDomainError("Workspace slug cannot be empty.")
    return slug[:100]


def _to_workspace_response(ws: Workspace) -> WorkspaceResponse:
    return WorkspaceResponse(
        id=ws.id,
        organization_id=ws.organization_id,
        name=ws.name,
        slug=ws.slug,
        description=ws.description,
        status=ws.status,
        settings_json=ws.settings_json,
        created_by=ws.created_by,
        created_at=ws.created_at,
        updated_at=ws.updated_at,
    )


class WorkspaceService:
    """Strictly organization-scoped workspace operations."""

    @staticmethod
    async def _get_org_workspace(
        db: AsyncSession, *, organization_id: str, workspace_id: str
    ) -> Workspace:
        ws = (
            await db.execute(
                select(Workspace).where(
                    Workspace.id == workspace_id,
                    Workspace.organization_id == organization_id,
                )
            )
        ).scalar_one_or_none()
        if ws is None:
            raise NotFoundError("Workspace not found.")
        return ws

    @staticmethod
    async def list_workspaces(db: AsyncSession, *, organization_id: str) -> list[WorkspaceResponse]:
        stmt = (
            select(Workspace)
            .where(Workspace.organization_id == organization_id)
            .order_by(Workspace.created_at.asc())
        )
        rows = list((await db.execute(stmt)).scalars().all())
        return [_to_workspace_response(ws) for ws in rows]

    @classmethod
    async def get_workspace(
        cls, db: AsyncSession, *, organization_id: str, workspace_id: str
    ) -> WorkspaceResponse:
        ws = await cls._get_org_workspace(
            db, organization_id=organization_id, workspace_id=workspace_id
        )
        return _to_workspace_response(ws)

    @staticmethod
    async def create_workspace(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        payload: WorkspaceCreateRequest,
        execution_mode: str,
    ) -> WorkspaceResponse:
        slug = _slugify(payload.slug or payload.name)
        existing = (
            await db.execute(
                select(Workspace.id).where(
                    Workspace.organization_id == ctx.organization_id,
                    Workspace.slug == slug,
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            raise ConflictError(f"A workspace with slug '{slug}' already exists in this organization.")

        ws = Workspace(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            name=payload.name.strip(),
            slug=slug,
            description=payload.description.strip(),
            status=WorkspaceStatus.ACTIVE.value,
            settings_json=payload.settings_json or {"default_execution_mode": execution_mode},
            created_by=ctx.user_id,
        )
        creator_member = WorkspaceMember(
            id=new_uuid(),
            workspace_id=ws.id,
            organization_id=ctx.organization_id,
            user_id=ctx.user_id,
            access_level=WorkspaceAccessLevel.ADMIN.value,
        )
        activity = WorkspaceActivity(
            id=new_uuid(),
            workspace_id=ws.id,
            organization_id=ctx.organization_id,
            actor_user_id=ctx.user_id,
            action="WORKSPACE_CREATED",
            summary=f"Workspace '{ws.name}' created.",
            metadata_json={"slug": ws.slug},
        )

        async with AuditService.org_chain_guard(ctx.organization_id):
            db.add(ws)
            await db.flush()
            db.add_all([creator_member, activity])
            await db.flush()
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=ws.id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="WORKSPACE_CREATED",
                resource_type="workspace",
                resource_id=ws.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
                metadata={"slug": ws.slug, "name": ws.name},
            )
            await db.commit()
            await db.refresh(ws)

        return _to_workspace_response(ws)

    @classmethod
    async def update_workspace(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        workspace_id: str,
        payload: WorkspaceUpdateRequest,
        execution_mode: str,
    ) -> WorkspaceResponse:
        ws = await cls._get_org_workspace(
            db, organization_id=ctx.organization_id, workspace_id=workspace_id
        )
        changed_fields: list[str] = []
        if payload.name is not None:
            ws.name = payload.name.strip()
            changed_fields.append("name")
        if payload.description is not None:
            ws.description = payload.description.strip()
            changed_fields.append("description")
        if payload.status is not None:
            ws.status = payload.status.value
            changed_fields.append("status")
        if payload.settings_json is not None:
            ws.settings_json = payload.settings_json
            changed_fields.append("settings_json")

        activity = WorkspaceActivity(
            id=new_uuid(),
            workspace_id=ws.id,
            organization_id=ctx.organization_id,
            actor_user_id=ctx.user_id,
            action="WORKSPACE_UPDATED",
            summary=f"Workspace updated ({', '.join(changed_fields) or 'no-op'}).",
            metadata_json={"changed_fields": changed_fields, "status": ws.status},
        )

        async with AuditService.org_chain_guard(ctx.organization_id):
            db.add(activity)
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=ws.id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="WORKSPACE_UPDATED",
                resource_type="workspace",
                resource_id=ws.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
                metadata={"changed_fields": changed_fields, "status": ws.status},
            )
            await db.commit()
            await db.refresh(ws)

        return _to_workspace_response(ws)

    @classmethod
    async def list_members(
        cls, db: AsyncSession, *, organization_id: str, workspace_id: str
    ) -> list[WorkspaceMemberResponse]:
        await cls._get_org_workspace(
            db, organization_id=organization_id, workspace_id=workspace_id
        )
        stmt = (
            select(WorkspaceMember, User)
            .join(User, User.id == WorkspaceMember.user_id)
            .where(
                WorkspaceMember.workspace_id == workspace_id,
                WorkspaceMember.organization_id == organization_id,
            )
            .order_by(WorkspaceMember.created_at.asc())
        )
        rows = list((await db.execute(stmt)).all())
        return [
            WorkspaceMemberResponse(
                id=member.id,
                workspace_id=member.workspace_id,
                user_id=user.id,
                email=user.email,
                full_name=user.full_name,
                access_level=member.access_level,
                created_at=member.created_at,
            )
            for member, user in rows
        ]

    @classmethod
    async def add_member(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        workspace_id: str,
        payload: WorkspaceMemberAddRequest,
        execution_mode: str,
    ) -> WorkspaceMemberResponse:
        ws = await cls._get_org_workspace(
            db, organization_id=ctx.organization_id, workspace_id=workspace_id
        )
        # Enforce tenant boundary: target user MUST hold an active membership in this organization
        org_mem = (
            await db.execute(
                select(OrganizationMembership, User)
                .join(User, User.id == OrganizationMembership.user_id)
                .where(
                    OrganizationMembership.organization_id == ctx.organization_id,
                    OrganizationMembership.user_id == payload.user_id,
                    OrganizationMembership.status == MembershipStatus.ACTIVE.value,
                )
            )
        ).first()
        if org_mem is None:
            raise NotFoundError("Target user is not an active member of this organization.")
        _, target_user = org_mem

        existing = (
            await db.execute(
                select(WorkspaceMember).where(
                    WorkspaceMember.workspace_id == ws.id,
                    WorkspaceMember.user_id == target_user.id,
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            existing.access_level = payload.access_level.value
            member = existing
            action_name = "WORKSPACE_MEMBER_UPDATED"
        else:
            member = WorkspaceMember(
                id=new_uuid(),
                workspace_id=ws.id,
                organization_id=ctx.organization_id,
                user_id=target_user.id,
                access_level=payload.access_level.value,
            )
            db.add(member)
            action_name = "WORKSPACE_MEMBER_ADDED"

        activity = WorkspaceActivity(
            id=new_uuid(),
            workspace_id=ws.id,
            organization_id=ctx.organization_id,
            actor_user_id=ctx.user_id,
            action=action_name,
            summary=f"Member '{target_user.email}' set to {payload.access_level.value}.",
            metadata_json={"target_user_id": target_user.id, "access_level": payload.access_level.value},
        )

        async with AuditService.org_chain_guard(ctx.organization_id):
            db.add(activity)
            await db.flush()
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=ws.id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action=action_name,
                resource_type="workspace_member",
                resource_id=member.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
                metadata={"target_user_id": target_user.id, "access_level": payload.access_level.value},
            )
            await db.commit()
            await db.refresh(member)

        return WorkspaceMemberResponse(
            id=member.id,
            workspace_id=member.workspace_id,
            user_id=target_user.id,
            email=target_user.email,
            full_name=target_user.full_name,
            access_level=member.access_level,
            created_at=member.created_at,
        )

    @classmethod
    async def remove_member(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        workspace_id: str,
        target_user_id: str,
        execution_mode: str,
    ) -> dict[str, bool]:
        ws = await cls._get_org_workspace(
            db, organization_id=ctx.organization_id, workspace_id=workspace_id
        )
        member = (
            await db.execute(
                select(WorkspaceMember).where(
                    WorkspaceMember.workspace_id == ws.id,
                    WorkspaceMember.organization_id == ctx.organization_id,
                    WorkspaceMember.user_id == target_user_id,
                )
            )
        ).scalar_one_or_none()
        if member is None:
            raise NotFoundError("Workspace member not found.")

        activity = WorkspaceActivity(
            id=new_uuid(),
            workspace_id=ws.id,
            organization_id=ctx.organization_id,
            actor_user_id=ctx.user_id,
            action="WORKSPACE_MEMBER_REMOVED",
            summary=f"Removed user {target_user_id} from workspace.",
            metadata_json={"target_user_id": target_user_id},
        )
        async with AuditService.org_chain_guard(ctx.organization_id):
            await db.delete(member)
            db.add(activity)
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=ws.id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="WORKSPACE_MEMBER_REMOVED",
                resource_type="workspace_member",
                resource_id=target_user_id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
                metadata={"target_user_id": target_user_id},
            )
            await db.commit()
        return {"removed": True}

    @classmethod
    async def list_activities(
        cls, db: AsyncSession, *, organization_id: str, workspace_id: str
    ) -> list[WorkspaceActivityResponse]:
        await cls._get_org_workspace(
            db, organization_id=organization_id, workspace_id=workspace_id
        )
        stmt = (
            select(WorkspaceActivity)
            .where(
                WorkspaceActivity.workspace_id == workspace_id,
                WorkspaceActivity.organization_id == organization_id,
            )
            .order_by(WorkspaceActivity.created_at.desc())
            .limit(50)
        )
        rows = list((await db.execute(stmt)).scalars().all())
        return [
            WorkspaceActivityResponse(
                id=row.id,
                workspace_id=row.workspace_id,
                actor_user_id=row.actor_user_id,
                action=row.action,
                summary=row.summary,
                metadata_json=row.metadata_json,
                created_at=row.created_at,
            )
            for row in rows
        ]
