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
  ExecutionMode,
  WhatsAppAccount,
  WhatsAppConsent,
  WhatsAppConversation,
  WhatsAppMessage,
  WhatsAppTemplate,
} from "../../shared/types/api";

export function WhatsAppHubPage() {
  const { activeWorkspace, hasPermission } = useAuth();
  const { t, tx } = useLocale();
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

  if (loading) return <LoadingState label={tx("Loading WhatsApp Business Hub...", "WhatsApp Business Merkezi yükleniyor...")} />;

  return (
    <div className="page-container">
      <div className="page-header">
        <div>
          <h1>{t("page.whatsapp.title")}</h1>
          <p className="muted">
            {t("page.whatsapp.subtitle")}
          </p>
        </div>
        <ModeBadge mode="SIMULATION" />
      </div>

      {error && <ErrorBanner error={error} onDismiss={() => setError(null)} />}
      {notice && <div className="alert alert-success">{notice}</div>}

      <div className="grid-cards">
        {hasPermission("whatsapp:manage") && (
          <section className="card">
            <h2>{tx("Register WhatsApp Account", "WhatsApp Hesabı Kaydet")}</h2>
            <form onSubmit={handleCreateAccount} className="form-stack">
              <label>
                {tx("Account Name", "Hesap Adı")}
                <input className="input" value={acctName} onChange={(e) => setAcctName(e.target.value)} required />
              </label>
              <label>
                {tx("Meta Phone Number ID", "Meta Telefon Numarası ID")}
                <input className="input" value={phoneNumberId} onChange={(e) => setPhoneNumberId(e.target.value)} required />
              </label>
              <label>
                WABA ID
                <input className="input" value={wabaId} onChange={(e) => setWabaId(e.target.value)} required />
              </label>
              <label>
                {tx("Display Phone", "Görünen Telefon")}
                <input className="input" value={displayPhone} onChange={(e) => setDisplayPhone(e.target.value)} required />
              </label>
              <label>
                {tx("Environment Mode", "Ortam Modu")}
                <select className="select" value={envMode} onChange={(e) => setEnvMode(e.target.value as ExecutionMode)}>
                  <option value="SIMULATION">{tx("SIMULATION (Safe Offline Default)", "SIMULATION (Güvenli Çevrimdışı Varsayılan)")}</option>
                  <option value="SANDBOX">{tx("SANDBOX (Requires Vault Secrets + Opt-In)", "SANDBOX (Kasa Anahtarları + Onay Gerekir)")}</option>
                  <option value="LIVE">{tx("LIVE (Requires Vault Secrets + Opt-In)", "LIVE (Kasa Anahtarları + Onay Gerekir)")}</option>
                </select>
              </label>
              <label style={{ display: "flex", gap: 8, alignItems: "center" }}>
                <input
                  type="checkbox"
                  checked={requireApproval}
                  onChange={(e) => setRequireApproval(e.target.checked)}
                />
                {tx("Require human approval for outbound replies", "Giden yanıtlar için insan onayı zorunlu")}
              </label>
              <button type="submit" className="btn btn-primary">{tx("Register Account", "Hesabı Kaydet")}</button>
            </form>
          </section>
        )}

        {hasPermission("whatsapp:send") && (
          <section className="card">
            <h2>{tx("Simulate Inbound Webhook (SIMULATION)", "Gelen Webhook Simülasyonu (SIMULATION)")}</h2>
            <form onSubmit={handleSimulateInbound} className="form-stack">
              <label>
                {tx("Account", "Hesap")}
                <select className="select" value={simAccountId} onChange={(e) => setSimAccountId(e.target.value)} required>
                  <option value="">{tx("Select account...", "Hesap seçin...")}</option>
                  {accounts.map((a) => (
                    <option key={a.id} value={a.id}>{a.name} ({a.environment_mode})</option>
                  ))}
                </select>
              </label>
              <label>
                {tx("Customer Phone", "Müşteri Telefonu")}
                <input className="input" value={simPhone} onChange={(e) => setSimPhone(e.target.value)} required />
              </label>
              <label>
                {tx("Customer Name", "Müşteri Adı")}
                <input className="input" value={simName} onChange={(e) => setSimName(e.target.value)} required />
              </label>
              <label>
                {tx("Inbound Message", "Gelen Mesaj")}
                <input className="input" value={simText} onChange={(e) => setSimText(e.target.value)} required />
              </label>
              <button type="submit" className="btn btn-primary">{tx("Simulate Inbound Message", "Gelen Mesajı Simüle Et")}</button>
            </form>
          </section>
        )}
      </div>

      {hasPermission("whatsapp:send") && accounts.length > 0 && (
        <section className="card" style={{ marginTop: 16 }}>
          <h2>{tx("Send Outbound Message (24h Window & Template Policy Enforced)", "Giden Mesaj Gönder (24s Penceresi ve Şablon Politikası Etkin)")}</h2>
          <form onSubmit={handleSendMessage} className="form-stack">
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 12 }}>
              <label>
                {tx("Account", "Hesap")}
                <select className="select" value={sendAccountId} onChange={(e) => setSendAccountId(e.target.value)} required>
                  {accounts.map((a) => (
                    <option key={a.id} value={a.id}>{a.name}</option>
                  ))}
                </select>
              </label>
              <label>
                {tx("Recipient Phone", "Alıcı Telefon")}
                <input className="input" value={sendPhone} onChange={(e) => setSendPhone(e.target.value)} required />
              </label>
              <label>
                {tx("Type", "Tür")}
                <select className="select" value={sendType} onChange={(e) => setSendType(e.target.value as "text" | "template")}>
                  <option value="text">{tx("Free-Form Text (24h Window Required)", "Serbest Metin (24s Penceresi Gerekli)")}</option>
                  <option value="template">{tx("Approved Template", "Onaylı Şablon")}</option>
                </select>
              </label>
            </div>
            {sendType === "text" ? (
              <label>
                {tx("Message Body", "Mesaj İçeriği")}
                <input className="input" value={sendBody} onChange={(e) => setSendBody(e.target.value)} required />
              </label>
            ) : (
              <label>
                {tx("Template Name", "Şablon Adı")}
                <input
                  className="input"
                  value={sendTemplateName}
                  onChange={(e) => setSendTemplateName(e.target.value)}
                  placeholder="order_update"
                  required
                />
              </label>
            )}
            <button type="submit" className="btn btn-primary">{tx("Queue / Send Outbound", "Kuyruğa Al / Gönder")}</button>
          </form>
        </section>
      )}

      <section className="card" style={{ marginTop: 16 }}>
        <h2>{tx(`Conversations (${conversations.length})`, `Sohbetler (${conversations.length})`)}</h2>
        {conversations.length === 0 ? (
          <EmptyState title={tx("No conversations yet", "Henüz sohbet yok")} description={tx("Simulate an inbound message or send a template to start.", "Başlamak için gelen bir mesaj simüle edin veya şablon gönderin.")} />
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>{tx("Customer", "Müşteri")}</th>
                  <th>{tx("Phone (Masked)", "Telefon (Maskeli)")}</th>
                  <th>{t("common.status")}</th>
                  <th>{tx("24h Window", "24s Penceresi")}</th>
                  <th>{tx("CRM Linked", "CRM Bağlı")}</th>
                  <th>{t("common.actions")}</th>
                </tr>
              </thead>
              <tbody>
                {conversations.map((c) => (
                  <tr key={c.id}>
                    <td>{c.customer_display_name}</td>
                    <td className="mono">{c.wa_id_masked}</td>
                    <td>{c.status}</td>
                    <td>{c.window_active ? "ACTIVE" : "EXPIRED"}</td>
                    <td>{c.crm_contact_id ? tx("Yes", "Evet") : tx("No", "Hayır")}</td>
                    <td style={{ display: "flex", gap: 6 }}>
                      <button type="button" className="btn" onClick={() => setSelectedConvId(c.id)}>{t("common.inspect")}</button>
                      {hasPermission("whatsapp:send") && (
                        <button type="button" className="btn" onClick={() => void handleHandoff(c.id)}>{tx("Human Handoff", "İnsana Devret")}</button>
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
        <h2>{tx(`Messages & Approval Queue (${messages.length})`, `Mesajlar ve Onay Kuyruğu (${messages.length})`)}</h2>
        {messages.length === 0 ? (
          <EmptyState title={tx("No messages", "Mesaj yok")} description={tx("Messages and pending outbound approvals will appear here.", "Mesajlar ve bekleyen giden onayları burada görünür.")} />
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>{tx("Direction", "Yön")}</th>
                  <th>{tx("Type", "Tür")}</th>
                  <th>{tx("Content (PII-Redacted)", "İçerik (PII-Redakte)")}</th>
                  <th>{t("common.status")}</th>
                  <th>{t("common.mode")}</th>
                  <th>{t("common.actions")}</th>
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
                          <button type="button" className="btn btn-primary" onClick={() => void handleApprove(m.id)}>{tx("Approve", "Onayla")}</button>
                          <button type="button" className="btn btn-danger" onClick={() => void handleReject(m.id)}>{tx("Reject", "Reddet")}</button>
                        </>
                      )}
                      {m.status === "FAILED" && hasPermission("whatsapp:send") && (
                        <button type="button" className="btn" onClick={() => void handleRetry(m.id)}>{tx("Retry", "Tekrar Dene")} ({m.retry_count}/3)</button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <div className="grid-cards" style={{ marginTop: 16 }}>
        <section className="card">
          <h3>{tx(`Registered Templates (${templates.length})`, `Kayıtlı Şablonlar (${templates.length})`)}</h3>
          {templates.map((tpl) => (
            <div key={tpl.id} style={{ padding: "6px 0", borderBottom: "1px solid var(--nx-outline-subtle)" }}>
              <strong>{tpl.name}</strong> ({tpl.language_code} · {tpl.category} · {tpl.approval_status})
            </div>
          ))}
        </section>
        <section className="card">
          <h3>{tx(`Consent & Opt-Out Ledger (${consents.length})`, `Rıza ve Çıkış Kaydı (${consents.length})`)}</h3>
          {consents.map((c) => (
            <div key={c.id} style={{ padding: "6px 0", borderBottom: "1px solid var(--nx-outline-subtle)" }}>
              {c.phone_masked} — {c.opted_out ? "OPTED OUT" : c.marketing_opt_in ? tx("Service + Marketing", "Hizmet + Pazarlama") : tx("Service Only", "Yalnızca Hizmet")}
            </div>
          ))}
        </section>
      </div>
    </div>
  );
}
