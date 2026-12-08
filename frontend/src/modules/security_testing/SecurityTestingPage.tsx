import { useCallback, useEffect, useState } from "react";
import { useAuth } from "../../app/AuthContext";
import { apiRequest, ApiError } from "../../shared/api/client";
import {
  EmptyState,
  ErrorBanner,
  LoadingState,
  ModeBadge,
} from "../../shared/components/StatusWidgets";
import type { SecurityTestRunItem } from "../../shared/types/api";

export function SecurityTestingPage() {
  const { activeWorkspace, hasPermission } = useAuth();
  const [runs, setRuns] = useState<SecurityTestRunItem[]>([]);
  const [selectedRun, setSelectedRun] = useState<SecurityTestRunItem | null>(null);
  const [categories, setCategories] = useState<Array<{ category: string; label: string }>>([]);
  const [selectedCats, setSelectedCats] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [catRes, runRes] = await Promise.all([
        apiRequest<{ items: Array<{ category: string; label: string }> }>(
          "/security-testing/categories"
        ),
        apiRequest<{ items: SecurityTestRunItem[] }>("/security-testing/runs"),
      ]);
      setCategories(catRes.data.items);
      setRuns(runRes.data.items);
      if (runRes.data.items.length > 0 && !selectedRun) {
        const detail = await apiRequest<SecurityTestRunItem>(
          `/security-testing/runs/${runRes.data.items[0].id}`
        );
        setSelectedRun(detail.data);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load Security Testing Center.");
    } finally {
      setLoading(false);
    }
  }, [selectedRun]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  function toggleCategory(cat: string) {
    setSelectedCats((prev) =>
      prev.includes(cat) ? prev.filter((c) => c !== cat) : [...prev, cat]
    );
  }

  async function handleRunSuite() {
    setRunning(true);
    setError(null);
    try {
      const res = await apiRequest<SecurityTestRunItem>("/security-testing/runs", {
        method: "POST",
        body: JSON.stringify({
          workspace_id: activeWorkspace?.id ?? null,
          suite_name: "NEXORA Controlled Internal Security Scan",
          categories: selectedCats.length > 0 ? selectedCats : null,
        }),
      });
      setSelectedRun(res.data);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to execute security suite.");
    } finally {
      setRunning(false);
    }
  }

  async function openRun(id: string) {
    setError(null);
    try {
      const res = await apiRequest<SecurityTestRunItem>(`/security-testing/runs/${id}`);
      setSelectedRun(res.data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to fetch security run.");
    }
  }

  if (loading) return <LoadingState label="Loading Internal Security Testing Center..." />;

  return (
    <div className="page-container">
      <div className="page-header">
        <div>
          <h1>Internal Security Testing Center</h1>
          <p className="muted">
            Controlled internal security verification across 10 categories. Runs exclusively against isolated local targets; never attacks external hosts.
          </p>
        </div>
        <ModeBadge mode="SIMULATION" />
      </div>

      {error && <ErrorBanner error={error} />}

      {hasPermission("security:run") && (
        <section className="card" style={{ marginBottom: 16 }}>
          <h2>Run Controlled Security Suite</h2>
          <p className="muted">
            Leave all unchecked to execute all 10 categories; unselected categories are honestly recorded as <strong>NOT_TESTED</strong>.
          </p>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(2, 1fr)", gap: 6, marginBottom: 12 }}>
            {categories.map((c) => (
              <label key={c.category} style={{ display: "flex", gap: 6, alignItems: "center" }}>
                <input
                  type="checkbox"
                  checked={selectedCats.includes(c.category)}
                  onChange={() => toggleCategory(c.category)}
                />
                {c.label}
              </label>
            ))}
          </div>
          <button type="button" className="btn-primary" disabled={running} onClick={() => void handleRunSuite()}>
            {running ? "Executing Internal Checks..." : "Run Internal Security Suite"}
          </button>
        </section>
      )}

      {selectedRun && (
        <section className="card" style={{ marginBottom: 16 }}>
          <h2>
            Run Results — {selectedRun.suite_name} (Risk: {selectedRun.overall_risk_level})
          </h2>
          <p className="muted">
            PASS: <strong>{selectedRun.passed_count}</strong> | FAIL: <strong>{selectedRun.failed_count}</strong> | WARNING: <strong>{selectedRun.warning_count}</strong> | NOT_TESTED: <strong>{selectedRun.not_tested_count}</strong>
          </p>
          <table className="data-table">
            <thead>
              <tr>
                <th>Category</th>
                <th>Check</th>
                <th>Status</th>
                <th>Severity</th>
                <th>Executed</th>
                <th>Remediation</th>
              </tr>
            </thead>
            <tbody>
              {selectedRun.results.map((r) => (
                <tr key={r.id}>
                  <td>{r.category}</td>
                  <td>{r.title}</td>
                  <td><strong>{r.status}</strong></td>
                  <td>{r.severity}</td>
                  <td>{r.executed ? "Yes" : "No"}</td>
                  <td>{r.remediation}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}

      <section className="card">
        <h2>Historical Security Runs ({runs.length})</h2>
        {runs.length === 0 ? (
          <EmptyState title="No security runs yet" description="Execute the internal security suite to collect evidence." />
        ) : (
          <table className="data-table">
            <thead>
              <tr>
                <th>Suite</th>
                <th>Passed / Total</th>
                <th>Failed</th>
                <th>Not Tested</th>
                <th>Risk</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {runs.map((run) => (
                <tr key={run.id}>
                  <td>{run.suite_name}</td>
                  <td>{run.passed_count} / {run.total_checks}</td>
                  <td>{run.failed_count}</td>
                  <td>{run.not_tested_count}</td>
                  <td>{run.overall_risk_level}</td>
                  <td>
                    <button type="button" onClick={() => void openRun(run.id)}>Inspect</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  );
}
