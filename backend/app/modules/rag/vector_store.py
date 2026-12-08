"""Vector store interface: SQLiteVectorStore (local dev) and PgVectorStore (PostgreSQL adapter)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Protocol

from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.rag.models import DocumentStatus, RAGDocument, RAGDocumentChunk


@dataclass(frozen=True)
class RetrievedChunk:
    chunk_id: str
    document_id: str
    document_title: str
    source_type: str
    workspace_id: str | None
    chunk_index: int
    content: str
    score: float
    metadata_json: dict[str, Any]


def cosine_similarity(a: list[float], b: list[float]) -> float:
    """Compute cosine similarity between two numeric vectors."""
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return round(dot / (norm_a * norm_b), 6)


class VectorStore(Protocol):
    """Protocol for organization- and workspace-isolated vector storage & search."""

    backend_name: str

    async def delete_document_chunks(
        self, db: AsyncSession, *, organization_id: str, document_id: str
    ) -> int: ...

    async def search(
        self,
        db: AsyncSession,
        *,
        organization_id: str,
        query_vector: list[float],
        top_k: int = 5,
        workspace_id: str | None = None,
        source_type: str | None = None,
        document_id: str | None = None,
        metadata_filters: dict[str, str] | None = None,
        min_score: float = 0.0,
    ) -> list[RetrievedChunk]: ...


class SQLiteVectorStore:
    """Lightweight SQLite vector store filtering tenant/workspace in SQL before cosine ranking."""

    backend_name = "sqlite_vector_store"

    async def delete_document_chunks(
        self, db: AsyncSession, *, organization_id: str, document_id: str
    ) -> int:
        res = await db.execute(
            delete(RAGDocumentChunk).where(
                RAGDocumentChunk.organization_id == organization_id,
                RAGDocumentChunk.document_id == document_id,
            )
        )
        return int(getattr(res, "rowcount", 0) or 0)

    async def search(
        self,
        db: AsyncSession,
        *,
        organization_id: str,
        query_vector: list[float],
        top_k: int = 5,
        workspace_id: str | None = None,
        source_type: str | None = None,
        document_id: str | None = None,
        metadata_filters: dict[str, str] | None = None,
        min_score: float = 0.0,
    ) -> list[RetrievedChunk]:
        stmt = (
            select(RAGDocumentChunk, RAGDocument.title, RAGDocument.source_type)
            .join(RAGDocument, RAGDocument.id == RAGDocumentChunk.document_id)
            .where(
                RAGDocumentChunk.organization_id == organization_id,
                RAGDocument.organization_id == organization_id,
                RAGDocument.status == DocumentStatus.INDEXED.value,
            )
        )
        if workspace_id is not None:
            stmt = stmt.where(RAGDocumentChunk.workspace_id == workspace_id)
        if source_type is not None:
            stmt = stmt.where(RAGDocument.source_type == source_type)
        if document_id is not None:
            stmt = stmt.where(RAGDocumentChunk.document_id == document_id)

        rows = (await db.execute(stmt)).all()
        scored: list[RetrievedChunk] = []
        for chunk, doc_title, doc_source in rows:
            if metadata_filters:
                chunk_meta = chunk.metadata_json or {}
                if not all(str(chunk_meta.get(k)) == str(v) for k, v in metadata_filters.items()):
                    continue
            score = cosine_similarity(query_vector, list(chunk.embedding_json or []))
            if score >= min_score:
                scored.append(
                    RetrievedChunk(
                        chunk_id=chunk.id,
                        document_id=chunk.document_id,
                        document_title=str(doc_title),
                        source_type=str(doc_source),
                        workspace_id=chunk.workspace_id,
                        chunk_index=chunk.chunk_index,
                        content=chunk.content,
                        score=score,
                        metadata_json=dict(chunk.metadata_json or {}),
                    )
                )

        scored.sort(key=lambda item: (-item.score, item.document_id, item.chunk_index))
        return scored[:top_k]


class PgVectorStore:
    """PostgreSQL + pgvector adapter using native cosine distance (`<=>`).

    NOTE: Prepared for PostgreSQL 16 + pgvector production/CI environments.
    NOT runtime-tested locally when running on SQLite dev fallback.
    """

    backend_name = "pgvector_store"

    async def delete_document_chunks(
        self, db: AsyncSession, *, organization_id: str, document_id: str
    ) -> int:
        res = await db.execute(
            delete(RAGDocumentChunk).where(
                RAGDocumentChunk.organization_id == organization_id,
                RAGDocumentChunk.document_id == document_id,
            )
        )
        return int(getattr(res, "rowcount", 0) or 0)

    async def search(
        self,
        db: AsyncSession,
        *,
        organization_id: str,
        query_vector: list[float],
        top_k: int = 5,
        workspace_id: str | None = None,
        source_type: str | None = None,
        document_id: str | None = None,
        metadata_filters: dict[str, str] | None = None,
        min_score: float = 0.0,
    ) -> list[RetrievedChunk]:
        dialect = db.bind.dialect.name if db.bind is not None else "sqlite"
        if dialect != "postgresql":
            return await SQLiteVectorStore().search(
                db,
                organization_id=organization_id,
                query_vector=query_vector,
                top_k=top_k,
                workspace_id=workspace_id,
                source_type=source_type,
                document_id=document_id,
                metadata_filters=metadata_filters,
                min_score=min_score,
            )

        vec_literal = "[" + ",".join(f"{v:.6f}" for v in query_vector) + "]"
        sql = text(
            """
            SELECT c.id, c.document_id, d.title, d.source_type, c.workspace_id,
                   c.chunk_index, c.content, c.metadata_json,
                   1 - ((c.embedding_json::text)::vector <=> (:qvec)::vector) AS score
            FROM rag_document_chunks c
            JOIN rag_documents d ON d.id = c.document_id
            WHERE c.organization_id = :org_id
              AND d.organization_id = :org_id
              AND d.status = 'INDEXED'
              AND (:ws_id IS NULL OR c.workspace_id = :ws_id)
              AND (:src_type IS NULL OR d.source_type = :src_type)
              AND (:doc_id IS NULL OR c.document_id = :doc_id)
            ORDER BY score DESC
            LIMIT :top_k
            """
        )
        rows = (
            await db.execute(
                sql,
                {
                    "qvec": vec_literal,
                    "org_id": organization_id,
                    "ws_id": workspace_id,
                    "src_type": source_type,
                    "doc_id": document_id,
                    "top_k": top_k,
                },
            )
        ).all()
        results: list[RetrievedChunk] = []
        for row in rows:
            score = round(float(row[8]), 6)
            if score < min_score:
                continue
            meta = dict(row[7] or {})
            if metadata_filters and not all(
                str(meta.get(k)) == str(v) for k, v in metadata_filters.items()
            ):
                continue
            results.append(
                RetrievedChunk(
                    chunk_id=str(row[0]),
                    document_id=str(row[1]),
                    document_title=str(row[2]),
                    source_type=str(row[3]),
                    workspace_id=str(row[4]) if row[4] else None,
                    chunk_index=int(row[5]),
                    content=str(row[6]),
                    score=score,
                    metadata_json=meta,
                )
            )
        return results


def resolve_vector_store(database_backend: str) -> VectorStore:
    if database_backend == "postgresql_pgvector":
        return PgVectorStore()
    return SQLiteVectorStore()
