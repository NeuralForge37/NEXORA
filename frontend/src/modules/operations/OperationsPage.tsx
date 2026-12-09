import React, { useCallback, useEffect, useState } from "react";
import { useAuth } from "../../app/AuthContext";
import { apiRequest, ApiError } from "../../shared/api/client";
import {
  EmptyState,
  ErrorBanner,
  LoadingState,
  SuccessBanner,
} from "../../shared/components/StatusWidgets";
import { useLocale } from "../../shared/i18n/LocaleContext";
import type { OpsProject, OpsTask, OpsTaskDetail, OrgMember } from "../../shared/types/api";

export function OperationsPage() {
  const { activeWorkspace, hasPermission } = useAuth();
  const { t, tx } = useLocale();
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
      setError(err instanceof ApiError ? err.message : tx("Failed to load operations tasks.", "Operasyon görevleri yüklenemedi."));
    } finally {
      setLoading(false);
    }
  }, [hasPermission, overdueOnly, statusFilter, tx]);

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
      setSuccess(tx("Operational task created.", "Operasyonel görev oluşturuldu."));
      await loadOps();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : tx("Failed to create task.", "Görev oluşturulamadı."));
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
      setSuccess(tx(`Task moved to ${toStatus}.`, `Görev ${toStatus} durumuna taşındı.`));
      await loadOps();
      if (selectedTask?.id === taskId) {
        const detail = await apiRequest<OpsTaskDetail>(`/ops/tasks/${taskId}`);
        setSelectedTask(detail.data);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : tx("Status transition rejected.", "Durum geçişi reddedildi."));
    }
  }

  async function handleAssign(taskId: string, userId: string) {
    setError(null);
    try {
      await apiRequest(`/ops/tasks/${taskId}/assign`, {
        method: "POST",
        body: JSON.stringify({ assignee_user_id: userId || null }),
      });
      setSuccess(tx("Task assignment updated (internal notification recorded).", "Görev ataması güncellendi (dahili bildirim kaydedildi)."));
      await loadOps();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : tx("Assignment failed.", "Atama başarısız."));
    }
  }

  async function handleOpenDetail(taskId: string) {
    try {
      const detail = await apiRequest<OpsTaskDetail>(`/ops/tasks/${taskId}`);
      setSelectedTask(detail.data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : tx("Failed to load task details.", "Görev detayları yüklenemedi."));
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
      setError(err instanceof ApiError ? err.message : tx("Failed to add comment.", "Yorum eklenemedi."));
    }
  }

  return (
    <>
      <div className="page-header">
        <div>
          <h1>{t("page.operations.title")}</h1>
          <p className="page-subtitle">
            {t("page.operations.subtitle")}
          </p>
        </div>
        <div className="topbar-controls">
          <select
            aria-label={tx("Filter by status", "Duruma göre filtrele")}
            className="select"
            style={{ width: "auto" }}
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
          >
            <option value="">{tx("All Statuses", "Tüm Durumlar")}</option>
            {["TODO", "IN_PROGRESS", "IN_REVIEW", "BLOCKED", "DONE", "CANCELLED"].map((s) => (
              <option key={s} value={s}>{s}</option>
            ))}
          </select>
          <label style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 13 }}>
            <input type="checkbox" checked={overdueOnly} onChange={(e) => setOverdueOnly(e.target.checked)} />
            <span>{tx("Overdue only", "Yalnızca gecikenler")}</span>
          </label>
        </div>
      </div>

      <ErrorBanner error={error} onDismiss={() => setError(null)} />
      <SuccessBanner message={success} />

      {hasPermission("ops:write") && (
        <section className="card">
          <h2 style={{ marginTop: 0, fontSize: 16 }}>{tx("Create Operational Task", "Operasyonel Görev Oluştur")}</h2>
          <form className="form-grid" onSubmit={(e) => void handleCreateTask(e)}>
            <div className="grid-cards">
              <div className="field">
                <label htmlFor="t-title">{tx("Task Title", "Görev Başlığı")}</label>
                <input id="t-title" className="input" required value={title} onChange={(e) => setTitle(e.target.value)} />
              </div>
              <div className="field">
                <label htmlFor="t-prio">{tx("Priority", "Öncelik")}</label>
                <select id="t-prio" className="select" value={priority} onChange={(e) => setPriority(e.target.value)}>
                  {["LOW", "MEDIUM", "HIGH", "URGENT"].map((p) => (
                    <option key={p} value={p}>{p}</option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label htmlFor="t-due">{tx("Due Date", "Son Tarih")}</label>
                <input id="t-due" type="date" className="input" value={dueDate} onChange={(e) => setDueDate(e.target.value)} />
              </div>
              {members.length > 0 && (
                <div className="field">
                  <label htmlFor="t-ass">{tx("Assignee", "Atanan Kişi")}</label>
                  <select id="t-ass" className="select" value={assigneeId} onChange={(e) => setAssigneeId(e.target.value)}>
                    <option value="">{tx("Unassigned", "Atanmamış")}</option>
                    {members.map((m) => (
                      <option key={m.user_id} value={m.user_id}>{m.full_name} ({m.role})</option>
                    ))}
                  </select>
                </div>
              )}
            </div>
            <div>
              <button type="submit" className="btn btn-primary">{tx("Create Task", "Görev Oluştur")}</button>
            </div>
          </form>
        </section>
      )}

      {loading ? (
        <LoadingState label={tx("Loading operational tasks...", "Operasyonel görevler yükleniyor...")} />
      ) : tasks.length === 0 ? (
        <EmptyState title={tx("No tasks found", "Görev bulunamadı")} description={tx("Create an operational task or adjust your status/overdue filters.", "Operasyonel bir görev oluşturun veya durum/gecikme filtrelerini değiştirin.")} />
      ) : (
        <section className="card">
          <div style={{ marginBottom: 10, fontSize: 12, color: "var(--text-secondary)" }}>
            {tx("Active projects", "Aktif projeler")}: {projects.length} · {tx("Showing", "Gösterilen")} {tasks.length} {tx("tasks", "görev")}
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>{tx("Task", "Görev")}</th>
                  <th>{t("common.status")}</th>
                  <th>{tx("Priority", "Öncelik")}</th>
                  <th>{tx("Due", "Son Tarih")}</th>
                  <th>{tx("Transition", "Geçiş")}</th>
                  {hasPermission("ops:assign") && members.length > 0 && <th>{tx("Assign", "Ata")}</th>}
                </tr>
              </thead>
              <tbody>
                {tasks.map((task) => (
                  <tr key={task.id}>
                    <td>
                      <button
                        type="button"
                        className="btn"
                        style={{ padding: "2px 8px" }}
                        onClick={() => void handleOpenDetail(task.id)}
                      >
                        {task.title}
                      </button>
                    </td>
                    <td><span className="badge badge-neutral">{task.status}</span></td>
                    <td className="mono">{task.priority}</td>
                    <td>
                      {task.due_at ? new Date(task.due_at).toLocaleDateString() : "-"}
                      {task.is_overdue && <span className="badge badge-sim" style={{ marginLeft: 6 }}>{tx("OVERDUE", "GECİKMİŞ")}</span>}
                    </td>
                    <td>
                      <div style={{ display: "flex", gap: 4, flexWrap: "wrap" }}>
                        {hasPermission("ops:write") &&
                          task.allowed_next_statuses.map((st) => (
                            <button key={st} type="button" className="btn" onClick={() => void handleTransition(task.id, st)}>
                              → {st}
                            </button>
                          ))}
                      </div>
                    </td>
                    {hasPermission("ops:assign") && members.length > 0 && (
                      <td>
                        <select
                          aria-label={tx(`Assign ${task.title}`, `${task.title} görevini ata`)}
                          className="select"
                          value={task.assignee_user_id ?? ""}
                          onChange={(e) => void handleAssign(task.id, e.target.value)}
                        >
                          <option value="">{tx("Unassigned", "Atanmamış")}</option>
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
            <h2 style={{ marginTop: 0, fontSize: 16 }}>{tx("Task Details:", "Görev Detayları:")} {selectedTask.title}</h2>
            <button type="button" className="btn" onClick={() => setSelectedTask(null)}>{t("common.close")}</button>
          </div>
          <p>{selectedTask.description || tx("No description.", "Açıklama yok.")}</p>
          <h3>{tx("Comments", "Yorumlar")} ({selectedTask.comments.length})</h3>
          <ul>
            {selectedTask.comments.map((c) => (
              <li key={c.id}>{c.body} <span className="mono">({new Date(c.created_at).toLocaleString()})</span></li>
            ))}
          </ul>
          {hasPermission("ops:write") && (
            <form onSubmit={(e) => void handleAddComment(e)} style={{ display: "flex", gap: 8 }}>
              <input
                aria-label={tx("Add comment", "Yorum ekle")}
                className="input"
                placeholder={tx("Write an update...", "Bir güncelleme yazın...")}
                value={commentBody}
                onChange={(e) => setCommentBody(e.target.value)}
              />
              <button type="submit" className="btn btn-primary">{tx("Comment", "Yorum Yap")}</button>
            </form>
          )}
        </section>
      )}
    </>
  );
}
