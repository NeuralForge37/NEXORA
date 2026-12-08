"""AES-256-GCM Secrets Vault service with tenant isolation and audit logging."""

from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import new_uuid, utcnow
from app.core.exceptions import ConflictError, NotFoundError, ValidationDomainError
from app.core.rbac import AuthContext
from app.core.security import (
    AES256GCMEnvelopeCipher,
    EncryptedEnvelope,
    mask_secret_value,
)
from app.modules.audit.models import AuditOutcome
from app.modules.audit.service import AuditService
from app.modules.vault.models import (
    SecretAccessAction,
    SecretAccessLog,
    VaultSecret,
    VaultSecretValue,
)
from app.modules.vault.schemas import (
    SecretCreateRequest,
    SecretMetadataResponse,
    SecretUpdateRequest,
)
from app.modules.workspaces.models import Workspace


def _normalize_secret_name(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "_", name.strip()).strip("_")
    if len(cleaned) < 2:
        raise ValidationDomainError("Secret name must contain at least 2 valid characters.")
    return cleaned.upper()


def _to_metadata_response(secret: VaultSecret) -> SecretMetadataResponse:
    return SecretMetadataResponse(
        id=secret.id,
        organization_id=secret.organization_id,
        workspace_id=secret.workspace_id,
        name=secret.name,
        provider=secret.provider,
        description=secret.description,
        masked_preview=secret.masked_preview,
        algorithm=AES256GCMEnvelopeCipher.ALGORITHM,
        key_version=secret.key_version,
        created_by=secret.created_by,
        updated_by=secret.updated_by,
        created_at=secret.created_at,
        updated_at=secret.updated_at,
    )


class VaultService:
    """Manages AES-256-GCM encrypted credentials with strict metadata/value separation."""

    @staticmethod
    async def _validate_workspace_scope(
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
            raise NotFoundError("Target workspace not found in this organization.")

    @staticmethod
    async def list_secrets(db: AsyncSession, *, organization_id: str) -> list[SecretMetadataResponse]:
        stmt = (
            select(VaultSecret)
            .where(VaultSecret.organization_id == organization_id)
            .order_by(VaultSecret.created_at.desc())
        )
        rows = list((await db.execute(stmt)).scalars().all())
        return [_to_metadata_response(row) for row in rows]

    @staticmethod
    async def get_secret_metadata(
        db: AsyncSession, *, organization_id: str, secret_id: str
    ) -> SecretMetadataResponse:
        secret = (
            await db.execute(
                select(VaultSecret).where(
                    VaultSecret.id == secret_id,
                    VaultSecret.organization_id == organization_id,
                )
            )
        ).scalar_one_or_none()
        if secret is None:
            raise NotFoundError("Vault secret not found.")
        return _to_metadata_response(secret)

    @classmethod
    async def create_secret(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        cipher: AES256GCMEnvelopeCipher,
        payload: SecretCreateRequest,
        execution_mode: str,
    ) -> SecretMetadataResponse:
        normalized_name = _normalize_secret_name(payload.name)
        await cls._validate_workspace_scope(
            db, organization_id=ctx.organization_id, workspace_id=payload.workspace_id
        )
        existing = (
            await db.execute(
                select(VaultSecret.id).where(
                    VaultSecret.organization_id == ctx.organization_id,
                    VaultSecret.name == normalized_name,
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            raise ConflictError(f"Secret '{normalized_name}' already exists in this organization.")

        secret_id = new_uuid()
        aad_context = f"{ctx.organization_id}:{secret_id}"
        envelope = cipher.encrypt(payload.secret_value, aad_context=aad_context)
        masked = mask_secret_value(payload.secret_value)

        meta_row = VaultSecret(
            id=secret_id,
            organization_id=ctx.organization_id,
            workspace_id=payload.workspace_id,
            name=normalized_name,
            provider=payload.provider.strip().lower(),
            description=payload.description.strip(),
            masked_preview=masked,
            key_version=envelope.key_version,
            created_by=ctx.user_id,
            updated_by=ctx.user_id,
        )
        value_row = VaultSecretValue(
            secret_id=secret_id,
            organization_id=ctx.organization_id,
            algorithm=envelope.algorithm,
            key_version=envelope.key_version,
            encrypted_dek=envelope.encrypted_dek,
            dek_nonce=envelope.dek_nonce,
            ciphertext=envelope.ciphertext,
            data_nonce=envelope.data_nonce,
        )
        access_log = SecretAccessLog(
            id=new_uuid(),
            secret_id=secret_id,
            organization_id=ctx.organization_id,
            actor_user_id=ctx.user_id,
            action=SecretAccessAction.CREATE.value,
            purpose="vault_create_api",
            request_id=ctx.request_id,
        )

        async with AuditService.org_chain_guard(ctx.organization_id):
            db.add(meta_row)
            await db.flush()
            db.add_all([value_row, access_log])
            await db.flush()
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=payload.workspace_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="VAULT_SECRET_CREATED",
                resource_type="vault_secret",
                resource_id=secret_id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
                metadata={
                    "name": normalized_name,
                    "provider": meta_row.provider,
                    "masked_preview": masked,
                    "algorithm": envelope.algorithm,
                    "key_version": envelope.key_version,
                },
            )
            await db.commit()
            await db.refresh(meta_row)

        return _to_metadata_response(meta_row)

    @classmethod
    async def update_secret(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        cipher: AES256GCMEnvelopeCipher,
        secret_id: str,
        payload: SecretUpdateRequest,
        execution_mode: str,
    ) -> SecretMetadataResponse:
        meta_row = (
            await db.execute(
                select(VaultSecret).where(
                    VaultSecret.id == secret_id,
                    VaultSecret.organization_id == ctx.organization_id,
                )
            )
        ).scalar_one_or_none()
        if meta_row is None:
            raise NotFoundError("Vault secret not found.")

        value_row = (
            await db.execute(
                select(VaultSecretValue).where(
                    VaultSecretValue.secret_id == secret_id,
                    VaultSecretValue.organization_id == ctx.organization_id,
                )
            )
        ).scalar_one_or_none()
        if value_row is None:
            raise NotFoundError("Vault secret encrypted payload not found.")

        if payload.workspace_id is not None:
            await cls._validate_workspace_scope(
                db, organization_id=ctx.organization_id, workspace_id=payload.workspace_id
            )
            meta_row.workspace_id = payload.workspace_id
        if payload.description is not None:
            meta_row.description = payload.description.strip()

        rotated_value = False
        if payload.secret_value is not None:
            aad_context = f"{ctx.organization_id}:{secret_id}"
            envelope = cipher.encrypt(payload.secret_value, aad_context=aad_context)
            meta_row.masked_preview = mask_secret_value(payload.secret_value)
            meta_row.key_version = envelope.key_version
            value_row.algorithm = envelope.algorithm
            value_row.key_version = envelope.key_version
            value_row.encrypted_dek = envelope.encrypted_dek
            value_row.dek_nonce = envelope.dek_nonce
            value_row.ciphertext = envelope.ciphertext
            value_row.data_nonce = envelope.data_nonce
            value_row.updated_at = utcnow()
            rotated_value = True

        meta_row.updated_by = ctx.user_id
        access_log = SecretAccessLog(
            id=new_uuid(),
            secret_id=secret_id,
            organization_id=ctx.organization_id,
            actor_user_id=ctx.user_id,
            action=SecretAccessAction.UPDATE.value,
            purpose="vault_rotate_or_update",
            request_id=ctx.request_id,
        )

        async with AuditService.org_chain_guard(ctx.organization_id):
            db.add(access_log)
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=meta_row.workspace_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="VAULT_SECRET_UPDATED",
                resource_type="vault_secret",
                resource_id=secret_id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
                metadata={
                    "name": meta_row.name,
                    "rotated_secret": rotated_value,
                    "masked_preview": meta_row.masked_preview,
                    "key_version": meta_row.key_version,
                },
            )
            await db.commit()
            await db.refresh(meta_row)

        return _to_metadata_response(meta_row)

    @staticmethod
    async def delete_secret(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        secret_id: str,
        execution_mode: str,
    ) -> dict[str, bool]:
        meta_row = (
            await db.execute(
                select(VaultSecret).where(
                    VaultSecret.id == secret_id,
                    VaultSecret.organization_id == ctx.organization_id,
                )
            )
        ).scalar_one_or_none()
        if meta_row is None:
            raise NotFoundError("Vault secret not found.")

        secret_name = meta_row.name
        workspace_id = meta_row.workspace_id
        access_log = SecretAccessLog(
            id=new_uuid(),
            secret_id=None,
            organization_id=ctx.organization_id,
            actor_user_id=ctx.user_id,
            action=SecretAccessAction.DELETE.value,
            purpose=f"vault_delete:{secret_id}",
            request_id=ctx.request_id,
        )

        async with AuditService.org_chain_guard(ctx.organization_id):
            await db.delete(meta_row)
            db.add(access_log)
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=workspace_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="VAULT_SECRET_DELETED",
                resource_type="vault_secret",
                resource_id=secret_id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
                metadata={"name": secret_name},
            )
            await db.commit()

        return {"deleted": True}

    @staticmethod
    async def decrypt_secret_internal(
        db: AsyncSession,
        *,
        organization_id: str,
        secret_id: str,
        cipher: AES256GCMEnvelopeCipher,
        actor_user_id: str | None,
        purpose: str,
        request_id: str,
        execution_mode: str = "SIMULATION",
    ) -> str:
        """Internal-only decryption for Stage 4+ adapters; NEVER exposed over HTTP GET."""
        row = (
            await db.execute(
                select(VaultSecret, VaultSecretValue)
                .join(VaultSecretValue, VaultSecretValue.secret_id == VaultSecret.id)
                .where(
                    VaultSecret.id == secret_id,
                    VaultSecret.organization_id == organization_id,
                    VaultSecretValue.organization_id == organization_id,
                )
            )
        ).first()
        if row is None:
            raise NotFoundError("Vault secret not found in this organization.")

        meta_row, value_row = row
        envelope = EncryptedEnvelope(
            algorithm=value_row.algorithm,
            key_version=value_row.key_version,
            encrypted_dek=value_row.encrypted_dek,
            dek_nonce=value_row.dek_nonce,
            ciphertext=value_row.ciphertext,
            data_nonce=value_row.data_nonce,
        )
        plaintext = cipher.decrypt(envelope, aad_context=f"{organization_id}:{secret_id}")

        access_log = SecretAccessLog(
            id=new_uuid(),
            secret_id=secret_id,
            organization_id=organization_id,
            actor_user_id=actor_user_id,
            action=SecretAccessAction.DECRYPT_INTERNAL.value,
            purpose=purpose,
            request_id=request_id,
        )
        async with AuditService.org_chain_guard(organization_id):
            db.add(access_log)
            await AuditService.append_event(
                db,
                organization_id=organization_id,
                workspace_id=meta_row.workspace_id,
                actor_user_id=actor_user_id,
                action="VAULT_SECRET_DECRYPTED_INTERNAL",
                resource_type="vault_secret",
                resource_id=secret_id,
                outcome=AuditOutcome.SUCCESS,
                request_id=request_id,
                execution_mode=execution_mode,
                metadata={"name": meta_row.name, "purpose": purpose},
            )
            await db.commit()

        return plaintext
