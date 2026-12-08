"""API router for Module 6 (RAG Knowledge System & Workflow 3 Document Intelligence)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ForbiddenError
from app.core.rbac import AuthContext, Permission, get_db, require_permission
from app.core.schemas import build_envelope
from app.modules.rag.schemas import (
    RAGAnswerRequest,
    RAGDocumentIngestRequest,
    RAGDocumentReindexRequest,
    RAGQueryRequest,
)
from app.modules.rag.service import RAGService

router = APIRouter(prefix="/rag", tags=["RAG Knowledge System"])


@router.get("/documents")
async def list_documents(
    request: Request,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.RAG_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
    workspace_id: Annotated[str | None, Query()] = None,
    source_type: Annotated[str | None, Query()] = None,
):
    items = await RAGService.list_documents(
        db,
        organization_id=ctx.organization_id,
        workspace_id=workspace_id,
        source_type=source_type,
    )
    return build_envelope(
        [i.model_dump(mode="json") for i in items],
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/documents", status_code=status.HTTP_201_CREATED)
async def ingest_document(
    request: Request,
    payload: RAGDocumentIngestRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.RAG_WRITE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    doc = await RAGService.ingest_document(
        db,
        ctx=ctx,
        payload=payload,
        settings=request.app.state.settings,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
    return build_envelope(
        doc.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.get("/documents/{document_id}")
async def get_document(
    request: Request,
    document_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.RAG_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    from app.modules.rag.service import _doc_to_resp

    doc = await RAGService.get_document(
        db, organization_id=ctx.organization_id, document_id=document_id
    )
    return build_envelope(
        _doc_to_resp(doc).model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/documents/{document_id}/reindex")
async def reindex_document(
    request: Request,
    document_id: str,
    payload: RAGDocumentReindexRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.RAG_WRITE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    doc = await RAGService.reindex_document(
        db,
        ctx=ctx,
        document_id=document_id,
        payload=payload,
        settings=request.app.state.settings,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
    return build_envelope(
        doc.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.delete("/documents/{document_id}")
async def delete_document(
    request: Request,
    document_id: str,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.RAG_DELETE))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    res = await RAGService.delete_document(
        db,
        ctx=ctx,
        document_id=document_id,
        settings=request.app.state.settings,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
    return build_envelope(
        res,
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/query")
async def query_knowledge(
    request: Request,
    payload: RAGQueryRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.RAG_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    res = await RAGService.query_knowledge(
        db,
        ctx=ctx,
        payload=payload,
        settings=request.app.state.settings,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
    return build_envelope(
        res.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=request.app.state.settings.default_execution_mode,
    )


@router.post("/answer")
async def answer_question(
    request: Request,
    payload: RAGAnswerRequest,
    ctx: Annotated[AuthContext, Depends(require_permission(Permission.RAG_READ))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    if not ctx.has(Permission.AGENTS_RUN):
        raise ForbiddenError("Permission 'agents:run' is required to generate grounded answers.")
    res = await RAGService.answer_question(
        db,
        ctx=ctx,
        payload=payload,
        settings=request.app.state.settings,
        execution_mode=request.app.state.settings.default_execution_mode,
    )
    return build_envelope(
        res.model_dump(mode="json"),
        request_id=ctx.request_id,
        execution_mode=res.execution_mode,
    )
