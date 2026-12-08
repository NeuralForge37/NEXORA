"""SQLAlchemy models for Module 15 (Secrets Vault) with metadata/value separation."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from sqlalchemy import DateTime, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin, utcnow


class SecretAccessAction(StrEnum):
    CREATE = "CREATE"
    UPDATE = "UPDATE"
    DELETE = "DELETE"
    DECRYPT_INTERNAL = "DECRYPT_INTERNAL"


class VaultSecret(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Non-sensitive credential metadata (strictly separated from encrypted ciphertext)."""

    __tablename__ = "vault_secrets"
    __table_args__ = (
        UniqueConstraint("organization_id", "name", name="uq_vault_secrets_org_name"),
        Index("ix_vault_secrets_org_provider", "organization_id", "provider"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    masked_preview: Mapped[str] = mapped_column(String(64), nullable=False)
    key_version: Mapped[str] = mapped_column(String(32), nullable=False, default="v1")
    created_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    updated_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class VaultSecretValue(Base):
    """Encrypted AES-256-GCM envelope payload stored separately from metadata."""

    __tablename__ = "vault_secret_values"

    secret_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("vault_secrets.id", ondelete="CASCADE"), primary_key=True
    )
    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    algorithm: Mapped[str] = mapped_column(String(32), nullable=False, default="AES-256-GCM")
    key_version: Mapped[str] = mapped_column(String(32), nullable=False, default="v1")
    encrypted_dek: Mapped[str] = mapped_column(Text, nullable=False)
    dek_nonce: Mapped[str] = mapped_column(String(64), nullable=False)
    ciphertext: Mapped[str] = mapped_column(Text, nullable=False)
    data_nonce: Mapped[str] = mapped_column(String(64), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class SecretAccessLog(Base, UUIDPrimaryKeyMixin):
    """Dedicated access history for vault secret mutations and internal decryptions."""

    __tablename__ = "secret_access_logs"
    __table_args__ = (
        Index("ix_secret_access_logs_org_created", "organization_id", "created_at"),
    )

    secret_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("vault_secrets.id", ondelete="SET NULL"), nullable=True
    )
    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    actor_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    purpose: Mapped[str] = mapped_column(String(160), nullable=False)
    request_id: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
