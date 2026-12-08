# PROMPT-003 — Business Operations & Controlled Task Workflows

- **Unique ID:** `PROMPT-003`
- **Verification Status:** **Verified (SQLite + Vitest + Vite Build)** *(PostgreSQL 16 runtime verification pending CI execution)*
- **Business Problem Solved:** Operational teams lack structured task workflows, subtask tracking, overdue visibility, controlled assignment permissions, and transparent activity history.
- **Intended Users & Scenarios:** Operations managers, project leads, and team operators executing repeatable internal workflows.
- **Required Technologies & Prerequisites:** FastAPI, SQLAlchemy 2.x, Alembic, existing organization membership/RBAC/audit foundation, React SPA.
- **Required Access & Permissions:** `ops:read`, `ops:write`, `ops:assign`, `ops:manage`.

## Standalone Model-Independent Implementation Prompt (English)

```text
You are implementing a Business Operations Management module (workflows, projects, tasks, subtasks, comments, activity history, and extensible internal notifications) inside an existing multi-tenant platform.

1. INSPECT FIRST: Inspect existing organization membership checks, workspace scoping, RBAC permissions, audit trail service, and UI components before writing code.

2. SCOPE & RULES:
- Implement tenant- and workspace-scoped operational workflows (allowed status transition map), projects, tasks, and parent_task_id subtasks with priorities, UTC due dates, dynamic overdue detection, comments, and activity logs.
- Enforce controlled status transitions via POST /ops/tasks/{id}/transition; reject invalid jumps (such as TODO -> DONE directly) with 409 Conflict.
- Implement POST /ops/tasks/{id}/assign gated by ops:assign, validating the target assignee is an ACTIVE member of the caller's organization (blocking cross-tenant assignment).
- Add an extensible NotificationDispatcher interface recording internal simulation events (delivery_mode="SIMULATION_INTERNAL", external_delivered=False) without falsely claiming external email/Slack delivery.

3. SECURITY & ROLLBACK:
- Strictly filter all queries by organization_id, prevent cross-tenant task/project/user references, and record audit events for creation, updates, transitions, assignment, and comments.
- Do not connect external messaging providers or send live notifications without explicit owner approval and configured credentials.

4. TESTING & DELIVERABLES:
- Deliver backend services/routers, reversible Alembic migration, Operations UI page, and tests covering subtasks, overdue detection, invalid transition 409, cross-tenant assignment rejection, RBAC enforcement, and honest internal notification logging.
```

## Türkçe Kullanım Açıklaması
Şirket içi operasyonel görevleri, alt görevleri, proje gruplamasını ve kontrollü durum geçişlerini uygulamak için kullanılır. Harici bildirim sağlayıcısı kurulmadan e-posta/SMS gönderilmiş gibi davranılmasını engelleyen şeffaf dahili bildirim arayüzünü şart koşar.

## Verified Test Evidence & Known Limitations
- **Verified Evidence:** `backend/tests/test_operations.py` (2 comprehensive suites: workflows/subtasks/overdue/invalid-transition/notifications + RBAC/cross-tenant assignment rejection) and `test_stage3_e2e_integration.py`.
- **Known Limitations:** External email/Slack/WhatsApp notifications are simulated internally (`external_delivered=False`) until Stage 7. Verified locally on SQLite.
