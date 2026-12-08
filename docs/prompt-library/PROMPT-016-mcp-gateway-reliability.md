# PROMPT-016 — MCP Gateway Reliability, Timeouts, Cancellation & Error Normalization

- **Verification Status:** `VERIFIED` (SQLite + official `mcp==2.3.0` local protocol tests — `test_mcp_security_and_policy.py`)
- **Applies To:** NEXORA Module 9 (`backend/app/modules/mcp_gateway/{transport,service}.py`)

---

## 1. Purpose
Ensure MCP tool executions and discovery handle connection failures, `anyio` `TaskGroup` exception wrapping, timeouts, asyncio cancellations, malformed/error tool responses, and oversized payloads deterministically without hanging workers, leaking secrets, falsely claiming success, or blindly retrying non-idempotent writes.

## 2. Inputs & Variables
- `{{timeout_seconds}}`: per-server execution timeout (1–120s, default 15s)
- `{{mcp_max_response_bytes}}`: hard response cap (default 64 KB)

## 3. Complete Implementation Prompt (Model-Agnostic)
> Inspect the MCP transport session manager and execution history repository first. Wrap all `mcp.client.session.ClientSession` operations in explicit `asyncio.wait_for(..., timeout=server.timeout_seconds)` guards and unwrap `anyio` `BaseExceptionGroup` exceptions cleanly so `TimeoutError`, `MCPProtocolError`, and domain `AppError` never bubble out as opaque 500 `ExceptionGroup` failures. Enforce hard byte-size caps on returned tool content before persistence. Never report `COMPLETED` if `CallToolResult.is_error` is true. Never auto-retry non-idempotent write operations. Record `TIMED_OUT`, `CANCELLED`, `FAILED`, or `DENIED` with redacted arguments, duration in milliseconds, and safe error summaries in `mcp_executions` and `AuditService`. Write deterministic tests for connection failure, timeout, real `asyncio.Task.cancel()`, oversized response, and upstream tool error handling.

## 4. Backup, Rollback & Verification Steps
- **Diagnostics:** Inspect `GET /api/v1/mcp/executions` and `GET /api/v1/mcp/servers` (`health_status`, `last_error_summary`).
- **Rollback:** Lower `timeout_seconds` or disable unhealthy servers (`POST /api/v1/mcp/servers/{id}/disable`).
- **Verification:** Run `pytest tests/test_mcp_security_and_policy.py -k reliability -v`.

## 5. Honest Limitations
- Execution runs synchronously within the bounded API timeout to preserve 8 GB RAM headroom; distributed circuit-breakers and dead-letter queues are planned for Stage 9 (Module 17 — Reliability & DLQ).

## 6. Türkçe Kullanım Rehberi
1. Bir MCP sunucusu yanıt vermezse veya zaman aşımına uğrarsa yürütme `TIMED_OUT`, bağlantı koparsa sunucu `FAILED / UNHEALTHY` olarak işaretlenir.
2. Boyut sınırını (`64 KB`) aşan veya `is_error=true` dönen yanıtlar asla başarılı sayılmaz; **Executions & Approvals** sekmesinden güvenli hata özetiyle izlenir.
3. Yazma etkili araçlar çift işlem riskine karşı otomatik yeniden denenmez.
