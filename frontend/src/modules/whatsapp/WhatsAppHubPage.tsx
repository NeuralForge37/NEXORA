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
  ExecutionMode,
  WhatsAppAccount,
  WhatsAppConsent,
  WhatsAppConversation,
  WhatsAppMessage,
  WhatsAppTemplate,
} from "../../shared/types/api";

export function WhatsAppHubPage() {
  const { activeWorkspace, hasPermission } = useAuth();
  const [accounts, setAccounts] = useState<WhatsAppAccount[]>([]);
  const [templates, setTemplates] = useState<WhatsAppTemplate[]>([]);
  const [consents, setConsents] = useState<WhatsAppConsent[]>([]);
  const [conversations, setConversations] = useState<WhatsAppConversation[]>([]);
  const [messages, setMessages] = useState<WhatsAppMessage[]>([]);
  const [selectedConvId, setSelectedConvId] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Create account form
  const [acctName, setAcctName] = useState("Support WhatsApp (Simulation)");
  const [phoneNumberId, setPhoneNumberId] = useState("106540352242922");
  const [wabaId, setWabaId] = useState("209876543210");
  const [displayPhone, setDisplayPhone] = useState("+15550783881");
  const [envMode, setEnvMode] = useState<ExecutionMode>("SIMULATION");
  const [requireApproval, setRequireApproval] = useState(true);

  // Inbound simulation form
  const [simAccountId, setSimAccountId] = useState("");
  const [simPhone, setSimPhone] = useState("+16505551234");
  const [simName, setSimName] = useState("Ada Customer");
  const [simText, setSimText] = useState("Hello, can I check my order status?");

  // Outbound send form
  const [sendAccountId, setSendAccountId] = useState("");
  const [sendPhone, setSendPhone] = useState("+16505551234");
  const [sendType, setSendType] = useState<"text" | "template">("text");
  const [sendBody, setSendBody] = useState("Your order is currently in transit.");
  const [sendTemplateName, setSendTemplateName] = useState("");

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [acctRes, tplRes, conRes, convRes, msgRes] = await Promise.all([
        apiRequest<{ items: WhatsAppAccount[] }>("/whatsapp/accounts"),
        apiRequest<{ items: WhatsAppTemplate[] }>("/whatsapp/templates"),
        apiRequest<{ items: WhatsAppConsent[] }>("/whatsapp/consents"),
        apiRequest<{ items: WhatsAppConversation[] }>("/whatsapp/conversations"),
        apiRequest<{ items: WhatsAppMessage[] }>(
          selectedConvId ? `/whatsapp/messages?conversation_id=${selectedConvId}` : "/whatsapp/messages"
        ),
      ]);
      const acctItems = acctRes.data.items;
      setAccounts(acctItems);
      setTemplates(tplRes.data.items);
      setConsents(conRes.data.items);
      setConversations(convRes.data.items);
      setMessages(msgRes.data.items);
      if (acctItems.length > 0 && !simAccountId) {
        setSimAccountId(acctItems[0].id);
        setSendAccountId(acctItems[0].id);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load WhatsApp Business Hub.");
    } finally {
      setLoading(false);
    }
  }, [selectedConvId, simAccountId]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  async function handleCreateAccount(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      await apiRequest<WhatsAppAccount>("/whatsapp/accounts", {
        method: "POST",
        body: JSON.stringify({
          workspace_id: activeWorkspace?.id ?? null,
          name: acctName,
          phone_number_id: phoneNumberId,
          waba_id: wabaId,
          display_phone_number: displayPhone,
          environment_mode: envMode,
          auto_reply_enabled: false,
          require_approval_for_outbound: requireApproval,
        }),
      });
      setNotice("WhatsApp Business account registered.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to create WhatsApp account.");
    }
  }

  async function handleSimulateInbound(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      const res = await apiRequest<{ processed_messages: number; pending_approvals: number }>(
        "/whatsapp/simulate/inbound",
        {
          method: "POST",
          body: JSON.stringify({
            account_id: simAccountId,
            sender_phone: simPhone,
            sender_name: simName,
            message_text: simText,
          }),
        }
      );
      setNotice(
        `Simulated inbound processed (${res.data.processed_messages} message, ${res.data.pending_approvals} pending approval).`
      );
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to simulate inbound message.");
    }
  }

  async function handleSendMessage(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      const res = await apiRequest<WhatsAppMessage>("/whatsapp/messages/send", {
        method: "POST",
        body: JSON.stringify({
          account_id: sendAccountId,
          recipient_phone: sendPhone,
          message_type: sendType,
          body_text: sendType === "text" ? sendBody : null,
          template_name: sendType === "template" ? sendTemplateName : null,
        }),
      });
      setNotice(`Outbound message status: ${res.data.status} (${res.data.execution_mode}).`);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to send WhatsApp message.");
    }
  }

  async function handleApprove(messageId: string) {
    setError(null);
    try {
      await apiRequest(`/whatsapp/messages/${messageId}/approve`, { method: "POST" });
      setNotice("Message approved and dispatched.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to approve message.");
    }
  }

  async function handleReject(messageId: string) {
    setError(null);
    try {
      await apiRequest(`/whatsapp/messages/${messageId}/reject`, {
        method: "POST",
        body: JSON.stringify({ reason: "Rejected from WhatsApp Hub UI" }),
      });
      setNotice("Message rejected.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to reject message.");
    }
  }

  async function handleRetry(messageId: string) {
    setError(null);
    try {
      await apiRequest(`/whatsapp/messages/${messageId}/retry`, { method: "POST" });
      setNotice("Failed message retried.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to retry message.");
    }
  }

  async function handleHandoff(convId: string) {
    setError(null);
    try {
      await apiRequest(`/whatsapp/conversations/${convId}/handoff`, {
        method: "POST",
        body: JSON.stringify({ reason: "Escalated to human operator via UI" }),
      });
      setNotice("Conversation handed off to human operator.");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to hand off conversation.");
    }
  }

  if (loading) return <LoadingState label="Loading WhatsApp Business Hub..." />;

  return (
    <div className="page-container">
      <div className="page-header">
        <div>
          <h1>WhatsApp Business Communication Hub</h1>
          <p className="muted">
            Meta Cloud API webhook verification, 24-hour customer service window enforcement, templates, consent, AI handoff, and human approvals.
          </p>
        </div>
        <ModeBadge mode="SIMULATION" />
      </div>

      {error && <ErrorBanner error={error} />}
      {notice && <div className="card" style={{ borderLeft: "4px solid #16a34a" }}>{notice}</div>}

      <div className="grid-2" style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16 }}>
        {hasPermission("whatsapp:manage") && (
          <section className="card">
            <h2>Register WhatsApp Account</h2>
            <form onSubmit={handleCreateAccount} className="form-stack">
              <label>
                Account Name
                <input value={acctName} onChange={(e) => setAcctName(e.target.value)} required />
              </label>
              <label>
                Meta Phone Number ID
                <input value={phoneNumberId} onChange={(e) => setPhoneNumberId(e.target.value)} required />
              </label>
              <label>
                WABA ID
                <input value={wabaId} onChange={(e) => setWabaId(e.target.value)} required />
              </label>
              <label>
                Display Phone
                <input value={displayPhone} onChange={(e) => setDisplayPhone(e.target.value)} required />
              </label>
              <label>
                Environment Mode
                <select value={envMode} onChange={(e) => setEnvMode(e.target.value as ExecutionMode)}>
                  <option value="SIMULATION">SIMULATION (Safe Offline Default)</option>
                  <option value="SANDBOX">SANDBOX (Requires Vault Secrets + Opt-In)</option>
                  <option value="LIVE">LIVE (Requires Vault Secrets + Opt-In)</option>
                </select>
              </label>
              <label style={{ display: "flex", gap: 8, alignItems: "center" }}>
                <input
                  type="checkbox"
                  checked={requireApproval}
                  onChange={(e) => setRequireApproval(e.target.checked)}
                />
                Require human approval for outbound replies
              </label>
              <button type="submit" className="btn-primary">Register Account</button>
            </form>
          </section>
        )}

        {hasPermission("whatsapp:send") && (
          <section className="card">
            <h2>Simulate Inbound Webhook (SIMULATION)</h2>
            <form onSubmit={handleSimulateInbound} className="form-stack">
              <label>
                Account
                <select value={simAccountId} onChange={(e) => setSimAccountId(e.target.value)} required>
                  <option value="">Select account...</option>
                  {accounts.map((a) => (
                    <option key={a.id} value={a.id}>{a.name} ({a.environment_mode})</option>
                  ))}
                </select>
              </label>
              <label>
                Customer Phone
                <input value={simPhone} onChange={(e) => setSimPhone(e.target.value)} required />
              </label>
              <label>
                Customer Name
                <input value={simName} onChange={(e) => setSimName(e.target.value)} required />
              </label>
              <label>
                Inbound Message
                <input value={simText} onChange={(e) => setSimText(e.target.value)} required />
              </label>
              <button type="submit" className="btn-primary">Simulate Inbound Message</button>
            </form>
          </section>
        )}
      </div>

      {hasPermission("whatsapp:send") && accounts.length > 0 && (
        <section className="card" style={{ marginTop: 16 }}>
          <h2>Send Outbound Message (24h Window &amp; Template Policy Enforced)</h2>
          <form onSubmit={handleSendMessage} className="form-stack">
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 12 }}>
              <label>
                Account
                <select value={sendAccountId} onChange={(e) => setSendAccountId(e.target.value)} required>
                  {accounts.map((a) => (
                    <option key={a.id} value={a.id}>{a.name}</option>
                  ))}
                </select>
              </label>
              <label>
                Recipient Phone
                <input value={sendPhone} onChange={(e) => setSendPhone(e.target.value)} required />
              </label>
              <label>
                Type
                <select value={sendType} onChange={(e) => setSendType(e.target.value as "text" | "template")}>
                  <option value="text">Free-Form Text (24h Window Required)</option>
                  <option value="template">Approved Template</option>
                </select>
              </label>
            </div>
            {sendType === "text" ? (
              <label>
                Message Body
                <input value={sendBody} onChange={(e) => setSendBody(e.target.value)} required />
              </label>
            ) : (
              <label>
                Template Name
                <input
                  value={sendTemplateName}
                  onChange={(e) => setSendTemplateName(e.target.value)}
                  placeholder="order_update"
                  required
                />
              </label>
            )}
            <button type="submit" className="btn-primary">Queue / Send Outbound</button>
          </form>
        </section>
      )}

      <section className="card" style={{ marginTop: 16 }}>
        <h2>Conversations ({conversations.length})</h2>
        {conversations.length === 0 ? (
          <EmptyState title="No conversations yet" description="Simulate an inbound message or send a template to start." />
        ) : (
          <table className="data-table">
            <thead>
              <tr>
                <th>Customer</th>
                <th>Phone (Masked)</th>
                <th>Status</th>
                <th>24h Window</th>
                <th>CRM Linked</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {conversations.map((c) => (
                <tr key={c.id}>
                  <td>{c.customer_display_name}</td>
                  <td>{c.wa_id_masked}</td>
                  <td>{c.status}</td>
                  <td>{c.window_active ? "ACTIVE" : "EXPIRED"}</td>
                  <td>{c.crm_contact_id ? "Yes" : "No"}</td>
                  <td style={{ display: "flex", gap: 6 }}>
                    <button type="button" onClick={() => setSelectedConvId(c.id)}>Inspect</button>
                    {hasPermission("whatsapp:send") && (
                      <button type="button" onClick={() => void handleHandoff(c.id)}>Human Handoff</button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      <section className="card" style={{ marginTop: 16 }}>
        <h2>Messages &amp; Approval Queue ({messages.length})</h2>
        {messages.length === 0 ? (
          <EmptyState title="No messages" description="Messages and pending outbound approvals will appear here." />
        ) : (
          <table className="data-table">
            <thead>
              <tr>
                <th>Direction</th>
                <th>Type</th>
                <th>Content (PII-Redacted)</th>
                <th>Status</th>
                <th>Mode</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {messages.map((m) => (
                <tr key={m.id}>
                  <td>{m.direction}</td>
                  <td>{m.message_type}</td>
                  <td>{m.body_text}</td>
                  <td><strong>{m.status}</strong></td>
                  <td><ModeBadge mode={m.execution_mode} /></td>
                  <td style={{ display: "flex", gap: 6 }}>
                    {m.status === "PENDING_APPROVAL" && hasPermission("whatsapp:approve") && (
                      <>
                        <button type="button" onClick={() => void handleApprove(m.id)}>Approve</button>
                        <button type="button" onClick={() => void handleReject(m.id)}>Reject</button>
                      </>
                    )}
                    {m.status === "FAILED" && hasPermission("whatsapp:send") && (
                      <button type="button" onClick={() => void handleRetry(m.id)}>Retry ({m.retry_count}/3)</button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16, marginTop: 16 }}>
        <section className="card">
          <h3>Registered Templates ({templates.length})</h3>
          {templates.map((t) => (
            <div key={t.id} style={{ padding: "6px 0", borderBottom: "1px solid #e2e8f0" }}>
              <strong>{t.name}</strong> ({t.language_code} · {t.category} · {t.approval_status})
            </div>
          ))}
        </section>
        <section className="card">
          <h3>Consent &amp; Opt-Out Ledger ({consents.length})</h3>
          {consents.map((c) => (
            <div key={c.id} style={{ padding: "6px 0", borderBottom: "1px solid #e2e8f0" }}>
              {c.phone_masked} — {c.opted_out ? "OPTED OUT" : c.marketing_opt_in ? "Service + Marketing" : "Service Only"}
            </div>
          ))}
        </section>
      </div>
    </div>
  );
}
