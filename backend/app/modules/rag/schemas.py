"""Pydantic schemas for Module 6 (RAG Knowledge System & Document Intelligence)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class RAGDocumentIngestRequest(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    content: str = Field(min_length=1)
    workspace_id: str | None = Field(default=None, max_length=36)
    source_type: str = Field(default="text", min_length=2, max_length=48)
    metadata: dict[str, str] = Field(default_factory=dict)
    chunk_size: int = Field(default=600, ge=100, le=4000)
    chunk_overlap: int = Field(default=100, ge=0, le=2000)
    embedding_provider: Literal["deterministic_test", "gemini"] = "deterministic_test"


class RAGDocumentReindexRequest(BaseModel):
    chunk_size: int = Field(default=600, ge=100, le=4000)
    chunk_overlap: int = Field(default=100, ge=0, le=2000)
    embedding_provider: Literal["deterministic_test", "gemini"] = "deterministic_test"


class RAGDocumentResponse(BaseModel):
    id: str
    organization_id: str
    workspace_id: str | None
    title: str
    source_type: str
    content_sha256: str
    metadata: dict[str, Any]
    status: str
    chunk_count: int
    embedding_provider: str
    embedding_dimensions: int
    created_at: datetime
    updated_at: datetime


class RAGQueryRequest(BaseModel):
    query: str = Field(min_length=2, max_length=500)
    workspace_id: str | None = Field(default=None, max_length=36)
    top_k: int = Field(default=5, ge=1, le=20)
    min_score: float = Field(default=0.05, ge=0.0, le=1.0)
    source_type: str | None = Field(default=None, max_length=48)
    document_id: str | None = Field(default=None, max_length=36)
    metadata_filters: dict[str, str] = Field(default_factory=dict)
    embedding_provider: Literal["deterministic_test", "gemini"] = "deterministic_test"


class RAGRetrievedChunkResponse(BaseModel):
    chunk_id: str
    document_id: str
    document_title: str
    source_type: str
    workspace_id: str | None
    chunk_index: int
    score: float
    content: str
    metadata: dict[str, Any]
    prompt_injection_detected: bool


class RAGQueryResponse(BaseModel):
    query: str
    vector_store_backend: str
    embedding_provider: str
    total_matches: int
    prompt_injection_signals_found: bool
    matches: list[RAGRetrievedChunkResponse]


class RAGAnswerRequest(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    workspace_id: str | None = Field(default=None, max_length=36)
    top_k: int = Field(default=4, ge=1, le=10)
    min_score: float = Field(default=0.1, ge=0.0, le=1.0)
    source_type: str | None = Field(default=None, max_length=48)
    metadata_filters: dict[str, str] = Field(default_factory=dict)
    provider: Literal["simulation", "gemini"] = "simulation"
    embedding_provider: Literal["deterministic_test", "gemini"] = "deterministic_test"


class RAGCitation(BaseModel):
    document_id: str
    document_title: str
    chunk_id: str
    chunk_index: int
    score: float
    excerpt: str


class RAGAnswerResponse(BaseModel):
    status: Literal["ANSWERED", "NO_RELEVANT_RESULTS"]
    question: str
    answer: str
    provider: str
    model_name: str
    execution_mode: str
    citations: list[RAGCitation]
    prompt_injection_boundary_triggered: bool
    limitations: list[str]
