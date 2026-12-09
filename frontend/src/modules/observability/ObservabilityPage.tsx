import { useCallback, useEffect, useState } from "react";
import { Download, RefreshCw } from "lucide-react";
import { useAuth } from "../../app/AuthContext";
import { apiRequest, ApiError } from "../../shared/api/client";
import {
  EmptyState,
  ErrorBanner,
  LoadingState,
  SuccessBanner,
} from "../../shared/components/StatusWidgets";
import { useLocale } from "../../shared/i18n/LocaleContext";
import type {
  ModelPricingItem,
  ObservabilitySummaryData,
} from "../../shared/types/api";

interface OtelExportPayload {
  schema_version?: string;
  span_count?: number;
  resourceSpans?: Array<Record<string, unknown>>;
  [key: string]: unknown;
}

export function ObservabilityPage() {
  const { hasPermission } = useAuth();
  const { t, tx } = useLocale();
  const [windowHours, setWindowHours] = useState(24);
  const [summary, setSummary] = useState<ObservabilitySummaryData | null>(null);
  const [pricing, setPricing] = useState<ModelPricingItem[]>([]);
  const [otelExport, setOtelExport] = useState<OtelExportPayload | null>(null);
  const [exportingOtel, setExportingOtel] = useState(false);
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
      setError(
        err instanceof ApiError
          ? err.message
          : tx("Failed to load Observability dashboard.", "Gözlemlenebilirlik paneli yüklenemedi.")
      );
    } finally {
      setLoading(false);
    }
  }, [tx, windowHours]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  async function handleExportOtel() {
    setExportingOtel(true);
    setError(null);
    setSuccess(null);
    try {
      const res = await apiRequest<OtelExportPayload>(
        `/observability/traces/otel?window_hours=${windowHours}&limit=50`
      );
      setOtelExport(res.data);
      const spanCount =
        typeof res.data.span_count === "number"
          ? res.data.span_count
          : Array.isArray(res.data.resourceSpans)
            ? res.data.resourceSpans.length
            : 0;
      setSuccess(
        tx(
          `Exported OpenTelemetry OTLP/JSON traces (${spanCount} span/resource record(s), zero secrets/prompts).`,
          `OpenTelemetry OTLP/JSON izleri dışa aktarıldı (${spanCount} iz/kaynak kaydı, sıfır gizli veri/istem).`
        )
      );
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : tx("Failed to export OpenTelemetry traces.", "OpenTelemetry izleri dışa aktarılamadı.")
      );
    } finally {
      setExportingOtel(false);
    }
  }

  function handleDownloadOtelJson() {
    if (!otelExport) return;
    const blob = new Blob([JSON.stringify(otelExport, null, 2)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `nexora-otel-traces-${windowHours}h.json`;
    a.click();
    URL.revokeObjectURL(url);
  }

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
      setSuccess(
        tx(
          `Saved model pricing for ${providerKey}/${modelName}.`,
          `${providerKey}/${modelName} için model fiyatlandırması kaydedildi.`
        )
      );
      await loadAll();
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : tx("Failed to save model pricing.", "Model fiyatlandırması kaydedilemedi.")
      );
    } finally {
      setSaving(false);
    }
  }

  if (loading || !summary) {
    return (
      <LoadingState
        label={tx("Loading Monitoring & Observability...", "İzleme ve Gözlemlenebilirlik yükleniyor...")}
      />
    );
  }

  const apiLat = summary.api.latency;
  const aiEst = summary.ai_agents.estimated_cost;

  return (
    <div className="page-container">
      <div className="page-header">
        <div>
          <h1>{t("page.observability.title")}</h1>
          <p className="page-subtitle">{t("page.observability.subtitle")}</p>
        </div>
        <div className="topbar-controls">
          <label htmlFor="obs-window" style={{ fontSize: 12.5, fontWeight: 600 }}>
            {tx("Window:", "Pencere:")}
          </label>
          <select
            id="obs-window"
            className="select"
            style={{ width: "auto" }}
            value={windowHours}
            onChange={(e) => setWindowHours(Number(e.target.value))}
          >
            <option value={1}>{tx("Last 1 hour", "Son 1 saat")}</option>
            <option value={6}>{tx("Last 6 hours", "Son 6 saat")}</option>
            <option value={24}>{tx("Last 24 hours", "Son 24 saat")}</option>
            <option value={72}>{tx("Last 72 hours", "Son 72 saat")}</option>
            <option value={168}>{tx("Last 7 days", "Son 7 gün")}</option>
          </select>
          <button
            type="button"
            className="btn"
            disabled={exportingOtel}
            onClick={() => void handleExportOtel()}
          >
            <Download size={14} />
            <span>
              {exportingOtel
                ? tx("Exporting OTLP...", "OTLP Dışa Aktarılıyor...")
                : tx("Export OTLP Traces (JSON)", "OTLP İzlerini Dışa Aktar (JSON)")}
            </span>
          </button>
          <button type="button" className="btn btn-primary" onClick={() => void loadAll()}>
            <RefreshCw size={14} />
            <span>{t("common.refresh")}</span>
          </button>
        </div>
      </div>

      <ErrorBanner error={error} onDismiss={() => setError(null)} />
      <SuccessBanner message={success} />

      <div className="kpi-strip">
        <div className="kpi-card">
          <div className="kpi-label">{tx("API Requests & Error Rate", "API İstekleri ve Hata Oranı")}</div>
          <div className="kpi-value" style={{ fontSize: 22 }}>
            {summary.api.total_requests} req ·{" "}
            {summary.api.error_rate_pct === null ? "N/A" : `${summary.api.error_rate_pct}% err`}
          </div>
          <div className="kpi-meta">
            {summary.api.provenance} · {summary.api.error_count} {tx("error responses", "hata yanıtı")}
          </div>
        </div>

        <div className="kpi-card accent-lime">
          <div className="kpi-label">{tx("API Latency (avg / p95 / p99)", "API Gecikmesi (ort / p95 / p99)")}</div>
          <div className="kpi-value" style={{ fontSize: 20 }}>
            {apiLat.avg_ms === null ? "N/A" : `${apiLat.avg_ms}ms`} /{" "}
            {apiLat.p95_ms === null ? "N/A" : `${apiLat.p95_ms}ms`} /{" "}
            {apiLat.p99_ms === null ? "N/A" : `${apiLat.p99_ms}ms`}
          </div>
          <div className="kpi-meta">
            {apiLat.provenance} · {apiLat.sample_count} {tx("samples", "örnek")}
            {apiLat.p95_ms === null ? tx(" (p95/p99 require ≥5 samples)", " (p95/p99 için ≥5 örnek gerekir)") : ""}
          </div>
        </div>

        <div className="kpi-card accent-amber">
          <div className="kpi-label">{tx("Workflows & AI Success", "İş Akışı ve AI Başarısı")}</div>
          <div className="kpi-value" style={{ fontSize: 20 }}>
            WF:{" "}
            {summary.workflows.success_rate_pct === null
              ? "N/A"
              : `${summary.workflows.success_rate_pct}%`}{" "}
            · AI:{" "}
            {summary.ai_agents.success_rate_pct === null
              ? "N/A"
              : `${summary.ai_agents.success_rate_pct}%`}
          </div>
          <div className="kpi-meta">
            {summary.workflows.total_runs} {tx("workflow runs", "iş akışı")} ·{" "}
            {summary.ai_agents.total_executions} {tx("AI runs", "AI çalıştırması")}
          </div>
        </div>

        <div className="kpi-card accent-magenta">
          <div className="kpi-label">{tx("AI Tokens & Estimated Cost", "AI Token ve Tahmini Maliyet")}</div>
          <div className="kpi-value" style={{ fontSize: 20 }}>
            {summary.ai_agents.tokens.total_tokens} tok ·{" "}
            {aiEst.estimated_cost_usd == null || typeof aiEst.estimated_cost_usd !== "number"
              ? "UNKNOWN"
              : `$${aiEst.estimated_cost_usd.toFixed(6)}`}
          </div>
          <div className="kpi-meta">
            {tx("Tokens:", "Token:")} {summary.ai_agents.tokens.provenance} · {tx("Cost:", "Maliyet:")}{" "}
            {aiEst.provenance} ({aiEst.status})
          </div>
        </div>
      </div>

      {otelExport && (
        <section className="card" style={{ marginTop: 16 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap", marginBottom: 10 }}>
            <h2 style={{ margin: 0, fontSize: 16 }}>
              {tx("OpenTelemetry OTLP/JSON Trace Export (W3C + gen_ai.*)", "OpenTelemetry OTLP/JSON İz Çıktısı (W3C + gen_ai.*)")}
            </h2>
            <button type="button" className="btn btn-primary" onClick={handleDownloadOtelJson}>
              <Download size={14} />
              <span>{tx("Download JSON File", "JSON Dosyasını İndir")}</span>
            </button>
          </div>
          <pre
            className="mono"
            style={{
              margin: 0,
              padding: 12,
              background: "var(--nx-surface-elevated)",
              border: "1px solid var(--nx-outline-subtle)",
              borderRadius: "var(--radius-sm)",
              maxHeight: 260,
              overflow: "auto",
              fontSize: 11.5,
            }}
          >
            {JSON.stringify(otelExport, null, 2)}
          </pre>
        </section>
      )}

      <section className="card" style={{ marginTop: 16 }}>
        <h2 style={{ marginTop: 0, fontSize: 16 }}>
          {tx(
            `Endpoint Health & Latency (${summary.api.endpoints.length})`,
            `Uç Nokta Sağlığı ve Gecikmesi (${summary.api.endpoints.length})`
          )}
        </h2>
        {summary.api.endpoints.length === 0 ? (
          <EmptyState
            title={tx("No API request telemetry yet", "Henüz API istek telemetrisi yok")}
            description={tx(
              "Per-endpoint latency and error rates populate automatically as requests arrive.",
              "İstekler geldikçe uç nokta gecikmeleri ve hata oranları otomatik olarak dolar."
            )}
          />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>{tx("Method & Route", "Metot ve Rota")}</th>
                  <th>{tx("Health", "Sağlık")}</th>
                  <th>{tx("Requests", "İstek")}</th>
                  <th>{tx("Error Rate", "Hata Oranı")}</th>
                  <th>{tx("Avg (ms)", "Ort (ms)")}</th>
                  <th>{tx("p95 (ms)", "p95 (ms)")}</th>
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
                    <td className="mono">{ep.latency.p95_ms ?? tx("N/A (<5 samples)", "Yok (<5 örnek)")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <div className="grid-cards" style={{ marginTop: 16 }}>
        <section className="card">
          <h2 style={{ marginTop: 0, fontSize: 16 }}>
            {tx("AI Usage Breakdown by Model", "Modele Göre AI Kullanım Dağılımı")}
          </h2>
          <p className="muted">{aiEst.note}</p>
          {summary.ai_agents.by_model.length === 0 ? (
            <EmptyState
              title={tx("No AI executions in window", "Bu pencerede AI çalıştırması yok")}
              description={tx(
                "Run an AI agent to observe measured token usage and pricing.",
                "Ölçülen token kullanımını ve fiyatlandırmayı görmek için bir AI ajanı çalıştırın."
              )}
            />
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>{tx("Provider / Model", "Sağlayıcı / Model")}</th>
                    <th>{tx("Runs", "Çalıştırma")}</th>
                    <th>{tx("Tokens (In/Out)", "Token (Giriş/Çıkış)")}</th>
                    <th>{tx("Cost Status", "Maliyet Durumu")}</th>
                    <th>{tx("Est. USD", "Tahmini USD")}</th>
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
                        {m.estimated_cost_usd == null || typeof m.estimated_cost_usd !== "number"
                          ? "UNKNOWN"
                          : `$${m.estimated_cost_usd.toFixed(6)}`}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <section className="card">
          <h2 style={{ marginTop: 0, fontSize: 16 }}>
            {tx(`Model Pricing Registry (${pricing.length})`, `Model Fiyatlandırma Kaydı (${pricing.length})`)}
          </h2>
          {hasPermission("observability:manage") && (
            <form onSubmit={handleSavePricing} className="form-stack" style={{ marginBottom: 14 }}>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                <label>
                  {tx("Provider", "Sağlayıcı")}
                  <input className="input" value={providerKey} onChange={(e) => setProviderKey(e.target.value)} required />
                </label>
                <label>
                  {tx("Model Name", "Model Adı")}
                  <input className="input" value={modelName} onChange={(e) => setModelName(e.target.value)} required />
                </label>
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 8 }}>
                <label>
                  {tx("In $/1k tok", "Giriş $/1k tok")}
                  <input className="input" type="number" step="0.0001" min="0" value={inputCost} onChange={(e) => setInputCost(e.target.value)} required />
                </label>
                <label>
                  {tx("Out $/1k tok", "Çıkış $/1k tok")}
                  <input className="input" type="number" step="0.0001" min="0" value={outputCost} onChange={(e) => setOutputCost(e.target.value)} required />
                </label>
                <label>
                  {t("common.version")}
                  <input className="input" value={pricingVersion} onChange={(e) => setPricingVersion(e.target.value)} required />
                </label>
              </div>
              <label>
                {tx("Source Note", "Kaynak Notu")}
                <input className="input" value={sourceNote} onChange={(e) => setSourceNote(e.target.value)} />
              </label>
              <button type="submit" className="btn btn-primary" disabled={saving}>
                {saving
                  ? tx("Saving...", "Kaydediliyor...")
                  : tx("Save Model Pricing", "Model Fiyatlandırmasını Kaydet")}
              </button>
            </form>
          )}
          {pricing.length === 0 ? (
            <p className="muted">
              {tx(
                "No active pricing configured. AI costs remain honestly UNKNOWN.",
                "Aktif fiyatlandırma tanımlı değil. AI maliyetleri dürüstçe UNKNOWN (bilinmiyor) kalır."
              )}
            </p>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>{tx("Model", "Model")}</th>
                    <th>{tx("In / Out ($/1k)", "Giriş / Çıkış ($/1k)")}</th>
                    <th>{t("common.version")}</th>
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
        <h2 style={{ marginTop: 0, fontSize: 16 }}>
          {tx("Metric Provenance Classification", "Metrik Kaynak Sınıflandırması")}
        </h2>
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
