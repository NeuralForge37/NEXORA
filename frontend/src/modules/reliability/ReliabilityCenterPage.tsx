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
import type {
  CircuitBreakerItem,
  DeadLetterJob,
  ReliabilityErrorEvent,
  ReliabilityOverview,
  ReliabilitySimulatePolicyResult,
} from "../../shared/types/api";

export function ReliabilityCenterPage() {
  const { activeWorkspace, hasPermission } = useAuth();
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

  if (loading) return <LoadingState label="Loading Reliability & Error Handling Center..." />;

  const openDlq = overview?.dlq_by_status?.OPEN ?? 0;
  const openCb = overview?.circuit_breakers_by_state?.OPEN ?? 0;
  const totalErr = Object.values(overview?.errors_by_category ?? {}).reduce((a, b) => a + b, 0);

  return (
    <div className="page-container">
      <div className="page-header">
        <div>
          <h1>Reliability &amp; Error Handling Center</h1>
          <p className="muted">
            Module 17 — Bounded retry policies, circuit breakers, idempotency-guarded Dead-Letter Queue (DLQ), and correlation-traced error events.
          </p>
        </div>
        <ModeBadge mode="SIMULATION" />
      </div>

      <ErrorBanner error={error} onDismiss={() => setError(null)} />
      <SuccessBanner message={success} />

      <div className="grid-cards">
        <div className="card">
          <div style={{ color: "var(--text-secondary)", fontSize: 12 }}>Open Dead-Letter Jobs</div>
          <div style={{ fontSize: 28, fontWeight: 700 }}>{openDlq}</div>
          <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
            MEASURED · {dlqJobs.length} total tracked jobs
          </div>
        </div>
        <div className="card">
          <div style={{ color: "var(--text-secondary)", fontSize: 12 }}>Open Circuit Breakers</div>
          <div style={{ fontSize: 28, fontWeight: 700 }}>{openCb}</div>
          <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
            MEASURED · {breakers.length} registered dependencies
          </div>
        </div>
        <div className="card">
          <div style={{ color: "var(--text-secondary)", fontSize: 12 }}>Classified Error Events</div>
          <div style={{ fontSize: 28, fontWeight: 700 }}>{totalErr}</div>
          <div style={{ fontSize: 12, color: "var(--text-muted)" }}>
            MEASURED · Redacted &amp; correlation-traced
          </div>
        </div>
      </div>

      {hasPermission("reliability:manage") && (
        <section className="card" style={{ marginTop: 16 }}>
          <h2>Resilience Policy Simulator (Local Safe Simulation)</h2>
          <form onSubmit={handleSimulate} className="form-stack">
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 12 }}>
              <label>
                Dependency Key
                <input className="input" value={depKey} onChange={(e) => setDepKey(e.target.value)} required />
              </label>
              <label>
                Operation Name
                <input className="input" value={opName} onChange={(e) => setOpName(e.target.value)} required />
              </label>
              <label>
                Scenario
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
                  <option value="TRANSIENT_RECOVER">Transient Error -&gt; Backoff Recovery</option>
                  <option value="ALWAYS_FAIL">Persistent Failure -&gt; Exhaust Retries &amp; DLQ</option>
                  <option value="TIMEOUT">Timeout -&gt; Classify &amp; Open Circuit</option>
                  <option value="NON_IDEMPOTENT_FAIL">Non-Idempotent Failure -&gt; Refuse Blind Retry</option>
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
              <span>Operation is idempotent (safe for automatic &amp; manual retry)</span>
            </label>
            <div>
              <button type="submit" className="btn btn-primary" disabled={busy}>
                {busy ? "Simulating..." : "Run Policy Simulation"}
              </button>
            </div>
          </form>
          {simResult && (
            <div style={{ marginTop: 12, fontSize: 13 }}>
              <strong>Result:</strong> {simResult.succeeded ? "SUCCEEDED" : "FAILED"} | Attempts:{" "}
              <strong>{simResult.attempts_made}</strong> | Circuit: <strong>{simResult.circuit_state}</strong> |{" "}
              Backoff schedule (ms): <code>{JSON.stringify(simResult.backoff_ms_schedule)}</code> | Correlation:{" "}
              <code>{simResult.correlation_id}</code>
              {simResult.dlq_job_id ? ` | DLQ Job: ${simResult.dlq_job_id}` : ""}
            </div>
          )}
        </section>
      )}

      <section className="card" style={{ marginTop: 16 }}>
        <h2>Circuit Breakers ({breakers.length})</h2>
        {breakers.length === 0 ? (
          <EmptyState
            title="No circuit breakers recorded yet"
            description="Circuit breaker states appear automatically as protected dependencies execute."
          />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Dependency</th>
                  <th>State</th>
                  <th>Failures / Threshold</th>
                  <th>Recovery (s)</th>
                  <th>Last Error</th>
                  <th>Action</th>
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
                          Reset to CLOSED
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
        <h2>Dead-Letter Queue (DLQ) ({dlqJobs.length})</h2>
        {dlqJobs.length === 0 ? (
          <EmptyState
            title="Dead-letter queue is empty"
            description="Exhausted or non-idempotent failed operations are captured here for safe inspection."
          />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Dependency / Operation</th>
                  <th>Status</th>
                  <th>Category</th>
                  <th>Idempotent</th>
                  <th>Retries</th>
                  <th>Last Error</th>
                  <th>Actions</th>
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
                    <td>{job.is_idempotent ? "YES" : "NO (Retry Guarded)"}</td>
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
                                ? "Safely retry idempotent DLQ job"
                                : "Blocked: non-idempotent job cannot be blindly retried"
                            }
                            onClick={() => void handleRetryDlq(job.id)}
                          >
                            Safe Retry
                          </button>
                          <button
                            type="button"
                            className="btn"
                            disabled={busy}
                            onClick={() => void handleDiscardDlq(job.id)}
                          >
                            Discard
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
        <h2>Recent Classified Error Events ({errors.length})</h2>
        {errors.length === 0 ? (
          <EmptyState title="No error events recorded" description="Error events appear here with correlation IDs and redacted messages." />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Correlation ID</th>
                  <th>Dependency / Operation</th>
                  <th>Category</th>
                  <th>Severity</th>
                  <th>Attempt</th>
                  <th>Message (Redacted)</th>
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
