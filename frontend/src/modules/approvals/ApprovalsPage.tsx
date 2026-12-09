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
import type { UnifiedApprovalItem } from "../../shared/types/api";

export function ApprovalsPage() {
  const { activeWorkspace, hasPermission } = useAuth();
  const { t, tx } = useLocale();
  const [items, setItems] = useState<UnifiedApprovalItem[]>([]);
  const [counts, setCounts] = useState<Record<string, number>>({});
  const [selected, setSelected] = useState<UnifiedApprovalItem | null>(null);
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Manual high-risk request form
  const [title, setTitle] = useState("Approve high-impact CRM export");
  const [actionType, setActionType] = useState("bulk_crm_export");
  const [riskLevel, setRiskLevel] = useState<"MEDIUM" | "HIGH" | "CRITICAL">("HIGH");

  const loadQueue = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const qs = statusFilter !== "ALL" ? `?status_filter=${statusFilter}` : "";
      const res = await apiRequest<{
        items: UnifiedApprovalItem[];
        counts_by_status: Record<string, number>;
      }>(`/approvals${qs}`);
      setItems(res.data.items);
      setCounts(res.data.counts_by_status);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load approval queue.");
    } finally {
      setLoading(false);
    }
  }, [statusFilter]);

  useEffect(() => {
    void loadQueue();
  }, [loadQueue]);

  async function inspectApproval(id: string) {
    setError(null);
    try {
      const res = await apiRequest<UnifiedApprovalItem>(`/approvals/${id}`);
      setSelected(res.data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to inspect approval.");
    }
  }

  async function handleCreateManual(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      const res = await apiRequest<UnifiedApprovalItem>("/approvals", {
        method: "POST",
        body: JSON.stringify({
          workspace_id: activeWorkspace?.id ?? null,
          source_module: "manual_high_risk",
          source_entity_type: "manual_operation",
          source_entity_id: `op-${Date.now()}`,
          action_type: actionType,
          title,
          description: "Submitted via Unified Human Approval Center",
          risk_level: riskLevel,
          payload: { action: actionType },
          prevent_self_approval: true,
        }),
      });
      setSelected(res.data);
      setNotice("High-risk approval request registered.");
      await loadQueue();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to create approval request.");
    }
  }

  async function handleDecide(id: string, decision: "APPROVE" | "REJECT") {
    setError(null);
    setNotice(null);
    try {
      const res = await apiRequest<UnifiedApprovalItem>(`/approvals/${id}/decide`, {
        method: "POST",
        body: JSON.stringify({
          decision,
          reason: `${decision} via Unified Approval Center`,
        }),
      });
      setSelected(res.data);
      setNotice(`Approval ${res.data.status} (execution=${res.data.execution_status}).`);
      await loadQueue();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to submit approval decision.");
    }
  }

  async function handleEscalate(id: string) {
    setError(null);
    try {
      const res = await apiRequest<UnifiedApprovalItem>(`/approvals/${id}/escalate`, {
        method: "POST",
        body: JSON.stringify({ reason: "SLA escalation triggered from Approval Center" }),
      });
      setSelected(res.data);
      setNotice("Approval escalated and notification emitted.");
      await loadQueue();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to escalate approval.");
    }
  }

  async function handleCancel(id: string) {
    setError(null);
    try {
      const res = await apiRequest<UnifiedApprovalItem>(`/approvals/${id}/cancel`, {
        method: "POST",
        body: JSON.stringify({ reason: "Cancelled by operator" }),
      });
      setSelected(res.data);
      setNotice("Approval cancelled.");
      await loadQueue();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to cancel approval.");
    }
  }

  async function handleSweepExpired() {
    setError(null);
    try {
      const res = await apiRequest<{ expired_count: number }>("/approvals/sweep-expired", {
        method: "POST",
      });
      setNotice(`SLA sweep marked ${res.data.expired_count} overdue request(s) EXPIRED.`);
      await loadQueue();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to sweep expired approvals.");
    }
  }

  if (loading) return <LoadingState label={tx("Loading Unified Human Approval Center...", "Birleşik İnsan Onay Merkezi yükleniyor...")} />;

  return (
    <div className="page-container">
      <div className="page-header">
        <div>
          <h1>{t("page.approvals.title")}</h1>
          <p className="muted">
            {t("page.approvals.subtitle")}
          </p>
        </div>
        <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
          {hasPermission("approvals:escalate") && (
            <button type="button" className="btn" onClick={() => void handleSweepExpired()}>
              {tx("Sweep Expired", "Süresi Dolanları Temizle")}
            </button>
          )}
          <ModeBadge mode="TESTED" />
        </div>
      </div>

      {error && <ErrorBanner error={error} onDismiss={() => setError(null)} />}
      {notice && <div className="alert alert-success">{notice}</div>}

      <div style={{ display: "flex", gap: 8, marginBottom: 16, flexWrap: "wrap" }}>
        {["ALL", "PENDING", "APPROVED", "REJECTED", "EXPIRED", "CANCELLED", "CONSUMED"].map((st) => (
          <button
            key={st}
            type="button"
            className={`btn ${statusFilter === st ? "btn-primary" : ""}`}
            onClick={() => setStatusFilter(st)}
          >
            {st} {st !== "ALL" ? `(${counts[st] ?? 0})` : ""}
          </button>
        ))}
      </div>

      {hasPermission("approvals:create") && (
        <section className="card" style={{ marginBottom: 16 }}>
          <h2>{tx("Submit High-Risk Approval Request", "Yüksek Riskli Onay Talebi Gönder")}</h2>
          <form onSubmit={handleCreateManual} className="form-stack">
            <div style={{ display: "grid", gridTemplateColumns: "2fr 1fr 1fr", gap: 12 }}>
              <label>
                {tx("Title", "Başlık")}
                <input className="input" value={title} onChange={(e) => setTitle(e.target.value)} required />
              </label>
              <label>
                {tx("Action Type", "İşlem Türü")}
                <input className="input" value={actionType} onChange={(e) => setActionType(e.target.value)} required />
              </label>
              <label>
                {tx("Risk Level", "Risk Seviyesi")}
                <select
                  className="select"
                  value={riskLevel}
                  onChange={(e) => setRiskLevel(e.target.value as "MEDIUM" | "HIGH" | "CRITICAL")}
                >
                  <option value="MEDIUM">MEDIUM</option>
                  <option value="HIGH">HIGH</option>
                  <option value="CRITICAL">CRITICAL</option>
                </select>
              </label>
            </div>
            <button type="submit" className="btn btn-primary">{tx("Create Approval Request", "Onay Talebi Oluştur")}</button>
          </form>
        </section>
      )}

      <section className="card">
        <h2>{tx(`Approval Queue (${items.length})`, `Onay Kuyruğu (${items.length})`)}</h2>
        {items.length === 0 ? (
          <EmptyState title={tx("No approvals found", "Onay talebi bulunamadı")} description={tx("Approval requests from MCP, Workflows, WhatsApp, and Voice appear here.", "MCP, İş Akışları, WhatsApp ve Ses kanallarından gelen onay talepleri burada görünür.")} />
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>{tx("Source", "Kaynak")}</th>
                  <th>{tx("Title", "Başlık")}</th>
                  <th>{tx("Risk", "Risk")}</th>
                  <th>{t("common.status")}</th>
                  <th>{tx("Self-Approval", "Öz Onay")}</th>
                  <th>{t("common.actions")}</th>
                </tr>
              </thead>
              <tbody>
                {items.map((item) => (
                  <tr key={item.id}>
                    <td>{item.source_module}</td>
                    <td>
                      <strong>{item.title}</strong>
                      <div className="muted">{item.action_type}</div>
                    </td>
                    <td>{item.risk_level}</td>
                    <td><strong>{item.status}</strong></td>
                    <td>{item.prevent_self_approval ? tx("Blocked", "Engelli") : tx("Allowed", "İzinli")}</td>
                    <td style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                      <button type="button" className="btn" onClick={() => void inspectApproval(item.id)}>{t("common.details")}</button>
                      {item.status === "PENDING" && hasPermission("approvals:decide") && (
                        <>
                          <button type="button" className="btn btn-primary" onClick={() => void handleDecide(item.id, "APPROVE")}>
                            {tx("Approve", "Onayla")}
                          </button>
                          <button type="button" className="btn btn-danger" onClick={() => void handleDecide(item.id, "REJECT")}>
                            {tx("Reject", "Reddet")}
                          </button>
                        </>
                      )}
                      {item.status === "PENDING" && hasPermission("approvals:escalate") && (
                        <button type="button" className="btn" onClick={() => void handleEscalate(item.id)}>{tx("Escalate", "Yükselt")}</button>
                      )}
                      {item.status === "PENDING" && hasPermission("approvals:create") && (
                        <button type="button" className="btn" onClick={() => void handleCancel(item.id)}>{t("common.cancel")}</button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {selected && (
        <section className="card" style={{ marginTop: 16 }}>
          <h2>{tx("Approval History", "Onay Geçmişi")} — {selected.title}</h2>
          <p className="muted">
            ID: {selected.id} | {tx("Source:", "Kaynak:")} {selected.source_module} ({selected.source_entity_id}) | {tx("Payload SHA-256:", "İçerik SHA-256:")} <code>{selected.payload_sha256.slice(0, 16)}…</code> | {tx("Execution:", "Çalıştırma:")} {selected.execution_status}
          </p>
          <ul>
            {selected.events.map((ev) => (
              <li key={ev.id}>
                <strong>{ev.event_type}</strong> — {ev.note} ({new Date(ev.created_at).toLocaleString()})
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
