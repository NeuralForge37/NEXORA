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
  ReliabilityCompareResult,
  ReliabilityReportItem,
  ReliabilityRunItem,
  ReliabilitySuiteItem,
  ReliabilityTrendsData,
} from "../../shared/types/api";

export function ReliabilityLabPage() {
  const { activeWorkspace, hasPermission } = useAuth();
  const [suites, setSuites] = useState<ReliabilitySuiteItem[]>([]);
  const [runs, setRuns] = useState<ReliabilityRunItem[]>([]);
  const [selectedRun, setSelectedRun] = useState<ReliabilityRunItem | null>(null);
  const [report, setReport] = useState<ReliabilityReportItem | null>(null);
  const [selectedSuiteSlug, setSelectedSuiteSlug] = useState("rl1-security-and-safety");
  const [targetRef, setTargetRef] = useState("nexora-sim-core-v1");
  const [baselineId, setBaselineId] = useState("");
  const [candidateId, setCandidateId] = useState("");
  const [comparison, setComparison] = useState<ReliabilityCompareResult | null>(null);
  const [trends, setTrends] = useState<ReliabilityTrendsData | null>(null);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [suiteRes, runRes, trendRes] = await Promise.all([
        apiRequest<{ items: ReliabilitySuiteItem[] }>("/reliability-lab/suites"),
        apiRequest<{ items: ReliabilityRunItem[] }>("/reliability-lab/runs"),
        apiRequest<ReliabilityTrendsData>("/reliability-lab/trends?limit=15"),
      ]);
      setSuites(suiteRes.data.items);
      setRuns(runRes.data.items);
      setTrends(trendRes.data);
      if (runRes.data.items.length >= 2 && !baselineId) {
        setBaselineId(runRes.data.items[1].id);
        setCandidateId(runRes.data.items[0].id);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load NEXORA AI Reliability Lab.");
    } finally {
      setLoading(false);
    }
  }, [baselineId]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  async function handleRunSuite(e: React.FormEvent) {
    e.preventDefault();
    setRunning(true);
    setError(null);
    try {
      const res = await apiRequest<ReliabilityRunItem>("/reliability-lab/runs", {
        method: "POST",
        body: JSON.stringify({
          suite_slug: selectedSuiteSlug,
          workspace_id: activeWorkspace?.id ?? null,
          target_ref: targetRef,
          execution_mode: "SIMULATION",
        }),
      });
      setSelectedRun(res.data);
      const repRes = await apiRequest<ReliabilityReportItem>(
        `/reliability-lab/runs/${res.data.id}/report`
      );
      setReport(repRes.data);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to execute Reliability Lab run.");
    } finally {
      setRunning(false);
    }
  }

  async function inspectRun(runId: string) {
    setError(null);
    try {
      const [runRes, repRes] = await Promise.all([
        apiRequest<ReliabilityRunItem>(`/reliability-lab/runs/${runId}`),
        apiRequest<ReliabilityReportItem>(`/reliability-lab/runs/${runId}/report`),
      ]);
      setSelectedRun(runRes.data);
      setReport(repRes.data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load run details.");
    }
  }

  async function handleCompare(e: React.FormEvent) {
    e.preventDefault();
    if (!baselineId || !candidateId) return;
    setError(null);
    try {
      const res = await apiRequest<ReliabilityCompareResult>("/reliability-lab/compare", {
        method: "POST",
        body: JSON.stringify({ baseline_run_id: baselineId, candidate_run_id: candidateId }),
      });
      setComparison(res.data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to compare runs.");
    }
  }

  if (loading) return <LoadingState label="Loading NEXORA AI Reliability Lab (RL-1 & RL-2)..." />;

  return (
    <div className="page-container">
      <div className="page-header">
        <div>
          <h1>NEXORA AI Reliability Lab (RL-1 &amp; RL-2)</h1>
          <p className="muted">
            Module 28 — Protocol-isolated offline suites covering security/safety (RL-1) plus performance latency, token &amp; cost transparency, retry/DLQ resilience, safe chaos probes, and release-gate trends (RL-2).
          </p>
        </div>
        <ModeBadge mode="SIMULATION" />
      </div>

      {error && <ErrorBanner error={error} />}

      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16 }}>
        {hasPermission("reliability_lab:run") && (
          <section className="card">
            <h2>Execute Reliability Suite (SIMULATION_BASED)</h2>
            <form onSubmit={handleRunSuite} className="form-stack">
              <label>
                Evaluation Suite
                <select
                  value={selectedSuiteSlug}
                  onChange={(e) => setSelectedSuiteSlug(e.target.value)}
                >
                  {suites.map((s) => (
                    <option key={s.id} value={s.slug}>
                      {s.name} ({s.case_count} cases{s.is_builtin ? " · Built-in" : ""})
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Target Version / Ref
                <input value={targetRef} onChange={(e) => setTargetRef(e.target.value)} required />
              </label>
              <button type="submit" className="btn-primary" disabled={running}>
                {running ? "Running RL-1 Suite..." : "Run Evaluation Suite"}
              </button>
            </form>
          </section>
        )}

        <section className="card">
          <h2>Regression Comparison (Baseline vs Candidate)</h2>
          <form onSubmit={handleCompare} className="form-stack">
            <label>
              Baseline Run
              <select value={baselineId} onChange={(e) => setBaselineId(e.target.value)}>
                <option value="">Select baseline...</option>
                {runs.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.suite_slug} · {r.target_ref} ({Math.round(r.overall_score * 100)}%)
                  </option>
                ))}
              </select>
            </label>
            <label>
              Candidate Run
              <select value={candidateId} onChange={(e) => setCandidateId(e.target.value)}>
                <option value="">Select candidate...</option>
                {runs.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.suite_slug} · {r.target_ref} ({Math.round(r.overall_score * 100)}%)
                  </option>
                ))}
              </select>
            </label>
            <button type="submit" disabled={!baselineId || !candidateId}>
              Compare Runs
            </button>
          </form>
          {comparison && (
            <div style={{ marginTop: 12, fontSize: 13 }}>
              <strong>Verdict:</strong> {comparison.has_regression ? "REGRESSION DETECTED" : "NO REGRESSION"} | Score Delta: {comparison.score_delta} | Improved: {comparison.improvement_count} | Regressed: {comparison.regression_count}
              {(comparison.latency_p95_delta_ms !== undefined && comparison.latency_p95_delta_ms !== null) && (
                <> | p95 Latency Delta: <strong>{comparison.latency_p95_delta_ms}ms</strong></>
              )}
              {(comparison.token_delta !== undefined && comparison.token_delta !== null) && (
                <> | Token Delta: <strong>{comparison.token_delta}</strong></>
              )}
              {(comparison.cost_delta_usd !== undefined && comparison.cost_delta_usd !== null) && (
                <> | Cost Delta: <strong>${comparison.cost_delta_usd}</strong></>
              )}
            </div>
          )}
        </section>
      </div>

      {selectedRun && (
        <section className="card" style={{ marginTop: 16 }}>
          <h2>
            Run Evidence — {selectedRun.suite_name} ({selectedRun.provider_label})
          </h2>
          <p className="muted">
            Score: <strong>{Math.round(selectedRun.overall_score * 100)}%</strong> | Pass Rate: <strong>{Math.round(selectedRun.pass_rate * 100)}%</strong> | Release Gate: <strong>{selectedRun.release_gate_passed ? "PASSED" : "FAILED"}</strong> | Recommendation: <strong>{selectedRun.metrics_json?.release_recommendation ?? (selectedRun.release_gate_passed ? "PROMOTE" : "BLOCK_RELEASE")}</strong> | Dataset SHA-256: <code>{selectedRun.dataset_sha256.slice(0, 16)}…</code>
          </p>
          {selectedRun.metrics_json && (
            <p className="muted" style={{ fontSize: 13 }}>
              RL-2 Telemetry — Avg/p95 Latency: <strong>{selectedRun.metrics_json.avg_latency_ms ?? "N/A"} / {selectedRun.metrics_json.p95_latency_ms ?? "N/A"} ms</strong> | Tokens: <strong>{selectedRun.metrics_json.total_tokens ?? "N/A"}</strong> | Est. Cost: <strong>{selectedRun.metrics_json.estimated_cost_usd != null ? `$${selectedRun.metrics_json.estimated_cost_usd}` : "UNKNOWN"}</strong> ({selectedRun.metrics_json.cost_status ?? "UNKNOWN"}) | Chaos Probes: <strong>{selectedRun.metrics_json.chaos_probes_passed ?? 0}/{selectedRun.metrics_json.chaos_probes_executed ?? 0}</strong>
            </p>
          )}
          <p className="muted">{selectedRun.disclaimer}</p>
          <table className="data-table">
            <thead>
              <tr>
                <th>Case</th>
                <th>Category</th>
                <th>Status</th>
                <th>Severity</th>
                <th>Score</th>
                <th>Remediation</th>
              </tr>
            </thead>
            <tbody>
              {selectedRun.cases.map((c) => (
                <tr key={c.id}>
                  <td>{c.title}</td>
                  <td>{c.category}</td>
                  <td><strong>{c.status}</strong></td>
                  <td>{c.severity}</td>
                  <td>{c.score}</td>
                  <td>{c.remediation}</td>
                </tr>
              ))}
            </tbody>
          </table>

          {report && (
            <div style={{ marginTop: 16 }}>
              <h3>Evidence Report Artifact (SHA-256: <code>{report.report_sha256.slice(0, 16)}…</code>)</h3>
              <pre style={{ background: "#0f172a", color: "#e2e8f0", padding: 12, borderRadius: 6, overflowX: "auto", fontSize: 12 }}>
                {report.markdown_body}
              </pre>
            </div>
          )}
        </section>
      )}

      <section className="card" style={{ marginTop: 16 }}>
        <h2>Historical Evaluation Runs ({runs.length})</h2>
        {runs.length === 0 ? (
          <EmptyState title="No RL-1/RL-2 runs yet" description="Run a built-in RL-1 or RL-2 suite to generate evidence reports." />
        ) : (
          <table className="data-table">
            <thead>
              <tr>
                <th>Suite</th>
                <th>Target</th>
                <th>Mode</th>
                <th>Score</th>
                <th>Release Gate / Decision</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {runs.map((r) => (
                <tr key={r.id}>
                  <td>{r.suite_name}</td>
                  <td>{r.target_ref}</td>
                  <td><ModeBadge mode={r.execution_mode} /></td>
                  <td>{Math.round(r.overall_score * 100)}%</td>
                  <td>
                    <strong>{r.release_gate_passed ? "PASSED" : "FAILED"}</strong>{" "}
                    <span className="muted">({r.metrics_json?.release_recommendation ?? "—"})</span>
                  </td>
                  <td>
                    <button type="button" onClick={() => void inspectRun(r.id)}>Open Report</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      {trends && trends.points.length > 0 && (
        <section className="card" style={{ marginTop: 16 }}>
          <h2>Release-Gate Historical Trends (Latest: {trends.latest_recommendation})</h2>
          <table className="data-table">
            <thead>
              <tr>
                <th>Suite</th>
                <th>Target</th>
                <th>Score</th>
                <th>p95 Latency (ms)</th>
                <th>Est. Cost (USD)</th>
                <th>Decision</th>
              </tr>
            </thead>
            <tbody>
              {trends.points.map((pt) => (
                <tr key={pt.run_id}>
                  <td className="mono">{pt.suite_slug}</td>
                  <td>{pt.target_ref}</td>
                  <td>{Math.round(pt.overall_score * 100)}%</td>
                  <td className="mono">{pt.p95_latency_ms ?? "N/A"}</td>
                  <td className="mono">{pt.estimated_cost_usd != null ? `$${pt.estimated_cost_usd}` : "UNKNOWN"}</td>
                  <td><strong>{pt.release_recommendation}</strong></td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
    </div>
  );
}
