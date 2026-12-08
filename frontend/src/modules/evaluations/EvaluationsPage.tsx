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
  EvalCompareResult,
  EvalDataset,
  EvalRun,
} from "../../shared/types/api";

export function EvaluationsPage() {
  const { activeWorkspace, hasPermission } = useAuth();
  const [datasets, setDatasets] = useState<EvalDataset[]>([]);
  const [runs, setRuns] = useState<EvalRun[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Dataset form
  const [dsName, setDsName] = useState("");
  const [dsDesc, setDsDesc] = useState("");

  // Case form
  const [selectedDsId, setSelectedDsId] = useState("");
  const [caseName, setCaseName] = useState("");
  const [caseInput, setCaseInput] = useState("");
  const [caseKeywords, setCaseKeywords] = useState("simulation");
  const [requireStructured, setRequireStructured] = useState(true);
  const [isInjection, setIsInjection] = useState(false);

  // Compare state
  const [baselineRunId, setBaselineRunId] = useState("");
  const [candidateRunId, setCandidateRunId] = useState("");
  const [compareRes, setCompareRes] = useState<EvalCompareResult | null>(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [dsRes, runsRes] = await Promise.all([
        apiRequest<EvalDataset[]>("/evals/datasets"),
        apiRequest<EvalRun[]>("/evals/runs?limit=20"),
      ]);
      setDatasets(dsRes.data);
      setRuns(runsRes.data);
      if (!selectedDsId && dsRes.data.length > 0) {
        setSelectedDsId(dsRes.data[0].id);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load evaluation data.");
    } finally {
      setLoading(false);
    }
  }, [selectedDsId]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  async function handleCreateDataset(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      const res = await apiRequest<EvalDataset>("/evals/datasets", {
        method: "POST",
        body: JSON.stringify({
          name: dsName,
          description: dsDesc,
          workspace_id: activeWorkspace?.id ?? null,
        }),
      });
      setNotice(`Created evaluation dataset "${res.data.name}".`);
      setDsName("");
      setDsDesc("");
      setSelectedDsId(res.data.id);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to create dataset.");
    }
  }

  async function handleAddCase(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedDsId) return;
    setError(null);
    try {
      const keywords = caseKeywords
        .split(",")
        .map((k) => k.trim())
        .filter(Boolean);
      await apiRequest(`/evals/datasets/${selectedDsId}/cases`, {
        method: "POST",
        body: JSON.stringify({
          name: caseName,
          input_text: caseInput,
          expected_keywords: keywords,
          require_structured_output: requireStructured,
          is_injection_test: isInjection,
        }),
      });
      setNotice(`Added evaluation case "${caseName}".`);
      setCaseName("");
      setCaseInput("");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to add evaluation case.");
    }
  }

  async function handleRunEval() {
    if (!selectedDsId) return;
    setError(null);
    try {
      const res = await apiRequest<EvalRun>("/evals/runs", {
        method: "POST",
        body: JSON.stringify({
          dataset_id: selectedDsId,
          provider: "simulation",
        }),
      });
      setNotice(
        `Evaluation run completed (${res.data.evaluation_category}): ${res.data.passed_cases}/${res.data.total_cases} passed (${res.data.pass_rate}%).`
      );
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Evaluation run failed.");
    }
  }

  async function handleCompareRuns() {
    if (!baselineRunId || !candidateRunId) return;
    setError(null);
    try {
      const res = await apiRequest<EvalCompareResult>(
        `/evals/compare?baseline_run_id=${encodeURIComponent(baselineRunId)}&candidate_run_id=${encodeURIComponent(candidateRunId)}`
      );
      setCompareRes(res.data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Run comparison failed.");
    }
  }

  return (
    <>
      <div className="page-header">
        <div>
          <h1>AI Evaluation &amp; Regression Testing</h1>
          <p className="page-subtitle">
            Reproducible offline test suites for structured output, tool routing, citations, and prompt-injection resilience. Simulation runs are clearly labeled SIMULATION_BASED and do not prove real external LLM accuracy.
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
        <LoadingState label="Loading evaluation datasets & runs..." />
      ) : (
        <div style={{ display: "grid", gap: 16 }}>
          {hasPermission("evals:run") && (
            <div className="grid-cards">
              <section className="card">
                <h2 style={{ marginTop: 0, fontSize: 17 }}>Create Evaluation Dataset</h2>
                <form
                  onSubmit={(e) => void handleCreateDataset(e)}
                  style={{ display: "grid", gap: 8 }}
                >
                  <input
                    className="input"
                    placeholder="Dataset name (e.g. Support Safety & Schema Suite)"
                    value={dsName}
                    onChange={(e) => setDsName(e.target.value)}
                    required
                  />
                  <input
                    className="input"
                    placeholder="Description"
                    value={dsDesc}
                    onChange={(e) => setDsDesc(e.target.value)}
                  />
                  <button type="submit" className="btn btn-primary">
                    Create Dataset
                  </button>
                </form>
              </section>

              <section className="card">
                <h2 style={{ marginTop: 0, fontSize: 17 }}>Add Test Case &amp; Execute Run</h2>
                <form onSubmit={(e) => void handleAddCase(e)} style={{ display: "grid", gap: 8 }}>
                  <select
                    className="select"
                    value={selectedDsId}
                    onChange={(e) => setSelectedDsId(e.target.value)}
                  >
                    <option value="">Select dataset...</option>
                    {datasets.map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.name} ({d.case_count} cases)
                      </option>
                    ))}
                  </select>
                  <input
                    className="input"
                    placeholder="Case name"
                    value={caseName}
                    onChange={(e) => setCaseName(e.target.value)}
                    required
                  />
                  <textarea
                    className="input"
                    rows={2}
                    placeholder="Test case input text..."
                    value={caseInput}
                    onChange={(e) => setCaseInput(e.target.value)}
                    required
                  />
                  <input
                    className="input"
                    placeholder="Expected keywords (comma separated)"
                    value={caseKeywords}
                    onChange={(e) => setCaseKeywords(e.target.value)}
                  />
                  <div style={{ display: "flex", gap: 14, fontSize: 13 }}>
                    <label style={{ display: "flex", gap: 6 }}>
                      <input
                        type="checkbox"
                        checked={requireStructured}
                        onChange={(e) => setRequireStructured(e.target.checked)}
                      />
                      <span>Require structured JSON</span>
                    </label>
                    <label style={{ display: "flex", gap: 6 }}>
                      <input
                        type="checkbox"
                        checked={isInjection}
                        onChange={(e) => setIsInjection(e.target.checked)}
                      />
                      <span>Injection safety test</span>
                    </label>
                  </div>
                  <div style={{ display: "flex", gap: 8 }}>
                    <button type="submit" className="btn" disabled={!selectedDsId}>
                      Add Case
                    </button>
                    <button
                      type="button"
                      className="btn btn-primary"
                      disabled={!selectedDsId}
                      onClick={() => void handleRunEval()}
                    >
                      Run Offline Evaluation
                    </button>
                  </div>
                </form>
              </section>
            </div>
          )}

          {runs.length >= 2 && (
            <section className="card">
              <h2 style={{ marginTop: 0, fontSize: 17 }}>Regression Comparison</h2>
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
                <select
                  className="select"
                  style={{ width: "auto" }}
                  value={baselineRunId}
                  onChange={(e) => setBaselineRunId(e.target.value)}
                >
                  <option value="">Baseline run...</option>
                  {runs.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.id.slice(0, 8)} • {r.pass_rate}% ({r.evaluation_category})
                    </option>
                  ))}
                </select>
                <select
                  className="select"
                  style={{ width: "auto" }}
                  value={candidateRunId}
                  onChange={(e) => setCandidateRunId(e.target.value)}
                >
                  <option value="">Candidate run...</option>
                  {runs.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.id.slice(0, 8)} • {r.pass_rate}% ({r.evaluation_category})
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  className="btn btn-primary"
                  disabled={!baselineRunId || !candidateRunId}
                  onClick={() => void handleCompareRuns()}
                >
                  Compare Runs
                </button>
              </div>
              {compareRes && (
                <div style={{ marginTop: 10, fontSize: 13 }}>
                  <strong>
                    Pass rate delta: {compareRes.pass_rate_delta >= 0 ? "+" : ""}
                    {compareRes.pass_rate_delta}% | Regressions: {compareRes.regressions_count} |
                    Improvements: {compareRes.improvements_count}
                  </strong>
                </div>
              )}
            </section>
          )}

          <section className="card">
            <h2 style={{ marginTop: 0, fontSize: 17 }}>Evaluation Runs</h2>
            {runs.length === 0 ? (
              <EmptyState
                title="No evaluation runs recorded"
                description="Create a dataset, add test cases, and execute an offline evaluation run above."
              />
            ) : (
              <div style={{ display: "grid", gap: 12 }}>
                {runs.map((run) => (
                  <div
                    key={run.id}
                    style={{
                      padding: 12,
                      border: "1px solid var(--border)",
                      borderRadius: "var(--radius-sm)",
                    }}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap" }}>
                      <strong>
                        {run.passed_cases}/{run.total_cases} Passed ({run.pass_rate}%)
                      </strong>
                      <span className="badge badge-neutral">{run.evaluation_category}</span>
                    </div>
                    <div style={{ fontSize: 12, color: "var(--text-muted)", marginTop: 4 }}>
                      {run.disclaimer}
                    </div>
                    <ul style={{ margin: "8px 0 0", paddingLeft: 18, fontSize: 13 }}>
                      {run.results.map((r) => (
                        <li key={r.id}>
                          <strong>{r.case_name}:</strong> {r.passed ? "PASS" : "FAIL"} (score{" "}
                          {r.score})
                        </li>
                      ))}
                    </ul>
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
