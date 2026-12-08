import { useCallback, useEffect, useState } from "react";
import { useAuth } from "../../app/AuthContext";
import { apiRequest, ApiError } from "../../shared/api/client";
import {
  EmptyState,
  ErrorBanner,
  LoadingState,
} from "../../shared/components/StatusWidgets";
import type { DashboardSummary } from "../../shared/types/api";

export function DashboardPage() {
  const { activeWorkspace } = useAuth();
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [scopeAllWorkspaces, setScopeAllWorkspaces] = useState(true);
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadDashboard = useCallback(async () => {
    setLoading(true);
    setError(null);
    const params = new URLSearchParams();
    if (!scopeAllWorkspaces && activeWorkspace) {
      params.set("workspace_id", activeWorkspace.id);
    }
    if (dateFrom) params.set("date_from", dateFrom);
    if (dateTo) params.set("date_to", dateTo);
    const qs = params.toString() ? `?${params.toString()}` : "";
    try {
      const res = await apiRequest<DashboardSummary>(`/dashboard/summary${qs}`);
      setSummary(res.data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load dashboard summary.");
    } finally {
      setLoading(false);
    }
  }, [activeWorkspace, dateFrom, dateTo, scopeAllWorkspaces]);

  useEffect(() => {
    void loadDashboard();
  }, [loadDashboard]);

  return (
    <>
      <div className="page-header">
        <div>
          <h1>Executive Dashboard</h1>
          <p className="page-subtitle">
            Live business metrics computed directly from your authorized organization database records.
          </p>
        </div>

        <div className="topbar-controls">
          <label style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 13 }}>
            <input
              type="checkbox"
              checked={scopeAllWorkspaces}
              onChange={(e) => setScopeAllWorkspaces(e.target.checked)}
            />
            <span>All workspaces</span>
          </label>
          <input
            aria-label="Date from"
            type="date"
            className="input"
            style={{ width: "auto" }}
            value={dateFrom}
            onChange={(e) => setDateFrom(e.target.value)}
          />
          <input
            aria-label="Date to"
            type="date"
            className="input"
            style={{ width: "auto" }}
            value={dateTo}
            onChange={(e) => setDateTo(e.target.value)}
          />
          <button type="button" className="btn btn-primary" onClick={() => void loadDashboard()}>
            Apply Filter
          </button>
        </div>
      </div>

      <ErrorBanner error={error} onDismiss={() => setError(null)} />

      {loading || !summary ? (
        <LoadingState label="Computing live executive metrics..." />
      ) : (
        <>
          <div className="grid-cards">
            <div className="card">
              <div style={{ color: "var(--text-secondary)", fontSize: 12 }}>Active Customer Accounts</div>
              <div style={{ fontSize: 28, fontWeight: 700 }}>{summary.crm.active_companies}</div>
              <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
                {summary.crm.total_companies} total · {summary.crm.total_contacts} active contacts
              </div>
            </div>

            <div className="card">
              <div style={{ color: "var(--text-secondary)", fontSize: 12 }}>Sales Pipeline Value (Open)</div>
              <div style={{ fontSize: 28, fontWeight: 700 }}>${summary.crm.pipeline_value}</div>
              <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
                {summary.crm.open_opportunities} open deals · {summary.crm.new_leads} new leads
              </div>
            </div>

            <div className="card">
              <div style={{ color: "var(--text-secondary)", fontSize: 12 }}>Won vs Lost Deals</div>
              <div style={{ fontSize: 28, fontWeight: 700 }}>
                {summary.crm.won_opportunities} / {summary.crm.lost_opportunities}
              </div>
              <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
                Won value: ${summary.crm.won_value} · Win rate:{" "}
                {summary.crm.win_rate_pct === null ? "N/A (no closed deals)" : `${summary.crm.win_rate_pct}%`}
              </div>
            </div>

            <div className="card">
              <div style={{ color: "var(--text-secondary)", fontSize: 12 }}>Operational Tasks</div>
              <div style={{ fontSize: 28, fontWeight: 700 }}>{summary.operations.open_tasks} Open</div>
              <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
                {summary.operations.completed_tasks} completed · {summary.operations.overdue_tasks} overdue ·{" "}
                {summary.operations.unassigned_tasks} unassigned
              </div>
            </div>
          </div>

          {summary.reliability_and_ai && (
            <section className="card">
              <h2 style={{ marginTop: 0, fontSize: 16 }}>
                Operational Reliability &amp; AI Telemetry ({summary.reliability_and_ai.window_hours}h)
              </h2>
              <div className="grid-cards">
                <div>
                  <div style={{ color: "var(--text-secondary)", fontSize: 12 }}>
                    Workflow Success ({summary.reliability_and_ai.metric_provenance.workflow_success_rate_pct})
                  </div>
                  <div style={{ fontSize: 22, fontWeight: 700 }}>
                    {summary.reliability_and_ai.workflow_success_rate_pct === null
                      ? "N/A"
                      : `${summary.reliability_and_ai.workflow_success_rate_pct}%`}
                  </div>
                  <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
                    {summary.reliability_and_ai.workflow_total_runs} runs ·{" "}
                    {summary.reliability_and_ai.automation_failures_24h} failures
                  </div>
                </div>
                <div>
                  <div style={{ color: "var(--text-secondary)", fontSize: 12 }}>
                    AI Tokens &amp; Est. Cost ({summary.reliability_and_ai.metric_provenance.estimated_ai_cost_usd})
                  </div>
                  <div style={{ fontSize: 22, fontWeight: 700 }}>
                    {summary.reliability_and_ai.ai_total_tokens} tok ·{" "}
                    {summary.reliability_and_ai.estimated_ai_cost_usd === null
                      ? "UNKNOWN"
                      : `$${summary.reliability_and_ai.estimated_ai_cost_usd.toFixed(6)}`}
                  </div>
                  <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
                    {summary.reliability_and_ai.ai_total_executions} executions ({summary.reliability_and_ai.ai_cost_status})
                  </div>
                </div>
                <div>
                  <div style={{ color: "var(--text-secondary)", fontSize: 12 }}>
                    API Health &amp; p95 ({summary.reliability_and_ai.metric_provenance.api_p95_latency_ms})
                  </div>
                  <div style={{ fontSize: 22, fontWeight: 700 }}>
                    {summary.reliability_and_ai.api_p95_latency_ms === null
                      ? "N/A"
                      : `${summary.reliability_and_ai.api_p95_latency_ms}ms`}
                  </div>
                  <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
                    {summary.reliability_and_ai.api_request_count} requests ·{" "}
                    {summary.reliability_and_ai.api_error_rate_pct === null
                      ? "N/A err"
                      : `${summary.reliability_and_ai.api_error_rate_pct}% err`}
                  </div>
                </div>
                <div>
                  <div style={{ color: "var(--text-secondary)", fontSize: 12 }}>
                    DLQ &amp; Circuit Breakers (MEASURED)
                  </div>
                  <div style={{ fontSize: 22, fontWeight: 700 }}>
                    {summary.reliability_and_ai.open_dlq_jobs} DLQ ·{" "}
                    {summary.reliability_and_ai.open_circuit_breakers} Open CB
                  </div>
                  <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
                    {summary.reliability_and_ai.error_events_24h} classified error events
                  </div>
                </div>
              </div>
            </section>
          )}

          <section className="card">
            <h2 style={{ marginTop: 0, fontSize: 16 }}>Period Comparison</h2>
            {summary.period_comparison.available ? (
              <p style={{ margin: 0 }}>
                Compared to {summary.period_comparison.prior_period_start} –{" "}
                {summary.period_comparison.prior_period_end}: Leads delta{" "}
                <strong>{summary.period_comparison.leads_delta}</strong>, Tasks delta{" "}
                <strong>{summary.period_comparison.tasks_delta}</strong>.
              </p>
            ) : (
              <p style={{ margin: 0, color: "var(--text-secondary)" }}>
                Unavailable: {summary.period_comparison.reason}
              </p>
            )}
          </section>

          <div className="grid-cards">
            <section className="card">
              <h2 style={{ marginTop: 0, fontSize: 16 }}>Team Operational Workload</h2>
              {summary.operations.workload_by_assignee.length === 0 ? (
                <EmptyState
                  title="No open tasks"
                  description="Assigned and unassigned open tasks will appear here as your team creates operational work."
                />
              ) : (
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Assignee</th>
                        <th>Open Tasks</th>
                      </tr>
                    </thead>
                    <tbody>
                      {summary.operations.workload_by_assignee.map((row) => (
                        <tr key={row.assignee_user_id ?? "unassigned"}>
                          <td>{row.assignee_name}</td>
                          <td className="mono">{row.open_tasks}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>

            <section className="card">
              <h2 style={{ marginTop: 0, fontSize: 16 }}>Recent Business Activities</h2>
              {summary.recent_activities.length === 0 ? (
                <EmptyState
                  title="No activity yet"
                  description="CRM notes, pipeline moves, and task updates appear here in real time."
                />
              ) : (
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Source</th>
                        <th>Summary</th>
                        <th>Time</th>
                      </tr>
                    </thead>
                    <tbody>
                      {summary.recent_activities.map((act) => (
                        <tr key={`${act.source}-${act.id}`}>
                          <td>
                            <span className="badge badge-neutral">{act.source}</span>
                          </td>
                          <td>{act.summary}</td>
                          <td>{new Date(act.created_at).toLocaleString()}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          </div>
        </>
      )}
    </>
  );
}
