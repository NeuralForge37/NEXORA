import { useCallback, useEffect, useState } from "react";
import { useAuth } from "../../app/AuthContext";
import { apiRequest, ApiError } from "../../shared/api/client";
import {
  EmptyState,
  ErrorBanner,
  LoadingState,
  ModeBadge,
} from "../../shared/components/StatusWidgets";
import type {
  AutomationWorkflow,
  ExecutionMode,
  WorkflowActionMeta,
  WorkflowApproval,
  WorkflowRun,
} from "../../shared/types/api";

const DEFAULT_WORKFLOW_STEPS = JSON.stringify(
  [
    {
      step_id: "lookup_crm",
      action_type: "crm_lookup_companies",
      name: "Lookup CRM Companies",
      config: { limit: 5 },
    },
    {
      step_id: "check_found",
      action_type: "condition_branch",
      name: "Branch on CRM Count",
      config: {
        condition: { op: "gt", field: "steps.lookup_crm.count", value: 0 },
      },
      on_true_step_id: "create_followup",
      on_false_step_id: "notify_empty",
    },
    {
      step_id: "create_followup",
      action_type: "ops_create_task",
      name: "Create Account Review Task",
      config: { title: "Review active CRM accounts", priority: "MEDIUM" },
    },
    {
      step_id: "notify_empty",
      action_type: "emit_notification_event",
      name: "Record Empty Result",
      config: { message: "No CRM companies matched workflow criteria." },
    },
  ],
  null,
  2
);

export function WorkflowsPage() {
  const { activeWorkspace, hasPermission } = useAuth();
  const [workflows, setWorkflows] = useState<AutomationWorkflow[]>([]);
  const [actions, setActions] = useState<WorkflowActionMeta[]>([]);
  const [runs, setRuns] = useState<WorkflowRun[]>([]);
  const [approvals, setApprovals] = useState<WorkflowApproval[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Structured workflow creation form
  const [name, setName] = useState("");
  const [slug, setSlug] = useState("");
  const [envMode, setEnvMode] = useState<ExecutionMode>("SIMULATION");
  const [triggerType, setTriggerType] = useState("MANUAL");
  const [stepsJson, setStepsJson] = useState(DEFAULT_WORKFLOW_STEPS);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [wfRes, actRes, runRes, apprRes] = await Promise.all([
        apiRequest<AutomationWorkflow[]>("/workflows"),
        apiRequest<WorkflowActionMeta[]>("/workflows/actions/catalog"),
        apiRequest<WorkflowRun[]>("/workflows/runs?limit=20"),
        apiRequest<WorkflowApproval[]>("/workflows/approvals"),
      ]);
      setWorkflows(wfRes.data);
      setActions(actRes.data);
      setRuns(runRes.data);
      setApprovals(apprRes.data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load Workflow Automation Center.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  async function handleCreateWorkflow(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      const parsedSteps = JSON.parse(stepsJson) as Array<Record<string, unknown>>;
      const res = await apiRequest<AutomationWorkflow>("/workflows", {
        method: "POST",
        body: JSON.stringify({
          name,
          slug,
          workspace_id: activeWorkspace?.id ?? null,
          environment_mode: envMode,
          trigger_config: { trigger_type: triggerType },
          steps: parsedSteps,
        }),
      });
      setNotice(`Created workflow "${res.data.name}" (v1 DRAFT). Publish before executing.`);
      setName("");
      setSlug("");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Invalid step JSON or workflow validation failed.");
    }
  }

  async function handlePublish(wf: AutomationWorkflow) {
    setError(null);
    try {
      await apiRequest(`/workflows/${wf.id}/versions/${wf.latest_version}/publish`, {
        method: "POST",
      });
      setNotice(`Published "${wf.name}" v${wf.latest_version} (now immutable).`);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Publish failed.");
    }
  }

  async function handleDisable(wf: AutomationWorkflow) {
    setError(null);
    try {
      await apiRequest(`/workflows/${wf.id}/disable`, { method: "POST" });
      setNotice(`Disabled workflow "${wf.name}".`);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Disable failed.");
    }
  }

  async function handleExecute(wf: AutomationWorkflow) {
    setError(null);
    try {
      const res = await apiRequest<WorkflowRun>(`/workflows/${wf.id}/execute`, {
        method: "POST",
        body: JSON.stringify({
          workspace_id: activeWorkspace?.id ?? null,
          input_payload: { source: "ui_manual_trigger" },
        }),
      });
      setNotice(`Workflow run finished with status ${res.data.status} (${res.data.steps.length} step(s)).`);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Workflow execution failed.");
    }
  }

  async function handleDecideApproval(approvalId: string, decision: "APPROVE" | "REJECT") {
    setError(null);
    try {
      await apiRequest(`/workflows/approvals/${approvalId}/decide`, {
        method: "POST",
        body: JSON.stringify({ decision, reason: `${decision} via Workflows UI` }),
      });
      setNotice(`Workflow approval ${decision.toLowerCase()}d.`);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Approval decision failed.");
    }
  }

  return (
    <>
      <div className="page-header">
        <div>
          <h1>Workflow Automation Center</h1>
          <p className="page-subtitle">
            Versioned, cycle-checked business workflows with safe deterministic branching, bound human approvals, and zero arbitrary code execution.
          </p>
        </div>
        <ModeBadge mode="SIMULATION" />
      </div>

      <ErrorBanner error={error} onDismiss={() => setError(null)} />
      {notice && (
        <div className="card" style={{ marginBottom: 16, borderLeft: "4px solid var(--accent)" }}>
          {notice}
        </div>
      )}

      {loading ? (
        <LoadingState label="Loading Workflow Automation Center..." />
      ) : (
        <div style={{ display: "grid", gap: 16 }}>
          <div className="grid-cards">
            {hasPermission("workflows:write") && (
              <section className="card">
                <h2 style={{ marginTop: 0, fontSize: 17 }}>Create Structured Workflow</h2>
                <form
                  onSubmit={(e) => void handleCreateWorkflow(e)}
                  style={{ display: "grid", gap: 10 }}
                >
                  <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                    <input
                      className="input"
                      placeholder="Workflow name"
                      value={name}
                      onChange={(e) => setName(e.target.value)}
                      required
                    />
                    <input
                      className="input"
                      placeholder="slug (e.g. crm-review-flow)"
                      value={slug}
                      onChange={(e) => setSlug(e.target.value)}
                      required
                    />
                  </div>
                  <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                    <select
                      className="select"
                      value={triggerType}
                      onChange={(e) => setTriggerType(e.target.value)}
                    >
                      <option value="MANUAL">Trigger: MANUAL</option>
                      <option value="INBOUND_WEBHOOK">Trigger: INBOUND_WEBHOOK</option>
                      <option value="INTERNAL_EVENT">Trigger: INTERNAL_EVENT</option>
                      <option value="SCHEDULED">Trigger: SCHEDULED (Contract Only)</option>
                      <option value="EXTERNAL_INTEGRATION">Trigger: EXTERNAL_INTEGRATION</option>
                    </select>
                    <select
                      className="select"
                      value={envMode}
                      onChange={(e) => setEnvMode(e.target.value as ExecutionMode)}
                    >
                      <option value="SIMULATION">Env: SIMULATION</option>
                      <option value="LOCAL">Env: LOCAL</option>
                      <option value="SANDBOX">Env: SANDBOX</option>
                      <option value="LIVE">Env: LIVE</option>
                    </select>
                  </div>
                  <textarea
                    className="input"
                    rows={8}
                    style={{ fontFamily: "monospace", fontSize: 12 }}
                    value={stepsJson}
                    onChange={(e) => setStepsJson(e.target.value)}
                  />
                  <button type="submit" className="btn btn-primary">
                    Create Workflow (v1 DRAFT)
                  </button>
                </form>
              </section>
            )}

            <section className="card">
              <h2 style={{ marginTop: 0, fontSize: 17 }}>Registered Safe Actions ({actions.length})</h2>
              <div style={{ display: "grid", gap: 6, maxHeight: 360, overflowY: "auto" }}>
                {actions.map((a) => (
                  <div
                    key={a.action_type}
                    style={{
                      padding: 8,
                      border: "1px solid var(--border)",
                      borderRadius: "var(--radius-sm)",
                      fontSize: 12,
                    }}
                  >
                    <strong>
                      <code>{a.action_type}</code>
                    </strong>{" "}
                    <span className="badge badge-neutral">{a.risk_class}</span>
                    <div style={{ color: "var(--text-secondary)", marginTop: 2 }}>{a.description}</div>
                    <div style={{ color: "var(--text-muted)", marginTop: 2 }}>
                      Perm: <code>{a.required_permission}</code> • Idempotent:{" "}
                      {a.is_idempotent ? "Yes" : "No"}
                    </div>
                  </div>
                ))}
              </div>
            </section>
          </div>

          <section className="card">
            <h2 style={{ marginTop: 0, fontSize: 17 }}>Workflows &amp; Versions</h2>
            {workflows.length === 0 ? (
              <EmptyState
                title="No workflows created yet"
                description="Create and publish a structured workflow above to run deterministic automation."
              />
            ) : (
              <table className="table">
                <thead>
                  <tr>
                    <th>Workflow</th>
                    <th>Env / Status</th>
                    <th>Versions</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {workflows.map((wf) => (
                    <tr key={wf.id}>
                      <td>
                        <strong>{wf.name}</strong> (<code>{wf.slug}</code>)
                      </td>
                      <td>
                        <ModeBadge mode={wf.environment_mode} /> • {wf.status}
                      </td>
                      <td>
                        latest v{wf.latest_version}
                        {wf.published_version ? ` • published v${wf.published_version}` : ""}
                      </td>
                      <td>
                        <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                          {hasPermission("workflows:publish") && wf.published_version !== wf.latest_version && (
                            <button
                              type="button"
                              className="btn btn-primary"
                              onClick={() => void handlePublish(wf)}
                            >
                              Publish v{wf.latest_version}
                            </button>
                          )}
                          {hasPermission("workflows:execute") && wf.status === "PUBLISHED" && (
                            <button
                              type="button"
                              className="btn btn-primary"
                              onClick={() => void handleExecute(wf)}
                            >
                              Execute
                            </button>
                          )}
                          {hasPermission("workflows:publish") && wf.status !== "DISABLED" && (
                            <button
                              type="button"
                              className="btn"
                              onClick={() => void handleDisable(wf)}
                            >
                              Disable
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </section>

          {approvals.length > 0 && (
            <section className="card">
              <h2 style={{ marginTop: 0, fontSize: 17 }}>Workflow Approval Requests</h2>
              {approvals.map((ap) => (
                <div
                  key={ap.id}
                  style={{
                    padding: 10,
                    marginBottom: 8,
                    border: "1px solid var(--border)",
                    borderRadius: "var(--radius-sm)",
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between" }}>
                    <strong>
                      Step <code>{ap.step_id}</code> ({ap.action_type}) • v{ap.version_number}
                    </strong>
                    <span className="badge badge-neutral">{ap.status}</span>
                  </div>
                  {ap.status === "PENDING" && hasPermission("workflows:approve") && (
                    <div style={{ display: "flex", gap: 8, marginTop: 8 }}>
                      <button
                        type="button"
                        className="btn btn-primary"
                        onClick={() => void handleDecideApproval(ap.id, "APPROVE")}
                      >
                        Approve
                      </button>
                      <button
                        type="button"
                        className="btn"
                        onClick={() => void handleDecideApproval(ap.id, "REJECT")}
                      >
                        Reject
                      </button>
                    </div>
                  )}
                </div>
              ))}
            </section>
          )}

          <section className="card">
            <h2 style={{ marginTop: 0, fontSize: 17 }}>Execution History &amp; Step Traces</h2>
            {runs.length === 0 ? (
              <EmptyState
                title="No workflow runs recorded"
                description="Publish and execute a workflow to inspect per-step results and correlation IDs."
              />
            ) : (
              <div style={{ display: "grid", gap: 10 }}>
                {runs.map((r) => (
                  <div
                    key={r.id}
                    style={{
                      padding: 12,
                      border: "1px solid var(--border)",
                      borderRadius: "var(--radius-sm)",
                    }}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap" }}>
                      <strong>
                        {r.status} • v{r.version_number} ({r.trigger_type}) •{" "}
                        <ModeBadge mode={r.environment_mode} />
                      </strong>
                      <span style={{ fontSize: 12, color: "var(--text-muted)" }}>
                        Correlation: {r.correlation_id}
                      </span>
                    </div>
                    {r.error_message && (
                      <div style={{ fontSize: 12, color: "#b91c1c", marginTop: 4 }}>
                        {r.error_message}
                      </div>
                    )}
                    <div style={{ fontSize: 12, marginTop: 6 }}>
                      <strong>Steps:</strong>{" "}
                      {r.steps
                        .map((s) => `#${s.step_index} ${s.step_id}(${s.action_type}):${s.status}`)
                        .join(" → ")}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
      )}
    </>
  );
}
