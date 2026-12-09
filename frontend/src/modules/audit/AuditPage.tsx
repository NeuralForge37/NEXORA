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
import type { AuditLogEntry, AuditVerifyResult } from "../../shared/types/api";

export function AuditPage() {
  const { hasPermission } = useAuth();
  const { t, tx } = useLocale();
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
      setError(err instanceof ApiError ? err.message : tx("Failed to load audit logs.", "Denetim kayıtları yüklenemedi."));
    } finally {
      setLoading(false);
    }
  }, [tx]);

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
      setError(err instanceof ApiError ? err.message : tx("Chain verification failed.", "Zincir doğrulaması başarısız oldu."));
    } finally {
      setVerifying(false);
    }
  }

  return (
    <>
      <div className="page-header">
        <div>
          <h1>{t("page.audit.title")}</h1>
          <p className="page-subtitle">
            {t("page.audit.subtitle")}
          </p>
        </div>
        {hasPermission("audit:verify") && (
          <button
            type="button"
            className="btn btn-primary"
            disabled={verifying}
            onClick={() => void handleVerifyChain()}
          >
            {verifying ? t("audit.verifying") : t("audit.verifyChain")}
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
              ? tx(
                  `Hash chain intact: ${verifyResult.checked_count} records verified (latest sequence #${verifyResult.latest_sequence}).`,
                  `Özet zinciri sağlam: ${verifyResult.checked_count} kayıt doğrulandı (son sıra #${verifyResult.latest_sequence}).`
                )
              : tx(
                  `Chain integrity failure at sequence #${verifyResult.broken_at_sequence}: ${verifyResult.reason}`,
                  `Sıra #${verifyResult.broken_at_sequence} noktasında zincir bütünlüğü hatası: ${verifyResult.reason}`
                )}
          </span>
        </div>
      )}

      {loading ? (
        <LoadingState />
      ) : logs.length === 0 ? (
        <EmptyState title={t("audit.noEventsTitle")} description={t("audit.noEventsDesc")} />
      ) : (
        <section className="card">
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>#</th>
                  <th>{t("common.time")}</th>
                  <th>{tx("Actor", "Aktör")}</th>
                  <th>{tx("Action", "İşlem")}</th>
                  <th>{tx("Resource", "Kaynak")}</th>
                  <th>{tx("Outcome", "Sonuç")}</th>
                  <th>{t("common.mode")}</th>
                  <th>{tx("Hash (prefix)", "Özet (önek)")}</th>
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
