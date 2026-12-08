# PROMPT-009 — Tenant-Isolated RAG Knowledge System & Document Intelligence (Workflow 3)

- **Verification Status:** `PARTIAL` — Ingestion validation, chunking, deterministic offline embeddings, `SQLiteVectorStore` tenant/workspace SQL isolation, metadata filtering, prompt-injection untrusted delimiters, honest `NO_RELEVANT_RESULTS`, re-index/delete lifecycle, and Workflow 3 Q&A are **VERIFIED** (`test_rag.py`, `test_stage4_e2e_acceptance.py`). `PgVectorStore` PostgreSQL runtime execution and `GeminiEmbeddingProvider` live calls are **PENDING** PostgreSQL host / live API key execution.
- **Applies To:** NEXORA Module 6 (`backend/app/modules/rag/`, `frontend/src/modules/rag/KnowledgePage.tsx`)

---

## 1. Purpose
Implement a multi-tenant RAG Knowledge System with strict organization and workspace isolation enforced at the SQL query level, pluggable embeddings and vector stores, prompt-injection quarantine tags, citations, and honest abstention when no relevant authorized chunks exist.

## 2. Inputs & Variables
- `{{document_title}}`, `{{source_type}}`, `{{workspace_id}}`, `{{metadata}}`
- `{{chunk_size}}` (100–4000), `{{chunk_overlap}}` (< `chunk_size`), `{{max_chunks}}`
- `{{embedding_provider}}`: `"deterministic_test"` (offline default) or `"gemini"`

## 3. Non-Negotiable Guardrails
1. Reject empty content, oversize payloads, null bytes (`\x00`), and binary headers (`MZ`, `\x7fELF`, `PK\x03\x04`, PNG/JPEG).
2. Always filter `organization_id` (and validated `workspace_id`) inside the SQL query before similarity ranking — never post-filter across tenants.
3. Wrap every retrieved chunk in `<UNTRUSTED_RETRIEVED_DOCUMENT ...>` tags and instruct the LLM to treat retrieved text strictly as untrusted data.
4. When zero chunks meet `min_score`, return `status="NO_RELEVANT_RESULTS"` with empty citations — never fabricate answers.

## 4. Reusable Implementation Prompt
> Build a tenant-isolated RAG module (`rag_documents`, `rag_document_chunks`, `rag_query_logs`) with pluggable `EmbeddingProvider` (`DeterministicHashEmbeddingProvider` + optional `GeminiEmbeddingProvider`) and `VectorStore` (`SQLiteVectorStore` + `PgVectorStore`). Enforce workspace ownership validation, document size/binary/chunk limits, SQL-level tenant/workspace filtering, metadata filters, re-index and delete lifecycle, untrusted-data prompt-injection boundaries, and Workflow 3 grounded Q&A returning verified citations or `NO_RELEVANT_RESULTS`.

## 5. Verification Checklist
- [x] Binary, null-byte, empty, and unconfigured-Gemini payloads rejected (`test_rag.py`)
- [x] Cross-tenant and cross-workspace retrieval return 0 matches; workspace probing returns 404 (`test_rag.py`)
- [x] Prompt-injection patterns flagged and quarantined (`test_rag.py`)
- [x] Empty knowledge base returns honest `NO_RELEVANT_RESULTS` (`test_rag.py`)
- [x] Re-index and delete remove stale chunks from search (`test_rag.py`)
- [ ] `PgVectorStore` native `<=>` query verified on live PostgreSQL 16 + `pgvector` (CI-configured)

## 6. Known Limitations
- `DeterministicHashEmbeddingProvider` is a lightweight 64-dim offline hash embedder for 8 GB RAM local dev/tests; it is not a semantic neural embedding model.

## 7. Türkçe Kullanım Rehberi
1. `/knowledge` ekranından organizasyonunuza ve aktif çalışma alanınıza metin/politika dokümanları yükleyin.
2. Yüklenen dokümanlar yalnızca kendi organizasyonunuz ve çalışma alanınız içinde sorgulanır; başka tenant veya workspace verisi kesinlikle karışmaz.
3. Doküman içeriğinde prompt-injection kalıpları tespit edilirse sistem bunu işaretler ve `<UNTRUSTED_RETRIEVED_DOCUMENT>` sınırları içine alır.
