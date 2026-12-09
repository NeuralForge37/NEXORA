import { useCallback, useEffect, useState } from "react";
import { useAuth } from "../../app/AuthContext";
import { apiRequest, ApiError } from "../../shared/api/client";
import {
  EmptyState,
  ErrorBanner,
  LoadingState,
  ModeBadge,
  SuccessBanner,
} from "../../shared/components/StatusWidgets";
import { useLocale } from "../../shared/i18n/LocaleContext";
import type {
  CircuitBreakerItem,
  DeadLetterJob,
  ReliabilityErrorEvent,
  ReliabilityOverview,
  ReliabilitySimulatePolicyResult,
} from "../../shared/types/api";

export function ReliabilityCenterPage() {
  const { activeWorkspace, hasPermission } = useAuth();
  const { t, tx } = useLocale();
  const [overview, setOverview] = useState<ReliabilityOverview | null>(null);
  const [breakers, setBreakers] = useState<CircuitBreakerItem[]>([]);
  const [dlqJobs, setDlqJobs] = useState<DeadLetterJob[]>([]);
  const [errors, setErrors] = useState<ReliabilityErrorEvent[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  // Simulation form
  const [depKey, setDepKey] = useState("sim_crm_webhook");
  const [opName, setOpName] = useState("dispatch_sync_event");
  const [scenario, setScenario] = useState<
    "TRANSIENT_RECOVER" | "ALWAYS_FAIL" | "TIMEOUT" | "NON_IDEMPOTENT_FAIL"
  >("TRANSIENT_RECOVER");
  const [isIdempotent, setIsIdempotent] = useState(true);
  const [simResult, setSimResult] = useState<ReliabilitySimulatePolicyResult | null>(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [ovRes, cbRes, dlqRes, errRes] = await Promise.all([
        apiRequest<ReliabilityOverview>("/reliability/overview"),
        apiRequest<{ items: CircuitBreakerItem[] }>("/reliability/circuit-breakers"),
        apiRequest<{ items: DeadLetterJob[] }>("/reliability/dlq"),
        apiRequest<{ items: ReliabilityErrorEvent[] }>("/reliability/errors"),
      ]);
      setOverview(ovRes.data);
      setBreakers(cbRes.data.items);
      setDlqJobs(dlqRes.data.items);
      setErrors(errRes.data.items);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load Reliability Center.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  async function handleSimulate(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setSuccess(null);
    try {
      const res = await apiRequest<ReliabilitySimulatePolicyResult>("/reliability/simulate-policy", {
        method: "POST",
        body: JSON.stringify({
          workspace_id: activeWorkspace?.id ?? null,
          dependency_key: depKey,
          operation_name: opName,
          scenario,
          is_idempotent: scenario === "NON_IDEMPOTENT_FAIL" ? false : isIdempotent,
          max_attempts: 3,
          timeout_seconds: 0.15,
          failure_threshold: 3,
          recovery_timeout_seconds: 30,
        }),
      });
      setSimResult(res.data);
      setSuccess(`Policy simulation finished (${res.data.detail})`);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to run reliability simulation.");
    } finally {
      setBusy(false);
    }
  }

  async function handleResetBreaker(dependencyKey: string) {
    setBusy(true);
    setError(null);
    setSuccess(null);
    try {
      await apiRequest<CircuitBreakerItem>(
        `/reliability/circuit-breakers/${encodeURIComponent(dependencyKey)}/reset`,
        { method: "POST" }
      );
      setSuccess(`Circuit breaker '${dependencyKey}' reset to CLOSED.`);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to reset circuit breaker.");
    } finally {
      setBusy(false);
    }
  }

  async function handleRetryDlq(jobId: string) {
    setBusy(true);
    setError(null);
    setSuccess(null);
    try {
      await apiRequest<DeadLetterJob>(`/reliability/dlq/${jobId}/retry`, {
        method: "POST",
        body: JSON.stringify({ simulate_recovery: true, note: "Operator safe retry from UI" }),
      });
      setSuccess("Dead-letter job safely retried and resolved.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to retry DLQ job.");
    } finally {
      setBusy(false);
    }
  }

  async function handleDiscardDlq(jobId: string) {
    setBusy(true);
    setError(null);
    setSuccess(null);
    try {
      await apiRequest<DeadLetterJob>(`/reliability/dlq/${jobId}/discard`, {
        method: "POST",
        body: JSON.stringify({ reason: "Discarded after operator inspection" }),
      });
      setSuccess("Dead-letter job discarded.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to discard DLQ job.");
    } finally {
      setBusy(false);
    }
  }

  if (loading) return <LoadingState label={tx("Loading Reliability & Error Handling Center...", "Dayanıklılık ve Hata Yönetimi Merkezi yükleniyor...")} />;

  const openDlq = overview?.dlq_by_status?.OPEN ?? 0;
  const openCb = overview?.circuit_breakers_by_state?.OPEN ?? 0;
  const totalErr = Object.values(overview?.errors_by_category ?? {}).reduce((a, b) => a + b, 0);

  return (
    <div className="page-container">
      <div className="page-header">
        <div>
          <h1>{t("page.reliability.title")}</h1>
          <p className="muted">
            {t("page.reliability.subtitle")}
          </p>
        </div>
        <ModeBadge mode="SIMULATION" />
      </div>

      <ErrorBanner error={error} onDismiss={() => setError(null)} />
      <SuccessBanner message={success} />

      <div className="kpi-strip">
        <div className="kpi-card accent-amber">
          <div className="kpi-label">{tx("Open Dead-Letter Jobs", "Açık Ölü Mektup (DLQ) İşleri")}</div>
          <div className="kpi-value">{openDlq}</div>
          <div className="kpi-meta">
            MEASURED · {dlqJobs.length} {tx("total tracked jobs", "toplam izlenen iş")}
          </div>
        </div>
        <div className="kpi-card accent-magenta">
          <div className="kpi-label">{tx("Open Circuit Breakers", "Açık Devre Kesiciler")}</div>
          <div className="kpi-value">{openCb}</div>
          <div className="kpi-meta">
            MEASURED · {breakers.length} {tx("registered dependencies", "kayıtlı bağımlılık")}
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">{tx("Classified Error Events", "Sınıflandırılmış Hata Olayları")}</div>
          <div className="kpi-value">{totalErr}</div>
          <div className="kpi-meta">
            MEASURED · {tx("Redacted & correlation-traced", "Redakte ve korelasyon izli")}
          </div>
        </div>
      </div>

      {hasPermission("reliability:manage") && (
        <section className="card" style={{ marginTop: 16 }}>
          <h2>{tx("Resilience Policy Simulator (Local Safe Simulation)", "Dayanıklılık Politikası Simülatörü (Yerel Güvenli Simülasyon)")}</h2>
          <form onSubmit={handleSimulate} className="form-stack">
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 12 }}>
              <label>
                {tx("Dependency Key", "Bağımlılık Anahtarı")}
                <input className="input" value={depKey} onChange={(e) => setDepKey(e.target.value)} required />
              </label>
              <label>
                {tx("Operation Name", "Operasyon Adı")}
                <input className="input" value={opName} onChange={(e) => setOpName(e.target.value)} required />
              </label>
              <label>
                {tx("Scenario", "Senaryo")}
                <select
                  className="select"
                  value={scenario}
                  onChange={(e) =>
                    setScenario(
                      e.target.value as
                        | "TRANSIENT_RECOVER"
                        | "ALWAYS_FAIL"
                        | "TIMEOUT"
                        | "NON_IDEMPOTENT_FAIL"
                    )
                  }
                >
                  <option value="TRANSIENT_RECOVER">{tx("Transient Error -> Backoff Recovery", "Geçici Hata -> Geri Çekilme Kurtarma")}</option>
                  <option value="ALWAYS_FAIL">{tx("Persistent Failure -> Exhaust Retries & DLQ", "Kalıcı Hata -> Denemeleri Tüket ve DLQ")}</option>
                  <option value="TIMEOUT">{tx("Timeout -> Classify & Open Circuit", "Zaman Aşımı -> Sınıflandır ve Devreyi Aç")}</option>
                  <option value="NON_IDEMPOTENT_FAIL">{tx("Non-Idempotent Failure -> Refuse Blind Retry", "Tekrarlanamaz Hata -> Kör Yeniden Denemeyi Reddet")}</option>
                </select>
              </label>
            </div>
            <label style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <input
                type="checkbox"
                checked={scenario === "NON_IDEMPOTENT_FAIL" ? false : isIdempotent}
                disabled={scenario === "NON_IDEMPOTENT_FAIL"}
                onChange={(e) => setIsIdempotent(e.target.checked)}
              />
              <span>{tx("Operation is idempotent (safe for automatic & manual retry)", "Operasyon tekrarlanabilir (otomatik ve manuel yeniden deneme için güvenli)")}</span>
            </label>
            <div>
              <button type="submit" className="btn btn-primary" disabled={busy}>
                {busy ? tx("Simulating...", "Simüle ediliyor...") : tx("Run Policy Simulation", "Politika Simülasyonunu Çalıştır")}
              </button>
            </div>
          </form>
          {simResult && (
            <div style={{ marginTop: 12, fontSize: 13 }}>
              <strong>{tx("Result:", "Sonuç:")}</strong> {simResult.succeeded ? "SUCCEEDED" : "FAILED"} | {tx("Attempts:", "Denemeler:")}{" "}
              <strong>{simResult.attempts_made}</strong> | {tx("Circuit:", "Devre:")} <strong>{simResult.circuit_state}</strong> |{" "}
              {tx("Backoff schedule (ms):", "Geri çekilme (ms):")} <code>{JSON.stringify(simResult.backoff_ms_schedule)}</code> | {tx("Correlation:", "Korelasyon:")}{" "}
              <code>{simResult.correlation_id}</code>
              {simResult.dlq_job_id ? ` | DLQ Job: ${simResult.dlq_job_id}` : ""}
            </div>
          )}
        </section>
      )}

      <section className="card" style={{ marginTop: 16 }}>
        <h2>{tx(`Circuit Breakers (${breakers.length})`, `Devre Kesiciler (${breakers.length})`)}</h2>
        {breakers.length === 0 ? (
          <EmptyState
            title={tx("No circuit breakers recorded yet", "Henüz devre kesici kaydı yok")}
            description={tx("Circuit breaker states appear automatically as protected dependencies execute.", "Korumalı bağımlılıklar çalıştıkça devre kesici durumları otomatik görünür.")}
          />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>{tx("Dependency", "Bağımlılık")}</th>
                  <th>{tx("State", "Durum")}</th>
                  <th>{tx("Failures / Threshold", "Hata / Eşik")}</th>
                  <th>{tx("Recovery (s)", "Kurtarma (sn)")}</th>
                  <th>{tx("Last Error", "Son Hata")}</th>
                  <th>{t("common.actions")}</th>
                </tr>
              </thead>
              <tbody>
                {breakers.map((cb) => (
                  <tr key={cb.id}>
                    <td className="mono">{cb.dependency_key}</td>
                    <td>
                      <strong>{cb.state}</strong>
                    </td>
                    <td className="mono">
                      {cb.failure_count} / {cb.failure_threshold}
                    </td>
                    <td className="mono">{cb.recovery_timeout_seconds}</td>
                    <td>{cb.last_error ?? "—"}</td>
                    <td>
                      {hasPermission("reliability:manage") && cb.state !== "CLOSED" ? (
                        <button
                          type="button"
                          className="btn"
                          disabled={busy}
                          onClick={() => void handleResetBreaker(cb.dependency_key)}
                        >
                          {tx("Reset to CLOSED", "CLOSED Durumuna Sıfırla")}
                        </button>
                      ) : (
                        <span className="muted">—</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="card" style={{ marginTop: 16 }}>
        <h2>{tx(`Dead-Letter Queue (DLQ) (${dlqJobs.length})`, `Ölü Mektup Kuyruğu (DLQ) (${dlqJobs.length})`)}</h2>
        {dlqJobs.length === 0 ? (
          <EmptyState
            title={tx("Dead-letter queue is empty", "Ölü mektup kuyruğu boş")}
            description={tx("Exhausted or non-idempotent failed operations are captured here for safe inspection.", "Tükenen veya tekrarlanamaz başarısız işlemler güvenli inceleme için burada yakalanır.")}
          />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>{tx("Dependency / Operation", "Bağımlılık / Operasyon")}</th>
                  <th>{t("common.status")}</th>
                  <th>{tx("Category", "Kategori")}</th>
                  <th>{tx("Idempotent", "Tekrarlanabilir")}</th>
                  <th>{tx("Retries", "Deneme")}</th>
                  <th>{tx("Last Error", "Son Hata")}</th>
                  <th>{t("common.actions")}</th>
                </tr>
              </thead>
              <tbody>
                {dlqJobs.map((job) => (
                  <tr key={job.id}>
                    <td>
                      <div className="mono">{job.dependency_key}</div>
                      <div style={{ fontSize: 12, color: "var(--text-muted)" }}>{job.operation_name}</div>
                    </td>
                    <td>
                      <strong>{job.status}</strong>
                    </td>
                    <td>{job.error_category}</td>
                    <td>{job.is_idempotent ? tx("YES", "EVET") : tx("NO (Retry Guarded)", "HAYIR (Yeniden Deneme Korumalı)")}</td>
                    <td className="mono">
                      {job.retry_count}/{job.max_retries}
                    </td>
                    <td>{job.last_error}</td>
                    <td>
                      {hasPermission("reliability:manage") && job.status === "OPEN" ? (
                        <div style={{ display: "flex", gap: 6 }}>
                          <button
                            type="button"
                            className="btn btn-primary"
                            disabled={busy || !job.is_idempotent}
                            title={
                              job.is_idempotent
                                ? tx("Safely retry idempotent DLQ job", "Tekrarlanabilir DLQ işini güvenle yeniden dene")
                                : tx("Blocked: non-idempotent job cannot be blindly retried", "Engelli: tekrarlanamaz iş körü körüne yeniden denenemez")
                            }
                            onClick={() => void handleRetryDlq(job.id)}
                          >
                            {tx("Safe Retry", "Güvenli Yeniden Dene")}
                          </button>
                          <button
                            type="button"
                            className="btn"
                            disabled={busy}
                            onClick={() => void handleDiscardDlq(job.id)}
                          >
                            {tx("Discard", "Yok Say")}
                          </button>
                        </div>
                      ) : (
                        <span className="muted">{job.status}</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="card" style={{ marginTop: 16 }}>
        <h2>{tx(`Recent Classified Error Events (${errors.length})`, `Son Sınıflandırılmış Hata Olayları (${errors.length})`)}</h2>
        {errors.length === 0 ? (
          <EmptyState title={tx("No error events recorded", "Kayıtlı hata olayı yok")} description={tx("Error events appear here with correlation IDs and redacted messages.", "Hata olayları korelasyon kimlikleri ve redakte edilmiş mesajlarla burada görünür.")} />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>{tx("Correlation ID", "Korelasyon ID")}</th>
                  <th>{tx("Dependency / Operation", "Bağımlılık / Operasyon")}</th>
                  <th>{tx("Category", "Kategori")}</th>
                  <th>{tx("Severity", "Önem")}</th>
                  <th>{tx("Attempt", "Deneme")}</th>
                  <th>{tx("Message (Redacted)", "Mesaj (Redakte)")}</th>
                </tr>
              </thead>
              <tbody>
                {errors.map((ev) => (
                  <tr key={ev.id}>
                    <td className="mono">{ev.correlation_id.slice(0, 12)}</td>
                    <td className="mono">
                      {ev.dependency_key} · {ev.operation_name}
                    </td>
                    <td>{ev.error_category}</td>
                    <td>{ev.severity}</td>
                    <td className="mono">
                      {ev.attempt_number}/{ev.max_attempts}
                    </td>
                    <td>{ev.message_redacted}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
