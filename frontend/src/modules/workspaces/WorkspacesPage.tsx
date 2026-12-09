import React, { useEffect, useState } from "react";
import { useAuth } from "../../app/AuthContext";
import { apiRequest, ApiError } from "../../shared/api/client";
import {
  EmptyState,
  ErrorBanner,
  LoadingState,
  SuccessBanner,
} from "../../shared/components/StatusWidgets";
import { useLocale } from "../../shared/i18n/LocaleContext";
import type { Workspace, WorkspaceActivity } from "../../shared/types/api";

export function WorkspacesPage() {
  const { t, tx } = useLocale();
  const {
    workspaces,
    activeWorkspace,
    hasPermission,
    selectWorkspace,
    refreshWorkspaces,
  } = useAuth();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [approvalRequired, setApprovalRequired] = useState(true);
  const [activities, setActivities] = useState<WorkspaceActivity[]>([]);
  const [loadingActivities, setLoadingActivities] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  useEffect(() => {
    if (!activeWorkspace) return;
    let mounted = true;
    setLoadingActivities(true);
    async function loadActivities(wsId: string) {
      try {
        const res = await apiRequest<WorkspaceActivity[]>(`/workspaces/${wsId}/activities`);
        if (mounted) setActivities(res.data);
      } catch (err) {
        if (mounted) setError(err instanceof ApiError ? err.message : "Failed to load workspace activities.");
      } finally {
        if (mounted) setLoadingActivities(false);
      }
    }
    void loadActivities(activeWorkspace.id);
    return () => {
      mounted = false;
    };
  }, [activeWorkspace]);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSuccess(null);
    setSubmitting(true);
    try {
      const res = await apiRequest<Workspace>("/workspaces", {
        method: "POST",
        body: JSON.stringify({
          name,
          description,
          settings_json: { human_approval_default: approvalRequired },
        }),
      });
      setName("");
      setDescription("");
      await refreshWorkspaces();
      selectWorkspace(res.data.id);
      setSuccess(`Workspace '${res.data.name}' created and selected.`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to create workspace.");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleToggleStatus(ws: Workspace) {
    setError(null);
    setSuccess(null);
    const nextStatus = ws.status === "ACTIVE" ? "ARCHIVED" : "ACTIVE";
    try {
      await apiRequest<Workspace>(`/workspaces/${ws.id}`, {
        method: "PATCH",
        body: JSON.stringify({ status: nextStatus }),
      });
      await refreshWorkspaces();
      setSuccess(`Workspace '${ws.name}' status updated to ${nextStatus}.`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update workspace status.");
    }
  }

  return (
    <>
      <div className="page-header">
        <div>
          <h1>{t("page.workspaces.title")}</h1>
          <p className="page-subtitle">
            {t("page.workspaces.subtitle")}
          </p>
        </div>
      </div>

      <ErrorBanner error={error} onDismiss={() => setError(null)} />
      <SuccessBanner message={success} />

      {hasPermission("workspaces:write") && (
        <section className="card" aria-label={tx("Create workspace", "Çalışma alanı oluştur")}>
          <h2 style={{ marginTop: 0, fontSize: 16 }}>{tx("Create New Workspace", "Yeni Çalışma Alanı Oluştur")}</h2>
          <form className="form-grid" onSubmit={(e) => void handleCreate(e)}>
            <div className="field">
              <label htmlFor="ws-name">{tx("Workspace Name", "Çalışma Alanı Adı")}</label>
              <input
                id="ws-name"
                className="input"
                required
                minLength={2}
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder={tx("Customer Support Operations", "Müşteri Destek Operasyonları")}
              />
            </div>

            <div className="field">
              <label htmlFor="ws-desc">{tx("Purpose / Description", "Amaç / Açıklama")}</label>
              <input
                id="ws-desc"
                className="input"
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder={tx("Hosts AI triage agents and approved workflows", "AI triyaj ajanlarını ve onaylı iş akışlarını barındırır")}
              />
            </div>

            <label style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <input
                type="checkbox"
                checked={approvalRequired}
                onChange={(e) => setApprovalRequired(e.target.checked)}
              />
              <span>{tx("Require human approval by default for outbound actions", "Giden işlemler için varsayılan olarak insan onayı zorunlu")}</span>
            </label>

            <div>
              <button type="submit" className="btn btn-primary" disabled={submitting}>
                {submitting ? tx("Creating...", "Oluşturuluyor...") : tx("Create Workspace", "Çalışma Alanı Oluştur")}
              </button>
            </div>
          </form>
        </section>
      )}

      {workspaces.length === 0 ? (
        <EmptyState
          title={tx("No workspaces yet", "Henüz çalışma alanı yok")}
          description={tx("Create your first operational workspace to organize team automations.", "Ekip otomasyonlarını düzenlemek için ilk operasyonel çalışma alanınızı oluşturun.")}
        />
      ) : (
        <div className="grid-cards">
          {workspaces.map((ws) => {
            const isSelected = activeWorkspace?.id === ws.id;
            return (
              <div key={ws.id} className="card">
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <strong>{ws.name}</strong>
                  <span className={`badge ${ws.status === "ACTIVE" ? "badge-live" : "badge-neutral"}`}>
                    {ws.status}
                  </span>
                </div>
                <div className="mono" style={{ color: "var(--text-muted)", marginTop: 4 }}>
                  slug: {ws.slug}
                </div>
                <p style={{ color: "var(--text-secondary)" }}>
                  {ws.description || tx("No description provided.", "Açıklama girilmemiş.")}
                </p>
                <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                  <button
                    type="button"
                    className={`btn ${isSelected ? "btn-primary" : ""}`}
                    onClick={() => selectWorkspace(ws.id)}
                  >
                    {isSelected ? tx("Active Workspace", "Aktif Çalışma Alanı") : tx("Select Workspace", "Çalışma Alanını Seç")}
                  </button>
                  {hasPermission("workspaces:write") && (
                    <button type="button" className="btn" onClick={() => void handleToggleStatus(ws)}>
                      {ws.status === "ACTIVE" ? tx("Archive", "Arşivle") : tx("Activate", "Etkinleştir")}
                    </button>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {activeWorkspace && (
        <section className="card" aria-label={tx("Workspace activity history", "Çalışma alanı aktivite geçmişi")}>
          <h2 style={{ marginTop: 0, fontSize: 16 }}>
            {tx("Recent Activity", "Son Aktiviteler")} — {activeWorkspace.name}
          </h2>
          {loadingActivities ? (
            <LoadingState label={tx("Loading activity history...", "Aktivite geçmişi yükleniyor...")} />
          ) : activities.length === 0 ? (
            <p style={{ color: "var(--text-secondary)" }}>{tx("No activity recorded yet.", "Henüz kayıtlı aktivite yok.")}</p>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>{t("common.time")}</th>
                    <th>{tx("Action", "İşlem")}</th>
                    <th>{tx("Summary", "Özet")}</th>
                  </tr>
                </thead>
                <tbody>
                  {activities.map((act) => (
                    <tr key={act.id}>
                      <td>{new Date(act.created_at).toLocaleString()}</td>
                      <td className="mono">{act.action}</td>
                      <td>{act.summary}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}
    </>
  );
}
