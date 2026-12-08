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
  NotificationDelivery,
  NotificationItem,
  NotificationPreference,
} from "../../shared/types/api";

export function NotificationsPage() {
  const { activeWorkspace, hasPermission } = useAuth();
  const [items, setItems] = useState<NotificationItem[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [deliveries, setDeliveries] = useState<NotificationDelivery[]>([]);
  const [prefs, setPrefs] = useState<NotificationPreference | null>(null);
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Manual dispatch form (for managers)
  const [title, setTitle] = useState("Operations status update");
  const [body, setBody] = useState("Review pending communication approvals.");
  const [channel, setChannel] = useState<"IN_APP" | "EMAIL" | "VOICE_ALERT">("IN_APP");

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [listRes, prefRes, delRes] = await Promise.all([
        apiRequest<{ items: NotificationItem[]; unread_count: number; total: number }>(
          `/notifications?unread_only=${String(unreadOnly)}`
        ),
        apiRequest<NotificationPreference>("/notifications/preferences"),
        apiRequest<{ items: NotificationDelivery[] }>("/notifications/deliveries"),
      ]);
      setItems(listRes.data.items);
      setUnreadCount(listRes.data.unread_count);
      setPrefs(prefRes.data);
      setDeliveries(delRes.data.items);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load Notification Center.");
    } finally {
      setLoading(false);
    }
  }, [unreadOnly]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  async function handleMarkRead(id: string) {
    setError(null);
    try {
      await apiRequest(`/notifications/${id}/read`, { method: "POST" });
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to mark notification read.");
    }
  }

  async function handleMarkAllRead() {
    setError(null);
    try {
      await apiRequest("/notifications/read-all", { method: "POST" });
      setNotice("All notifications marked as read.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to mark all read.");
    }
  }

  async function handleSavePrefs(e: React.FormEvent) {
    e.preventDefault();
    if (!prefs) return;
    setError(null);
    try {
      const res = await apiRequest<NotificationPreference>("/notifications/preferences", {
        method: "PUT",
        body: JSON.stringify({
          in_app_enabled: prefs.in_app_enabled,
          webhook_enabled: prefs.webhook_enabled,
          email_enabled: prefs.email_enabled,
          whatsapp_enabled: prefs.whatsapp_enabled,
          voice_alerts_enabled: prefs.voice_alerts_enabled,
          email_address: prefs.email_address,
        }),
      });
      setPrefs(res.data);
      setNotice("Notification preferences saved.");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to update preferences.");
    }
  }

  async function handleDispatch(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      await apiRequest("/notifications/dispatch", {
        method: "POST",
        body: JSON.stringify({
          workspace_id: activeWorkspace?.id ?? null,
          category: "OPERATIONS",
          severity: "INFO",
          title,
          body,
          channels: [channel],
        }),
      });
      setNotice("Notification dispatched.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to dispatch notification.");
    }
  }

  async function handleRetryDelivery(id: string) {
    setError(null);
    try {
      await apiRequest(`/notifications/deliveries/${id}/retry`, { method: "POST" });
      setNotice("Delivery retried.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to retry delivery.");
    }
  }

  if (loading) return <LoadingState label="Loading Omnichannel Notification Center..." />;

  return (
    <div className="page-container">
      <div className="page-header">
        <div>
          <h1>Omnichannel Notification Center</h1>
          <p className="muted">
            Unified in-app, webhook, email (SIMULATION), WhatsApp, and voice alert inbox wired directly to workflow automation and communication hubs.
          </p>
        </div>
        <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
          <span>Unread: <strong>{unreadCount}</strong></span>
          <ModeBadge mode="SIMULATION" />
        </div>
      </div>

      {error && <ErrorBanner error={error} />}
      {notice && <div className="card" style={{ borderLeft: "4px solid #16a34a" }}>{notice}</div>}

      <section className="card">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
          <h2>Inbox ({items.length})</h2>
          <div style={{ display: "flex", gap: 8 }}>
            <label style={{ display: "flex", gap: 6, alignItems: "center" }}>
              <input
                type="checkbox"
                checked={unreadOnly}
                onChange={(e) => setUnreadOnly(e.target.checked)}
              />
              Unread only
            </label>
            <button type="button" onClick={() => void handleMarkAllRead()}>Mark All Read</button>
          </div>
        </div>

        {items.length === 0 ? (
          <EmptyState title="Inbox clear" description="Notifications from workflows, WhatsApp approvals, and voice handoffs will appear here." />
        ) : (
          <table className="data-table">
            <thead>
              <tr>
                <th>Severity</th>
                <th>Category</th>
                <th>Title &amp; Message</th>
                <th>Source</th>
                <th>State</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {items.map((n) => (
                <tr key={n.id}>
                  <td><strong>{n.severity}</strong></td>
                  <td>{n.category}</td>
                  <td>
                    <div><strong>{n.title}</strong></div>
                    <div className="muted">{n.body}</div>
                  </td>
                  <td>{n.source_module}</td>
                  <td>{n.is_read ? "Read" : "Unread"}</td>
                  <td>
                    {!n.is_read && (
                      <button type="button" onClick={() => void handleMarkRead(n.id)}>Mark Read</button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16, marginTop: 16 }}>
        {prefs && (
          <section className="card">
            <h2>My Channel Preferences</h2>
            <form onSubmit={handleSavePrefs} className="form-stack">
              <label style={{ display: "flex", gap: 8 }}>
                <input
                  type="checkbox"
                  checked={prefs.in_app_enabled}
                  onChange={(e) => setPrefs({ ...prefs, in_app_enabled: e.target.checked })}
                />
                In-App Inbox
              </label>
              <label style={{ display: "flex", gap: 8 }}>
                <input
                  type="checkbox"
                  checked={prefs.webhook_enabled}
                  onChange={(e) => setPrefs({ ...prefs, webhook_enabled: e.target.checked })}
                />
                Webhook Channel
              </label>
              <label style={{ display: "flex", gap: 8 }}>
                <input
                  type="checkbox"
                  checked={prefs.email_enabled}
                  onChange={(e) => setPrefs({ ...prefs, email_enabled: e.target.checked })}
                />
                Email Channel (SIMULATION locally)
              </label>
              <label style={{ display: "flex", gap: 8 }}>
                <input
                  type="checkbox"
                  checked={prefs.whatsapp_enabled}
                  onChange={(e) => setPrefs({ ...prefs, whatsapp_enabled: e.target.checked })}
                />
                WhatsApp Alerts
              </label>
              <label style={{ display: "flex", gap: 8 }}>
                <input
                  type="checkbox"
                  checked={prefs.voice_alerts_enabled}
                  onChange={(e) => setPrefs({ ...prefs, voice_alerts_enabled: e.target.checked })}
                />
                Voice Handoff Alerts
              </label>
              <label>
                Email Address
                <input
                  value={prefs.email_address ?? ""}
                  onChange={(e) => setPrefs({ ...prefs, email_address: e.target.value })}
                  placeholder="ops@company.local"
                />
              </label>
              <button type="submit" className="btn-primary">Save Preferences</button>
            </form>
          </section>
        )}

        {hasPermission("notifications:manage") && (
          <section className="card">
            <h2>Dispatch Notification</h2>
            <form onSubmit={handleDispatch} className="form-stack">
              <label>
                Title
                <input value={title} onChange={(e) => setTitle(e.target.value)} required />
              </label>
              <label>
                Body
                <input value={body} onChange={(e) => setBody(e.target.value)} required />
              </label>
              <label>
                Channel
                <select
                  value={channel}
                  onChange={(e) => setChannel(e.target.value as "IN_APP" | "EMAIL" | "VOICE_ALERT")}
                >
                  <option value="IN_APP">IN_APP</option>
                  <option value="EMAIL">EMAIL (SIMULATION)</option>
                  <option value="VOICE_ALERT">VOICE_ALERT</option>
                </select>
              </label>
              <button type="submit" className="btn-primary">Send Notification</button>
            </form>
          </section>
        )}
      </div>

      <section className="card" style={{ marginTop: 16 }}>
        <h2>Channel Delivery &amp; Retry Log ({deliveries.length})</h2>
        {deliveries.length === 0 ? (
          <EmptyState title="No delivery records" description="Channel delivery statuses and retries appear here." />
        ) : (
          <table className="data-table">
            <thead>
              <tr>
                <th>Channel</th>
                <th>Target</th>
                <th>Status</th>
                <th>Attempts</th>
                <th>Mode</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {deliveries.map((d) => (
                <tr key={d.id}>
                  <td>{d.channel}</td>
                  <td>{d.target_address}</td>
                  <td>{d.status}</td>
                  <td>{d.attempt_count}/{d.max_attempts}</td>
                  <td><ModeBadge mode={d.execution_mode} /></td>
                  <td>
                    {d.status === "FAILED" && hasPermission("notifications:manage") && (
                      <button type="button" onClick={() => void handleRetryDelivery(d.id)}>Retry</button>
                    )}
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
