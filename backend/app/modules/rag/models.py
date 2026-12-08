"""SQLAlchemy 2.x models for Module 6 (RAG Knowledge System)."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin, utcnow


class DocumentStatus(StrEnum):
    INDEXED = "INDEXED"
    FAILED = "FAILED"
    DELETED = "DELETED"


class RAGDocument(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Organization- and workspace-scoped knowledge document."""

    __tablename__ = "rag_documents"
    __table_args__ = (
        Index("ix_rag_documents_org_ws_status", "organization_id", "workspace_id", "status"),
        Index("ix_rag_documents_org_sha", "organization_id", "content_sha256"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    source_type: Mapped[str] = mapped_column(String(48), nullable=False, default="text")
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=DocumentStatus.INDEXED.value
    )
    chunk_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    embedding_provider: Mapped[str] = mapped_column(
        String(48), nullable=False, default="deterministic_test"
    )
    embedding_dimensions: Mapped[int] = mapped_column(Integer, nullable=False, default=64)
    created_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class RAGDocumentChunk(Base, UUIDPrimaryKeyMixin):
    """Indexed document chunk with vector payload isolated by organization & workspace."""

    __tablename__ = "rag_document_chunks"
    __table_args__ = (
        Index("ix_rag_chunks_org_ws", "organization_id", "workspace_id"),
        Index("ix_rag_chunks_doc_idx", "document_id", "chunk_index"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True
    )
    document_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("rag_documents.id", ondelete="CASCADE"), nullable=False
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    char_count: Mapped[int] = mapped_column(Integer, nullable=False)
    token_estimate: Mapped[int] = mapped_column(Integer, nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    embedding_json: Mapped[list[float]] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class RAGQueryLog(Base, UUIDPrimaryKeyMixin):
    """Audit-oriented retrieval trace recording matched chunk IDs and top score."""

    __tablename__ = "rag_query_logs"
    __table_args__ = (Index("ix_rag_query_logs_org_created", "organization_id", "created_at"),)

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    workspace_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    actor_user_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    request_id: Mapped[str] = mapped_column(String(64), nullable=False)
    query_text: Mapped[str] = mapped_column(String(500), nullable=False)
    top_k: Mapped[int] = mapped_column(Integer, nullable=False)
    returned_chunk_ids_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    top_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
