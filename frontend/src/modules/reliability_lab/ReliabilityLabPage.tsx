import { useCallback, useEffect, useState } from "react";
import { useAuth } from "../../app/AuthContext";
import { apiRequest, ApiError } from "../../shared/api/client";
import {
  EmptyState,
  ErrorBanner,
  LoadingState,
  ModeBadge,
} from "../../shared/components/StatusWidgets";
import { useLocale } from "../../shared/i18n/LocaleContext";
import type {
  ReliabilityCompareResult,
  ReliabilityReleaseGateSummary,
  ReliabilityReportItem,
  ReliabilityRunItem,
  ReliabilitySuiteItem,
  ReliabilityTrendsData,
} from "../../shared/types/api";

const LIVE_GEMINI_SUITE_SLUG = "rl-gemini-live-acceptance";

function decisionBadgeClass(decision: string): string {
  if (decision === "PROMOTE" || decision === "PASS") return "badge badge-live";
  if (decision === "HOLD_REVIEW" || decision === "INCOMPLETE_NOT_TESTED" || decision === "NOT_TESTED" || decision === "WARNING") {
    return "badge badge-sim";
  }
  return "badge badge-neutral";
}

export function ReliabilityLabPage() {
  const { activeWorkspace, hasPermission } = useAuth();
  const { locale, t, tx } = useLocale();
  const [suites, setSuites] = useState<ReliabilitySuiteItem[]>([]);
  const [runs, setRuns] = useState<ReliabilityRunItem[]>([]);
  const [releaseGate, setReleaseGate] = useState<ReliabilityReleaseGateSummary | null>(null);
  const [selectedRun, setSelectedRun] = useState<ReliabilityRunItem | null>(null);
  const [report, setReport] = useState<ReliabilityReportItem | null>(null);
  const [selectedSuiteSlug, setSelectedSuiteSlug] = useState("rl1-security-and-safety");
  const [selectedMode, setSelectedMode] = useState<"SIMULATION" | "LIVE">("SIMULATION");
  const [targetRef, setTargetRef] = useState("nexora-0.12.0");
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
      const [suiteRes, runRes, trendRes, gateRes] = await Promise.all([
        apiRequest<{ items: ReliabilitySuiteItem[] }>("/reliability-lab/suites"),
        apiRequest<{ items: ReliabilityRunItem[] }>("/reliability-lab/runs"),
        apiRequest<ReliabilityTrendsData>("/reliability-lab/trends?limit=15"),
        apiRequest<ReliabilityReleaseGateSummary>("/reliability-lab/release-gate").catch(() => null),
      ]);
      const suiteItems = suiteRes.data?.items ?? [];
      const runItems = runRes.data?.items ?? [];
      setSuites(suiteItems);
      setRuns(runItems);
      setTrends(trendRes.data ?? null);
      if (gateRes?.data && typeof gateRes.data.decision === "string") {
        setReleaseGate(gateRes.data);
      } else {
        setReleaseGate(null);
      }
      if (runItems.length >= 2 && !baselineId) {
        setBaselineId(runItems[1].id);
        setCandidateId(runItems[0].id);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : tx("Failed to load NEXORA AI Reliability Lab.", "NEXORA AI Güvenilirlik Laboratuvarı yüklenemedi."));
    } finally {
      setLoading(false);
    }
  }, [baselineId, tx]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const isLiveSuiteSelected = selectedSuiteSlug === LIVE_GEMINI_SUITE_SLUG;
  const liveProviderConfigured = Boolean(releaseGate?.live_provider_gate?.provider_configured);

  function handleSuiteChange(slug: string) {
    setSelectedSuiteSlug(slug);
    if (slug !== LIVE_GEMINI_SUITE_SLUG) {
      setSelectedMode("SIMULATION");
    }
  }

  async function handleRunSuite(e: React.FormEvent) {
    e.preventDefault();
    setRunning(true);
    setError(null);
    const effectiveMode = isLiveSuiteSelected && liveProviderConfigured ? selectedMode : "SIMULATION";
    try {
      const res = await apiRequest<ReliabilityRunItem>("/reliability-lab/runs", {
        method: "POST",
        body: JSON.stringify({
          suite_slug: selectedSuiteSlug,
          workspace_id: activeWorkspace?.id ?? null,
          target_ref: targetRef,
          execution_mode: effectiveMode,
        }),
      });
      setSelectedRun(res.data);
      const repRes = await apiRequest<ReliabilityReportItem>(
        `/reliability-lab/runs/${res.data.id}/report`
      );
      setReport(repRes.data);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : tx("Failed to execute Reliability Lab run.", "Güvenilirlik Laboratuvarı çalıştırması başarısız."));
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
      setError(err instanceof ApiError ? err.message : tx("Failed to load run details.", "Çalıştırma detayları yüklenemedi."));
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
      setError(err instanceof ApiError ? err.message : tx("Failed to compare runs.", "Çalıştırmalar karşılaştırılamadı."));
    }
  }

  if (loading) return <LoadingState label={t("common.loading")} />;

  return (
    <div className="page-container">
      <div className="page-header">
        <div>
          <h1>{t("page.reliabilityLab.title")}</h1>
          <p className="muted">{t("page.reliabilityLab.subtitle")}</p>
        </div>
        <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
          <ModeBadge mode="SIMULATION" />
          {liveProviderConfigured && <ModeBadge mode="LIVE" />}
        </div>
      </div>

      {error && <ErrorBanner error={error} onDismiss={() => setError(null)} />}

      {releaseGate && (
        <section className="card" style={{ marginBottom: 16 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8 }}>
            <div>
              <h2 style={{ marginTop: 0, marginBottom: 4 }}>{t("rlab.releaseGateSummary")}</h2>
              <p className="muted" style={{ margin: 0, fontSize: 13 }}>
                {t("rlab.separationNotice")}
              </p>
            </div>
            <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
              {releaseGate.app_version && (
                <span className="badge badge-neutral mono">v{releaseGate.app_version}</span>
              )}
              <span className={decisionBadgeClass(releaseGate.decision)}>
                SIMULATION: {releaseGate.decision}
              </span>
              {releaseGate.live_provider_gate && (
                <span className={decisionBadgeClass(releaseGate.live_provider_gate.decision)}>
                  LIVE: {releaseGate.live_provider_gate.decision}
                </span>
              )}
            </div>
          </div>

          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(320px, 1fr))", gap: 16, marginTop: 14 }}>
            <div style={{ border: "1px solid var(--border-default)", borderRadius: 8, padding: 14 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
                <strong>{t("rlab.offlineSimulationGate")}</strong>
                <ModeBadge mode="SIMULATION" />
              </div>
              <p className="muted" style={{ margin: "0 0 10px", fontSize: 12 }}>
                {releaseGate.executed_suites} / {releaseGate.total_required_suites}{" "}
                {locale === "tr" ? "zorunlu paket çalıştırıldı" : "required suites executed"} ·{" "}
                {releaseGate.not_tested_suites} NOT_TESTED
              </p>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>{tx("Suite", "Paket")}</th>
                      <th>{t("common.status")}</th>
                      <th>{t("common.score")}</th>
                      <th>SHA-256</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(releaseGate.suites ?? []).map((s) => (
                      <tr key={s.suite_slug}>
                        <td className="mono">{s.suite_slug}</td>
                        <td>
                          <span className={decisionBadgeClass(s.status)}>{s.status}</span>
                        </td>
                        <td>{s.overall_score != null ? `${Math.round(s.overall_score * 100)}%` : "—"}</td>
                        <td className="mono">
                          {s.report_sha256 ? (
                            <button
                              type="button"
                              className="btn"
                              style={{ padding: "2px 6px", fontSize: 11 }}
                              onClick={() => s.run_id && void inspectRun(s.run_id)}
                            >
                              {s.report_sha256.slice(0, 10)}…
                            </button>
                          ) : (
                            "NOT_TESTED"
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            {releaseGate.live_provider_gate && (
              <div style={{ border: "1px solid var(--border-default)", borderRadius: 8, padding: 14 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
                  <strong>{t("rlab.liveProviderGate")}</strong>
                  <ModeBadge mode="LIVE" />
                </div>
                <p className="muted" style={{ margin: "0 0 10px", fontSize: 12 }}>
                  Model: <code className="mono">{releaseGate.live_provider_gate.configured_model ?? "unconfigured"}</code> ·{" "}
                  {releaseGate.live_provider_gate.provider_configured
                    ? t("settings.configured")
                    : t("settings.notConfigured")}
                </p>
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>{tx("Suite", "Paket")}</th>
                        <th>{t("common.status")}</th>
                        <th>{t("common.score")}</th>
                        <th>{tx("Run / SHA-256", "Çalıştırma / SHA-256")}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(releaseGate.live_provider_gate.suites ?? []).map((s) => (
                        <tr key={s.suite_slug}>
                          <td className="mono">{s.suite_slug}</td>
                          <td>
                            <span className={decisionBadgeClass(s.status)}>{s.status}</span>
                          </td>
                          <td>{s.overall_score != null ? `${Math.round(s.overall_score * 100)}%` : "—"}</td>
                          <td className="mono">
                            {s.report_sha256 ? (
                              <button
                                type="button"
                                className="btn"
                                style={{ padding: "2px 6px", fontSize: 11 }}
                                onClick={() => s.run_id && void inspectRun(s.run_id)}
                              >
                                {s.report_sha256.slice(0, 10)}…
                              </button>
                            ) : (
                              "NOT_TESTED"
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        </section>
      )}

      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16 }}>
        {hasPermission("reliability_lab:run") && (
          <section className="card">
            <h2>{t("rlab.executeSuite")}</h2>
            <form onSubmit={handleRunSuite} className="form-stack">
              <label>
                {t("rlab.evaluationSuite")}
                <select
                  value={selectedSuiteSlug}
                  onChange={(e) => handleSuiteChange(e.target.value)}
                >
                  {suites.map((s) => (
                    <option key={s.id} value={s.slug}>
                      {s.name} ({s.case_count} cases{s.is_builtin ? " · Built-in" : ""})
                    </option>
                  ))}
                </select>
              </label>

              <label>
                {t("rlab.executionTrack")}
                <select
                  value={isLiveSuiteSelected && liveProviderConfigured ? selectedMode : "SIMULATION"}
                  onChange={(e) => setSelectedMode(e.target.value as "SIMULATION" | "LIVE")}
                  disabled={!isLiveSuiteSelected || !liveProviderConfigured}
                >
                  <option value="SIMULATION">SIMULATION (Offline Deterministic)</option>
                  {isLiveSuiteSelected && (
                    <option value="LIVE" disabled={!liveProviderConfigured}>
                      LIVE (Real Gemini API — Synthetic PII-Free Fixtures)
                    </option>
                  )}
                </select>
              </label>

              {isLiveSuiteSelected && (
                <p className="muted" style={{ fontSize: 12, margin: "4px 0" }}>
                  {liveProviderConfigured ? t("rlab.liveQuotaNotice") : t("rlab.liveUnavailableNotice")}
                </p>
              )}

              <label>
                {t("rlab.targetRef")}
                <input value={targetRef} onChange={(e) => setTargetRef(e.target.value)} required />
              </label>
              <button type="submit" className="btn btn-primary" disabled={running}>
                {running ? t("rlab.runningSuite") : t("rlab.runSuiteButton")}
              </button>
            </form>
          </section>
        )}

        <section className="card">
          <h2>{t("rlab.regressionComparison")}</h2>
          <form onSubmit={handleCompare} className="form-stack">
            <label>
              {t("rlab.baselineRun")}
              <select value={baselineId} onChange={(e) => setBaselineId(e.target.value)}>
                <option value="">{tx("Select baseline...", "Temel çalıştırma seçin...")}</option>
                {runs.map((r) => (
                  <option key={r.id} value={r.id}>
                    [{r.execution_mode}] {r.suite_slug} · {r.target_ref} ({Math.round(r.overall_score * 100)}%)
                  </option>
                ))}
              </select>
            </label>
            <label>
              {t("rlab.candidateRun")}
              <select value={candidateId} onChange={(e) => setCandidateId(e.target.value)}>
                <option value="">{tx("Select candidate...", "Aday çalıştırma seçin...")}</option>
                {runs.map((r) => (
                  <option key={r.id} value={r.id}>
                    [{r.execution_mode}] {r.suite_slug} · {r.target_ref} ({Math.round(r.overall_score * 100)}%)
                  </option>
                ))}
              </select>
            </label>
            <button type="submit" className="btn" disabled={!baselineId || !candidateId}>
              {t("rlab.compareRuns")}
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
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8 }}>
            <h2 style={{ margin: 0 }}>
              {t("rlab.runEvidence")} — {selectedRun.suite_name} ({selectedRun.provider_label})
            </h2>
            <ModeBadge mode={selectedRun.execution_mode} />
          </div>
          <p className="muted" style={{ fontSize: 13 }}>
            Run ID: <code className="mono">{selectedRun.id}</code> | {t("common.version")}:{" "}
            <code className="mono">{String((selectedRun.metrics_json as Record<string, unknown> | undefined)?.app_version ?? selectedRun.target_ref)}</code> |{" "}
            {t("common.time")}: <strong>{new Date(selectedRun.completed_at).toLocaleString()}</strong>
          </p>
          <p className="muted">
            Score: <strong>{Math.round(selectedRun.overall_score * 100)}%</strong> | Pass Rate: <strong>{Math.round(selectedRun.pass_rate * 100)}%</strong> | Release Gate: <strong>{selectedRun.release_gate_passed ? "PASSED" : "FAILED"}</strong> | Recommendation: <strong>{selectedRun.metrics_json?.release_recommendation ?? (selectedRun.release_gate_passed ? "PROMOTE" : "BLOCK_RELEASE")}</strong> | Dataset SHA-256: <code className="mono">{selectedRun.dataset_sha256.slice(0, 16)}…</code>
          </p>
          {selectedRun.metrics_json && (
            <p className="muted" style={{ fontSize: 13 }}>
              Telemetry — Avg/p95 Latency: <strong>{selectedRun.metrics_json.avg_latency_ms ?? "N/A"} / {selectedRun.metrics_json.p95_latency_ms ?? "N/A"} ms</strong> | Tokens: <strong>{selectedRun.metrics_json.total_tokens ?? "N/A"}</strong> | Est. Cost: <strong>{selectedRun.metrics_json.estimated_cost_usd != null ? `$${selectedRun.metrics_json.estimated_cost_usd}` : "UNKNOWN"}</strong> ({selectedRun.metrics_json.cost_status ?? "UNKNOWN"}) | Chaos Probes: <strong>{selectedRun.metrics_json.chaos_probes_passed ?? 0}/{selectedRun.metrics_json.chaos_probes_executed ?? 0}</strong>
            </p>
          )}
          <p className="muted">{selectedRun.disclaimer}</p>
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>{tx("Case", "Vaka")}</th>
                  <th>{tx("Category", "Kategori")}</th>
                  <th>{t("common.status")}</th>
                  <th>{tx("Severity", "Önem")}</th>
                  <th>{t("common.score")}</th>
                  <th>{tx("Evidence / Remediation", "Kanıt / Düzeltme")}</th>
                </tr>
              </thead>
              <tbody>
                {selectedRun.cases.map((c) => (
                  <tr key={c.id}>
                    <td>
                      <strong>{c.title}</strong>
                      <div className="mono muted" style={{ fontSize: 11 }}>{c.case_key} ({c.latency_ms}ms)</div>
                    </td>
                    <td className="mono">{c.category}</td>
                    <td><strong>{c.status}</strong></td>
                    <td>{c.severity}</td>
                    <td>{c.score}</td>
                    <td>
                      <div>{c.remediation}</div>
                      {c.evidence_json && Object.keys(c.evidence_json).length > 0 && (
                        <div className="mono muted" style={{ fontSize: 11, marginTop: 4 }}>
                          {JSON.stringify(c.evidence_json).slice(0, 220)}
                        </div>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {report && (
            <div style={{ marginTop: 16 }}>
              <h3>{t("rlab.evidenceArtifact")} (SHA-256: <code className="mono">{report.report_sha256.slice(0, 16)}…</code>)</h3>
              <pre style={{ background: "#0f172a", color: "#e2e8f0", padding: 12, borderRadius: 6, overflowX: "auto", fontSize: 12 }}>
                {report.markdown_body}
              </pre>
            </div>
          )}
        </section>
      )}

      <section className="card" style={{ marginTop: 16 }}>
        <h2>{t("rlab.historicalRuns")} ({runs.length})</h2>
        {runs.length === 0 ? (
          <EmptyState title={t("rlab.noRunsTitle")} description={t("rlab.noRunsDesc")} />
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>{tx("Run ID", "Çalıştırma ID")}</th>
                  <th>{tx("Suite", "Paket")}</th>
                  <th>{t("common.version")} / {tx("Target", "Hedef")}</th>
                  <th>{t("common.mode")}</th>
                  <th>{t("common.score")}</th>
                  <th>{tx("Release Gate / Decision", "Sürüm Kapısı / Karar")}</th>
                  <th>{t("common.time")}</th>
                  <th>{t("common.actions")}</th>
                </tr>
              </thead>
              <tbody>
                {runs.map((r) => (
                  <tr key={r.id}>
                    <td className="mono">{r.id.slice(0, 8)}…</td>
                    <td>
                      {r.suite_name}
                      <div className="mono muted" style={{ fontSize: 11 }}>{r.provider_label}</div>
                    </td>
                    <td className="mono">
                      {String((r.metrics_json as Record<string, unknown> | undefined)?.app_version ?? "0.12.0")} · {r.target_ref}
                    </td>
                    <td><ModeBadge mode={r.execution_mode} /></td>
                    <td>{Math.round(r.overall_score * 100)}%</td>
                    <td>
                      <strong>{r.release_gate_passed ? "PASSED" : "FAILED"}</strong>{" "}
                      <span className="muted">({r.metrics_json?.release_recommendation ?? "—"})</span>
                    </td>
                    <td style={{ fontSize: 12 }}>{new Date(r.completed_at).toLocaleString()}</td>
                    <td>
                      <button type="button" className="btn" onClick={() => void inspectRun(r.id)}>
                        {t("common.openReport")}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {trends && trends.points.length > 0 && (
        <section className="card" style={{ marginTop: 16 }}>
          <h2>{tx(`Release-Gate Historical Trends (Latest: ${trends.latest_recommendation})`, `Sürüm Kapısı Tarihsel Trendler (Son: ${trends.latest_recommendation})`)}</h2>
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>{tx("Suite", "Paket")}</th>
                  <th>{tx("Target", "Hedef")}</th>
                  <th>{t("common.score")}</th>
                  <th>{tx("p95 Latency (ms)", "p95 Gecikme (ms)")}</th>
                  <th>{tx("Est. Cost (USD)", "Tahmini Maliyet (USD)")}</th>
                  <th>{tx("Decision", "Karar")}</th>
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
          </div>
        </section>
      )}
    </div>
  );
}
