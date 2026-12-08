import React, { useCallback, useEffect, useState } from "react";
import { useAuth } from "../../app/AuthContext";
import { apiRequest, ApiError } from "../../shared/api/client";
import {
  EmptyState,
  ErrorBanner,
  LoadingState,
  SuccessBanner,
} from "../../shared/components/StatusWidgets";
import type { OpsProject, OpsTask, OpsTaskDetail, OrgMember } from "../../shared/types/api";

export function OperationsPage() {
  const { activeWorkspace, hasPermission } = useAuth();
  const [tasks, setTasks] = useState<OpsTask[]>([]);
  const [projects, setProjects] = useState<OpsProject[]>([]);
  const [members, setMembers] = useState<OrgMember[]>([]);
  const [selectedTask, setSelectedTask] = useState<OpsTaskDetail | null>(null);
  const [statusFilter, setStatusFilter] = useState("");
  const [overdueOnly, setOverdueOnly] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const [title, setTitle] = useState("");
  const [priority, setPriority] = useState("MEDIUM");
  const [dueDate, setDueDate] = useState("");
  const [assigneeId, setAssigneeId] = useState("");
  const [commentBody, setCommentBody] = useState("");

  const loadOps = useCallback(async () => {
    setLoading(true);
    setError(null);
    const params = new URLSearchParams();
    if (statusFilter) params.set("status", statusFilter);
    if (overdueOnly) params.set("overdue_only", "true");
    const qs = params.toString() ? `?${params.toString()}` : "";
    try {
      const [tRes, pRes] = await Promise.all([
        apiRequest<OpsTask[]>(`/ops/tasks${qs}`),
        apiRequest<OpsProject[]>("/ops/projects"),
      ]);
      setTasks(tRes.data);
      setProjects(pRes.data);
      if (hasPermission("users:read")) {
        const mRes = await apiRequest<OrgMember[]>("/organizations/members");
        setMembers(mRes.data);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load operations tasks.");
    } finally {
      setLoading(false);
    }
  }, [hasPermission, overdueOnly, statusFilter]);

  useEffect(() => {
    void loadOps();
  }, [loadOps]);

  async function handleCreateTask(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSuccess(null);
    try {
      await apiRequest<OpsTask>("/ops/tasks", {
        method: "POST",
        body: JSON.stringify({
          title,
          priority,
          workspace_id: activeWorkspace?.id ?? null,
          assignee_user_id: assigneeId || null,
          due_at: dueDate ? new Date(`${dueDate}T23:59:59Z`).toISOString() : null,
        }),
      });
      setTitle("");
      setDueDate("");
      setSuccess("Operational task created.");
      await loadOps();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to create task.");
    }
  }

  async function handleTransition(taskId: string, toStatus: string) {
    setError(null);
    setSuccess(null);
    try {
      await apiRequest(`/ops/tasks/${taskId}/transition`, {
        method: "POST",
        body: JSON.stringify({ to_status: toStatus }),
      });
      setSuccess(`Task moved to ${toStatus}.`);
      await loadOps();
      if (selectedTask?.id === taskId) {
        const detail = await apiRequest<OpsTaskDetail>(`/ops/tasks/${taskId}`);
        setSelectedTask(detail.data);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Status transition rejected.");
    }
  }

  async function handleAssign(taskId: string, userId: string) {
    setError(null);
    try {
      await apiRequest(`/ops/tasks/${taskId}/assign`, {
        method: "POST",
        body: JSON.stringify({ assignee_user_id: userId || null }),
      });
      setSuccess("Task assignment updated (internal notification recorded).");
      await loadOps();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Assignment failed.");
    }
  }

  async function handleOpenDetail(taskId: string) {
    try {
      const detail = await apiRequest<OpsTaskDetail>(`/ops/tasks/${taskId}`);
      setSelectedTask(detail.data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load task details.");
    }
  }

  async function handleAddComment(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedTask || !commentBody.trim()) return;
    try {
      await apiRequest(`/ops/tasks/${selectedTask.id}/comments`, {
        method: "POST",
        body: JSON.stringify({ body: commentBody }),
      });
      setCommentBody("");
      const detail = await apiRequest<OpsTaskDetail>(`/ops/tasks/${selectedTask.id}`);
      setSelectedTask(detail.data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to add comment.");
    }
  }

  return (
    <>
      <div className="page-header">
        <div>
          <h1>Business Operations &amp; Tasks</h1>
          <p className="page-subtitle">
            Controlled workflow transitions, due-date overdue detection, assignment, and task history.
          </p>
        </div>
        <div className="topbar-controls">
          <select
            aria-label="Filter by status"
            className="select"
            style={{ width: "auto" }}
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
          >
            <option value="">All Statuses</option>
            {["TODO", "IN_PROGRESS", "IN_REVIEW", "BLOCKED", "DONE", "CANCELLED"].map((s) => (
              <option key={s} value={s}>{s}</option>
            ))}
          </select>
          <label style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 13 }}>
            <input type="checkbox" checked={overdueOnly} onChange={(e) => setOverdueOnly(e.target.checked)} />
            <span>Overdue only</span>
          </label>
        </div>
      </div>

      <ErrorBanner error={error} onDismiss={() => setError(null)} />
      <SuccessBanner message={success} />

      {hasPermission("ops:write") && (
        <section className="card">
          <h2 style={{ marginTop: 0, fontSize: 16 }}>Create Operational Task</h2>
          <form className="form-grid" onSubmit={(e) => void handleCreateTask(e)}>
            <div className="grid-cards">
              <div className="field">
                <label htmlFor="t-title">Task Title</label>
                <input id="t-title" className="input" required value={title} onChange={(e) => setTitle(e.target.value)} />
              </div>
              <div className="field">
                <label htmlFor="t-prio">Priority</label>
                <select id="t-prio" className="select" value={priority} onChange={(e) => setPriority(e.target.value)}>
                  {["LOW", "MEDIUM", "HIGH", "URGENT"].map((p) => (
                    <option key={p} value={p}>{p}</option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label htmlFor="t-due">Due Date</label>
                <input id="t-due" type="date" className="input" value={dueDate} onChange={(e) => setDueDate(e.target.value)} />
              </div>
              {members.length > 0 && (
                <div className="field">
                  <label htmlFor="t-ass">Assignee</label>
                  <select id="t-ass" className="select" value={assigneeId} onChange={(e) => setAssigneeId(e.target.value)}>
                    <option value="">Unassigned</option>
                    {members.map((m) => (
                      <option key={m.user_id} value={m.user_id}>{m.full_name} ({m.role})</option>
                    ))}
                  </select>
                </div>
              )}
            </div>
            <div>
              <button type="submit" className="btn btn-primary">Create Task</button>
            </div>
          </form>
        </section>
      )}

      {loading ? (
        <LoadingState label="Loading operational tasks..." />
      ) : tasks.length === 0 ? (
        <EmptyState title="No tasks found" description="Create an operational task or adjust your status/overdue filters." />
      ) : (
        <section className="card">
          <div style={{ marginBottom: 10, fontSize: 12, color: "var(--text-secondary)" }}>
            Active projects: {projects.length} · Showing {tasks.length} tasks
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Task</th>
                  <th>Status</th>
                  <th>Priority</th>
                  <th>Due</th>
                  <th>Transition</th>
                  {hasPermission("ops:assign") && members.length > 0 && <th>Assign</th>}
                </tr>
              </thead>
              <tbody>
                {tasks.map((t) => (
                  <tr key={t.id}>
                    <td>
                      <button
                        type="button"
                        className="btn"
                        style={{ padding: "2px 8px" }}
                        onClick={() => void handleOpenDetail(t.id)}
                      >
                        {t.title}
                      </button>
                    </td>
                    <td><span className="badge badge-neutral">{t.status}</span></td>
                    <td className="mono">{t.priority}</td>
                    <td>
                      {t.due_at ? new Date(t.due_at).toLocaleDateString() : "-"}
                      {t.is_overdue && <span className="badge badge-sim" style={{ marginLeft: 6 }}>OVERDUE</span>}
                    </td>
                    <td>
                      <div style={{ display: "flex", gap: 4, flexWrap: "wrap" }}>
                        {hasPermission("ops:write") &&
                          t.allowed_next_statuses.map((st) => (
                            <button key={st} type="button" className="btn" onClick={() => void handleTransition(t.id, st)}>
                              → {st}
                            </button>
                          ))}
                      </div>
                    </td>
                    {hasPermission("ops:assign") && members.length > 0 && (
                      <td>
                        <select
                          aria-label={`Assign ${t.title}`}
                          className="select"
                          value={t.assignee_user_id ?? ""}
                          onChange={(e) => void handleAssign(t.id, e.target.value)}
                        >
                          <option value="">Unassigned</option>
                          {members.map((m) => (
                            <option key={m.user_id} value={m.user_id}>{m.full_name}</option>
                          ))}
                        </select>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {selectedTask && (
        <section className="card">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <h2 style={{ marginTop: 0, fontSize: 16 }}>Task Details: {selectedTask.title}</h2>
            <button type="button" className="btn" onClick={() => setSelectedTask(null)}>Close</button>
          </div>
          <p>{selectedTask.description || "No description."}</p>
          <h3>Comments ({selectedTask.comments.length})</h3>
          <ul>
            {selectedTask.comments.map((c) => (
              <li key={c.id}>{c.body} <span className="mono">({new Date(c.created_at).toLocaleString()})</span></li>
            ))}
          </ul>
          {hasPermission("ops:write") && (
            <form onSubmit={(e) => void handleAddComment(e)} style={{ display: "flex", gap: 8 }}>
              <input
                aria-label="Add comment"
                className="input"
                placeholder="Write an update..."
                value={commentBody}
                onChange={(e) => setCommentBody(e.target.value)}
              />
              <button type="submit" className="btn btn-primary">Comment</button>
            </form>
          )}
        </section>
      )}
    </>
  );
}
