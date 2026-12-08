import { useCallback, useEffect, useState } from "react";
import { useAuth } from "../../app/AuthContext";
import { apiRequest, ApiError } from "../../shared/api/client";
import {
  EmptyState,
  ErrorBanner,
  LoadingState,
  ModeBadge,
} from "../../shared/components/StatusWidgets";
import type { AuditLogEntry, AuditVerifyResult } from "../../shared/types/api";

export function AuditPage() {
  const { hasPermission } = useAuth();
  const [logs, setLogs] = useState<AuditLogEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [verifying, setVerifying] = useState(false);
  const [verifyResult, setVerifyResult] = useState<AuditVerifyResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadLogs = useCallback(async () => {
    setLoading(true);
    try {
      const res = await apiRequest<AuditLogEntry[]>("/audit/logs?page_size=50");
      setLogs(res.data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load audit logs.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadLogs();
  }, [loadLogs]);

  async function handleVerifyChain() {
    setError(null);
    setVerifying(true);
    try {
      const res = await apiRequest<AuditVerifyResult>("/audit/verify-chain");
      setVerifyResult(res.data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Chain verification failed.");
    } finally {
      setVerifying(false);
    }
  }

  return (
    <>
      <div className="page-header">
        <div>
          <h1>Audit Trail</h1>
          <p className="page-subtitle">
            Append-only, secret-redacted, SHA-256 hash-chained security and operational log.
          </p>
        </div>
        {hasPermission("audit:verify") && (
          <button
            type="button"
            className="btn btn-primary"
            disabled={verifying}
            onClick={() => void handleVerifyChain()}
          >
            {verifying ? "Verifying..." : "Verify Hash Chain"}
          </button>
        )}
      </div>

      <ErrorBanner error={error} onDismiss={() => setError(null)} />

      {verifyResult && (
        <div
          className={`alert ${verifyResult.valid ? "alert-success" : "alert-error"}`}
          role="status"
        >
          <span>
            {verifyResult.valid
              ? `Hash chain intact: ${verifyResult.checked_count} records verified (latest sequence #${verifyResult.latest_sequence}).`
              : `Chain integrity failure at sequence #${verifyResult.broken_at_sequence}: ${verifyResult.reason}`}
          </span>
        </div>
      )}

      {loading ? (
        <LoadingState label="Loading audit trail..." />
      ) : logs.length === 0 ? (
        <EmptyState title="No audit events" description="Security and workspace events will appear here." />
      ) : (
        <section className="card">
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>#</th>
                  <th>Time</th>
                  <th>Actor</th>
                  <th>Action</th>
                  <th>Resource</th>
                  <th>Outcome</th>
                  <th>Mode</th>
                  <th>Hash (prefix)</th>
                </tr>
              </thead>
              <tbody>
                {logs.map((row) => (
                  <tr key={row.id}>
                    <td className="mono">{row.sequence_number}</td>
                    <td>{new Date(row.created_at).toLocaleString()}</td>
                    <td>{row.actor_email ?? row.actor_user_id ?? "system"}</td>
                    <td className="mono">{row.action}</td>
                    <td className="mono">
                      {row.resource_type}
                      {row.resource_id ? `:${row.resource_id.slice(0, 8)}` : ""}
                    </td>
                    <td>
                      <span
                        className={`badge ${
                          row.outcome === "SUCCESS" ? "badge-live" : "badge-neutral"
                        }`}
                      >
                        {row.outcome}
                      </span>
                    </td>
                    <td>
                      <ModeBadge mode={row.execution_mode} />
                    </td>
                    <td className="mono">{row.record_hash.slice(0, 12)}...</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </>
  );
}
