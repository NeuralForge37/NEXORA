import { useCallback, useEffect, useState } from "react";
import { useAuth } from "../../app/AuthContext";
import { apiRequest, ApiError } from "../../shared/api/client";
import {
  EmptyState,
  ErrorBanner,
  LoadingState,
  SuccessBanner,
} from "../../shared/components/StatusWidgets";
import type {
  ModelPricingItem,
  ObservabilitySummaryData,
} from "../../shared/types/api";

export function ObservabilityPage() {
  const { hasPermission } = useAuth();
  const [windowHours, setWindowHours] = useState(24);
  const [summary, setSummary] = useState<ObservabilitySummaryData | null>(null);
  const [pricing, setPricing] = useState<ModelPricingItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  // Pricing form
  const [providerKey, setProviderKey] = useState("simulation");
  const [modelName, setModelName] = useState("nexora-sim-deterministic-v1");
  const [pricingVersion, setPricingVersion] = useState("v1");
  const [inputCost, setInputCost] = useState("0.0010");
  const [outputCost, setOutputCost] = useState("0.0020");
  const [sourceNote, setSourceNote] = useState("Configured deterministic pricing fixture");

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [sumRes, prRes] = await Promise.all([
        apiRequest<ObservabilitySummaryData>(`/observability/summary?window_hours=${windowHours}`),
        apiRequest<{ items: ModelPricingItem[] }>("/observability/pricing"),
      ]);
      setSummary(sumRes.data);
      setPricing(prRes.data.items);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load Observability dashboard.");
    } finally {
      setLoading(false);
    }
  }, [windowHours]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  async function handleSavePricing(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError(null);
    setSuccess(null);
    try {
      await apiRequest<ModelPricingItem>("/observability/pricing", {
        method: "POST",
        body: JSON.stringify({
          provider_key: providerKey,
          model_name: modelName,
          pricing_version: pricingVersion,
          input_cost_per_1k_usd: Number(inputCost),
          output_cost_per_1k_usd: Number(outputCost),
          currency: "USD",
          source_note: sourceNote,
        }),
      });
      setSuccess(`Saved model pricing for ${providerKey}/${modelName}.`);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to save model pricing.");
    } finally {
      setSaving(false);
    }
  }

  if (loading || !summary) return <LoadingState label="Loading Monitoring & Observability..." />;

  const apiLat = summary.api.latency;
  const aiEst = summary.ai_agents.estimated_cost;

  return (
    <div className="page-container">
      <div className="page-header">
        <div>
          <h1>Monitoring &amp; Observability</h1>
          <p className="muted">
            Module 21 — Lightweight runtime telemetry, API latency percentiles, AI token &amp; cost transparency, and subsystem health. Every metric carries explicit provenance.
          </p>
        </div>
        <div className="topbar-controls">
          <label htmlFor="obs-window" style={{ fontSize: 13, fontWeight: 600 }}>
            Window:
          </label>
          <select
            id="obs-window"
            className="select"
            style={{ width: "auto" }}
            value={windowHours}
            onChange={(e) => setWindowHours(Number(e.target.value))}
          >
            <option value={1}>Last 1 hour</option>
            <option value={6}>Last 6 hours</option>
            <option value={24}>Last 24 hours</option>
            <option value={72}>Last 72 hours</option>
            <option value={168}>Last 7 days</option>
          </select>
          <button type="button" className="btn btn-primary" onClick={() => void loadAll()}>
            Refresh
          </button>
        </div>
      </div>

      <ErrorBanner error={error} onDismiss={() => setError(null)} />
      <SuccessBanner message={success} />

      <div className="grid-cards">
        <div className="card">
          <div style={{ color: "var(--text-secondary)", fontSize: 12 }}>API Requests &amp; Error Rate</div>
          <div style={{ fontSize: 26, fontWeight: 700 }}>
            {summary.api.total_requests} req ·{" "}
            {summary.api.error_rate_pct === null ? "N/A" : `${summary.api.error_rate_pct}% err`}
          </div>
          <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
            {summary.api.provenance} · {summary.api.error_count} error responses
          </div>
        </div>

        <div className="card">
          <div style={{ color: "var(--text-secondary)", fontSize: 12 }}>API Latency (avg / p95 / p99)</div>
          <div style={{ fontSize: 22, fontWeight: 700 }}>
            {apiLat.avg_ms === null ? "N/A" : `${apiLat.avg_ms}ms`} /{" "}
            {apiLat.p95_ms === null ? "N/A" : `${apiLat.p95_ms}ms`} /{" "}
            {apiLat.p99_ms === null ? "N/A" : `${apiLat.p99_ms}ms`}
          </div>
          <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
            {apiLat.provenance} · {apiLat.sample_count} samples
            {apiLat.p95_ms === null ? " (p95/p99 require ≥5 samples)" : ""}
          </div>
        </div>

        <div className="card">
          <div style={{ color: "var(--text-secondary)", fontSize: 12 }}>Workflows &amp; AI Success</div>
          <div style={{ fontSize: 22, fontWeight: 700 }}>
            WF:{" "}
            {summary.workflows.success_rate_pct === null
              ? "N/A"
              : `${summary.workflows.success_rate_pct}%`}{" "}
            · AI:{" "}
            {summary.ai_agents.success_rate_pct === null
              ? "N/A"
              : `${summary.ai_agents.success_rate_pct}%`}
          </div>
          <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
            {summary.workflows.total_runs} workflow runs · {summary.ai_agents.total_executions} AI runs
          </div>
        </div>

        <div className="card">
          <div style={{ color: "var(--text-secondary)", fontSize: 12 }}>AI Tokens &amp; Estimated Cost</div>
          <div style={{ fontSize: 22, fontWeight: 700 }}>
            {summary.ai_agents.tokens.total_tokens} tok ·{" "}
            {aiEst.estimated_cost_usd === null ? "UNKNOWN" : `$${aiEst.estimated_cost_usd.toFixed(6)}`}
          </div>
          <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
            Tokens: {summary.ai_agents.tokens.provenance} · Cost: {aiEst.provenance} ({aiEst.status})
          </div>
        </div>
      </div>

      <section className="card" style={{ marginTop: 16 }}>
        <h2>Endpoint Health &amp; Latency ({summary.api.endpoints.length})</h2>
        {summary.api.endpoints.length === 0 ? (
          <EmptyState
            title="No API request telemetry yet"
            description="Per-endpoint latency and error rates populate automatically as requests arrive."
          />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Method &amp; Route</th>
                  <th>Health</th>
                  <th>Requests</th>
                  <th>Error Rate</th>
                  <th>Avg (ms)</th>
                  <th>p95 (ms)</th>
                </tr>
              </thead>
              <tbody>
                {summary.api.endpoints.map((ep) => (
                  <tr key={`${ep.method}-${ep.route}`}>
                    <td className="mono">
                      {ep.method} {ep.route}
                    </td>
                    <td>
                      <strong>{ep.health_status}</strong>
                    </td>
                    <td className="mono">{ep.request_count}</td>
                    <td className="mono">{ep.error_rate_pct}%</td>
                    <td className="mono">{ep.latency.avg_ms ?? "N/A"}</td>
                    <td className="mono">{ep.latency.p95_ms ?? "N/A (<5 samples)"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <div style={{ display: "grid", gridTemplateColumns: "1.2fr 1fr", gap: 16, marginTop: 16 }}>
        <section className="card">
          <h2>AI Usage Breakdown by Model</h2>
          <p className="muted">{aiEst.note}</p>
          {summary.ai_agents.by_model.length === 0 ? (
            <EmptyState title="No AI executions in window" description="Run an AI agent to observe measured token usage and pricing." />
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Provider / Model</th>
                    <th>Runs</th>
                    <th>Tokens (In/Out)</th>
                    <th>Cost Status</th>
                    <th>Est. USD</th>
                  </tr>
                </thead>
                <tbody>
                  {summary.ai_agents.by_model.map((m) => (
                    <tr key={`${m.provider_key}-${m.model_name}`}>
                      <td className="mono">
                        {m.provider_key}/{m.model_name}
                      </td>
                      <td className="mono">{m.executions}</td>
                      <td className="mono">
                        {m.input_tokens}/{m.output_tokens}
                      </td>
                      <td>{m.cost_status}</td>
                      <td className="mono">
                        {m.estimated_cost_usd === null ? "UNKNOWN" : `$${m.estimated_cost_usd.toFixed(6)}`}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <section className="card">
          <h2>Model Pricing Registry ({pricing.length})</h2>
          {hasPermission("observability:manage") && (
            <form onSubmit={handleSavePricing} className="form-stack" style={{ marginBottom: 14 }}>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                <label>
                  Provider
                  <input className="input" value={providerKey} onChange={(e) => setProviderKey(e.target.value)} required />
                </label>
                <label>
                  Model Name
                  <input className="input" value={modelName} onChange={(e) => setModelName(e.target.value)} required />
                </label>
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 8 }}>
                <label>
                  In $/1k tok
                  <input className="input" type="number" step="0.0001" min="0" value={inputCost} onChange={(e) => setInputCost(e.target.value)} required />
                </label>
                <label>
                  Out $/1k tok
                  <input className="input" type="number" step="0.0001" min="0" value={outputCost} onChange={(e) => setOutputCost(e.target.value)} required />
                </label>
                <label>
                  Version
                  <input className="input" value={pricingVersion} onChange={(e) => setPricingVersion(e.target.value)} required />
                </label>
              </div>
              <label>
                Source Note
                <input className="input" value={sourceNote} onChange={(e) => setSourceNote(e.target.value)} />
              </label>
              <button type="submit" className="btn btn-primary" disabled={saving}>
                {saving ? "Saving..." : "Save Model Pricing"}
              </button>
            </form>
          )}
          {pricing.length === 0 ? (
            <p className="muted">No active pricing configured. AI costs remain honestly UNKNOWN.</p>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Model</th>
                    <th>In / Out ($/1k)</th>
                    <th>Version</th>
                  </tr>
                </thead>
                <tbody>
                  {pricing.map((p) => (
                    <tr key={p.id}>
                      <td className="mono">
                        {p.provider_key}/{p.model_name}
                      </td>
                      <td className="mono">
                        ${p.input_cost_per_1k_usd} / ${p.output_cost_per_1k_usd}
                      </td>
                      <td>{p.pricing_version}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </div>

      <section className="card" style={{ marginTop: 16 }}>
        <h2>Metric Provenance Classification</h2>
        <ul style={{ margin: 0, paddingLeft: 18 }}>
          {Object.entries(summary.metric_classification_legend).map(([k, desc]) => (
            <li key={k}>
              <strong className="mono">{k}:</strong> {desc}
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
