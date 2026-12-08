import React, { useEffect, useState } from "react";
import { useAuth } from "../../app/AuthContext";
import { apiRequest, ApiError } from "../../shared/api/client";
import {
  EmptyState,
  ErrorBanner,
  LoadingState,
  SuccessBanner,
} from "../../shared/components/StatusWidgets";
import type { Workspace, WorkspaceActivity } from "../../shared/types/api";

export function WorkspacesPage() {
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
          <h1>Workspaces</h1>
          <p className="page-subtitle">
            Organize teams, agents, workflows, and credentials inside isolated workspaces.
          </p>
        </div>
      </div>

      <ErrorBanner error={error} onDismiss={() => setError(null)} />
      <SuccessBanner message={success} />

      {hasPermission("workspaces:write") && (
        <section className="card" aria-label="Create workspace">
          <h2 style={{ marginTop: 0, fontSize: 16 }}>Create New Workspace</h2>
          <form className="form-grid" onSubmit={(e) => void handleCreate(e)}>
            <div className="field">
              <label htmlFor="ws-name">Workspace Name</label>
              <input
                id="ws-name"
                className="input"
                required
                minLength={2}
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Customer Support Operations"
              />
            </div>

            <div className="field">
              <label htmlFor="ws-desc">Purpose / Description</label>
              <input
                id="ws-desc"
                className="input"
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="Hosts AI triage agents and approved workflows"
              />
            </div>

            <label style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <input
                type="checkbox"
                checked={approvalRequired}
                onChange={(e) => setApprovalRequired(e.target.checked)}
              />
              <span>Require human approval by default for outbound actions</span>
            </label>

            <div>
              <button type="submit" className="btn btn-primary" disabled={submitting}>
                {submitting ? "Creating..." : "Create Workspace"}
              </button>
            </div>
          </form>
        </section>
      )}

      {workspaces.length === 0 ? (
        <EmptyState
          title="No workspaces yet"
          description="Create your first operational workspace to organize team automations."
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
                  {ws.description || "No description provided."}
                </p>
                <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                  <button
                    type="button"
                    className={`btn ${isSelected ? "btn-primary" : ""}`}
                    onClick={() => selectWorkspace(ws.id)}
                  >
                    {isSelected ? "Active Workspace" : "Select Workspace"}
                  </button>
                  {hasPermission("workspaces:write") && (
                    <button type="button" className="btn" onClick={() => void handleToggleStatus(ws)}>
                      {ws.status === "ACTIVE" ? "Archive" : "Activate"}
                    </button>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {activeWorkspace && (
        <section className="card" aria-label="Workspace activity history">
          <h2 style={{ marginTop: 0, fontSize: 16 }}>
            Recent Activity — {activeWorkspace.name}
          </h2>
          {loadingActivities ? (
            <LoadingState label="Loading activity history..." />
          ) : activities.length === 0 ? (
            <p style={{ color: "var(--text-secondary)" }}>No activity recorded yet.</p>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Time</th>
                    <th>Action</th>
                    <th>Summary</th>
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
