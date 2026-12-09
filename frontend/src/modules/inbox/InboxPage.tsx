import { useCallback, useEffect, useState } from "react";
import {
  Bot,
  CheckCircle2,
  Inbox,
  Link2,
  MessageSquare,
  RefreshCw,
  Search,
  Send,
  UserCheck,
} from "lucide-react";
import { Link } from "react-router-dom";
import { useAuth } from "../../app/AuthContext";
import { apiRequest, ApiError } from "../../shared/api/client";
import {
  ErrorBanner,
  LoadingState,
  ModeBadge,
  SuccessBanner,
} from "../../shared/components/StatusWidgets";
import { useLocale } from "../../shared/i18n/LocaleContext";
import type {
  AIAgent,
  InboxChannelStatusItem,
  InboxConversationItem,
} from "../../shared/types/api";

export function InboxPage() {
  const { activeWorkspace, hasPermission } = useAuth();
  const { tx } = useLocale();

  const [channels, setChannels] = useState<InboxChannelStatusItem[]>([]);
  const [conversations, setConversations] = useState<InboxConversationItem[]>([]);
  const [agents, setAgents] = useState<AIAgent[]>([]);
  const [selectedId, setSelectedId] = useState<string>("");
  const [channelFilter, setChannelFilter] = useState<string>("ALL");
  const [searchQuery, setSearchQuery] = useState<string>("");
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Reply & AI assist controls
  const [replyText, setReplyText] = useState<string>("");
  const [replyType, setReplyType] = useState<"HUMAN_OPERATOR" | "INTERNAL_NOTE">("HUMAN_OPERATOR");
  const [sendToChannel, setSendToChannel] = useState<boolean>(false);
  const [selectedAgentId, setSelectedAgentId] = useState<string>("");
  const [submitting, setSubmitting] = useState<boolean>(false);

  // Web chat intake tester
  const [showWebChatForm, setShowWebChatForm] = useState<boolean>(false);
  const [visitorName, setVisitorName] = useState<string>("Aylin Demir");
  const [visitorMessage, setVisitorMessage] = useState<string>(
    "Sipariş durumumu ve teslimat saatlerini öğrenebilir miyim?"
  );

  const loadInbox = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const qs = new URLSearchParams();
      if (channelFilter !== "ALL") qs.set("channel", channelFilter);
      if (searchQuery.trim()) qs.set("search", searchQuery.trim());

      const [chRes, convRes, agRes] = await Promise.all([
        apiRequest<{ channels: InboxChannelStatusItem[] }>("/inbox/channels"),
        apiRequest<InboxConversationItem[]>(
          `/inbox/conversations${qs.toString() ? `?${qs.toString()}` : ""}`
        ),
        hasPermission("agents:read")
          ? apiRequest<AIAgent[]>("/agents").catch(() => null)
          : Promise.resolve(null),
      ]);

      const chList = Array.isArray((chRes as unknown as { channels?: InboxChannelStatusItem[] }).channels)
        ? (chRes as unknown as { channels: InboxChannelStatusItem[] }).channels
        : Array.isArray(chRes.data?.channels)
        ? chRes.data.channels
        : [];
      const convList = Array.isArray(convRes)
        ? (convRes as unknown as InboxConversationItem[])
        : Array.isArray(convRes.data)
        ? convRes.data
        : [];
      const agList = Array.isArray(agRes?.data) ? agRes.data : [];

      setChannels(chList);
      setConversations(convList);
      setAgents(agList);
      if (!selectedAgentId && agList.length > 0) {
        setSelectedAgentId(agList[0].id);
      }
      if (convList.length > 0 && !convList.some((c) => c.id === selectedId)) {
        setSelectedId(convList[0].id);
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : tx("Failed to load Unified Inbox.", "Birleşik Gelen Kutusu yüklenemedi."));
    } finally {
      setLoading(false);
    }
  }, [channelFilter, hasPermission, searchQuery, selectedAgentId, selectedId, tx]);

  useEffect(() => {
    void loadInbox();
  }, [loadInbox]);

  const activeConv = conversations.find((c) => c.id === selectedId) ?? conversations[0] ?? null;

  async function handleSuggestAiReply() {
    if (!activeConv || !selectedAgentId) return;
    setSubmitting(true);
    setError(null);
    setNotice(null);
    try {
      const res = await apiRequest<InboxConversationItem>(
        `/inbox/conversations/${activeConv.id}/suggest-reply`,
        {
          method: "POST",
          body: JSON.stringify({ agent_id: selectedAgentId, auto_send_if_permitted: false }),
        }
      );
      const updated = (res.data ?? res) as InboxConversationItem;
      if (updated.ai_suggested_reply) {
        setReplyText(updated.ai_suggested_reply);
      }
      setNotice(
        tx(
          "AI reply suggestion drafted. Review and approve before sending.",
          "AI yanıt önerisi hazırlandı. Göndermeden önce inceleyip onaylayın."
        )
      );
      await loadInbox();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : tx("AI reply suggestion failed.", "AI yanıt önerisi oluşturulamadı."));
    } finally {
      setSubmitting(false);
    }
  }

  async function handleSendReply(e: React.FormEvent) {
    e.preventDefault();
    if (!activeConv || !replyText.trim()) return;
    setSubmitting(true);
    setError(null);
    setNotice(null);
    try {
      await apiRequest(`/inbox/conversations/${activeConv.id}/reply`, {
        method: "POST",
        body: JSON.stringify({
          body_text: replyText.trim(),
          sender_type: replyType,
          send_to_channel: replyType === "HUMAN_OPERATOR" && sendToChannel,
        }),
      });
      setReplyText("");
      setNotice(
        replyType === "INTERNAL_NOTE"
          ? tx("Internal operator note saved.", "İç operatör notu kaydedildi.")
          : tx("Reply recorded and audited.", "Yanıt kaydedildi ve denetim izine işlendi.")
      );
      await loadInbox();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : tx("Failed to send reply.", "Yanıt gönderilemedi."));
    } finally {
      setSubmitting(false);
    }
  }

  async function handleHumanHandoff() {
    if (!activeConv) return;
    setSubmitting(true);
    setError(null);
    setNotice(null);
    try {
      await apiRequest(`/inbox/conversations/${activeConv.id}/handoff`, { method: "POST" });
      setNotice(
        tx(
          "Conversation handed off to a human operator; AI auto-reply paused.",
          "Konuşma insan operatöre devredildi; AI otomatik yanıt durduruldu."
        )
      );
      await loadInbox();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : tx("Human handoff failed.", "İnsan devri başarısız oldu."));
    } finally {
      setSubmitting(false);
    }
  }

  async function handleApproveGmailDraft(messageId: string) {
    setSubmitting(true);
    setError(null);
    setNotice(null);
    try {
      await apiRequest(`/gmail/drafts/${messageId}/approve-send`, { method: "POST" });
      setNotice(
        tx(
          "Gmail draft approved and dispatched (recorded in audit trail).",
          "Gmail taslağı onaylandı ve gönderildi (denetim izine kaydedildi)."
        )
      );
      await loadInbox();
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : tx("Failed to approve Gmail draft.", "Gmail taslağı onaylanamadı.")
      );
    } finally {
      setSubmitting(false);
    }
  }

  async function handleRouteWhatsAppAgent() {
    if (!activeConv || !selectedAgentId) return;
    setSubmitting(true);
    setError(null);
    setNotice(null);
    try {
      await apiRequest(
        `/whatsapp/conversations/${activeConv.id}/route-agent?agent_id=${encodeURIComponent(selectedAgentId)}`,
        { method: "POST" }
      );
      setNotice(
        tx(
          "AI reply drafted for WhatsApp and queued for approval in WhatsApp Hub / Approvals.",
          "WhatsApp için AI yanıt taslağı oluşturuldu ve onay kuyruğuna alındı."
        )
      );
      await loadInbox();
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : tx("WhatsApp AI routing failed.", "WhatsApp AI yönlendirmesi başarısız.")
      );
    } finally {
      setSubmitting(false);
    }
  }

  async function handleStatusUpdate(status: "OPEN" | "RESOLVED", priority?: "LOW" | "MEDIUM" | "HIGH" | "URGENT") {
    if (!activeConv) return;
    setSubmitting(true);
    setError(null);
    try {
      await apiRequest(`/inbox/conversations/${activeConv.id}`, {
        method: "PATCH",
        body: JSON.stringify({ status, ...(priority ? { priority } : {}) }),
      });
      await loadInbox();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : tx("Failed to update conversation.", "Konuşma güncellenemedi."));
    } finally {
      setSubmitting(false);
    }
  }

  async function handleWebChatSubmit(e: React.FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    setNotice(null);
    try {
      const res = await apiRequest<InboxConversationItem>("/inbox/web-chat", {
        method: "POST",
        body: JSON.stringify({
          visitor_name: visitorName.trim() || "Web Visitor",
          visitor_id: `web_${Date.now()}`,
          message_text: visitorMessage.trim(),
          workspace_id: activeWorkspace?.id ?? null,
          agent_id: selectedAgentId || null,
        }),
      });
      const created = (res.data ?? res) as InboxConversationItem;
      setShowWebChatForm(false);
      if (created?.id) setSelectedId(created.id);
      setNotice(tx("Web Chat inquiry captured in Unified Inbox.", "Web Chat müşteri talebi Birleşik Gelen Kutusuna alındı."));
      await loadInbox();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : tx("Web Chat intake failed.", "Web Chat kaydı oluşturulamadı."));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <>
      <div className="page-header">
        <div>
          <h1 style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <Inbox size={22} />
            {tx("Unified Omnichannel Inbox", "Birleşik Çok Kanallı Gelen Kutusu")}
          </h1>
          <p className="page-subtitle">
            {tx(
              "Manage WhatsApp, Telegram, Gmail, and Web Chat conversations in one place with AI reply suggestions and human handoff.",
              "WhatsApp, Telegram, Gmail ve Web Chat müşteri konuşmalarını AI yanıt önerisi ve insan devri ile tek merkezden yönetin."
            )}
          </p>
        </div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          {hasPermission("notifications:write") && (
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => setShowWebChatForm((v) => !v)}
            >
              <MessageSquare size={15} />
              {tx("New Web Chat Test", "Yeni Web Chat Testi")}
            </button>
          )}
          <button type="button" className="btn" onClick={() => void loadInbox()}>
            <RefreshCw size={14} /> {tx("Refresh", "Yenile")}
          </button>
        </div>
      </div>

      <ErrorBanner error={error} onDismiss={() => setError(null)} />
      <SuccessBanner message={notice} />

      {/* Honest Channel Connection Strip — never fakes disconnected channels */}
      <section className="card" style={{ marginBottom: 14 }}>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(210px, 1fr))", gap: 10 }}>
          {channels.map((ch) => (
            <div
              key={ch.channel}
              style={{
                padding: 12,
                borderRadius: 10,
                border: "1px solid var(--border)",
                background: "var(--bg-subtle)",
                display: "flex",
                flexDirection: "column",
                gap: 6,
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 6 }}>
                <strong style={{ fontSize: 13 }}>{ch.display_name}</strong>
                <ModeBadge mode={ch.connected ? ch.mode : "NOT_CONNECTED"} />
              </div>
              <div style={{ fontSize: 12, color: "var(--text-secondary)" }}>
                {ch.connected
                  ? tx(`Connected (${ch.count}) · ${ch.status}`, `Bağlı (${ch.count}) · ${ch.status}`)
                  : tx("Not connected yet", "Henüz bağlı değil")}
              </div>
              {!ch.connected && (
                <Link
                  to={ch.setup_route}
                  className="btn"
                  style={{ padding: "5px 10px", fontSize: 12, width: "fit-content" }}
                >
                  <Link2 size={13} /> {tx("Connect Channel", "Kanalı Bağla")}
                </Link>
              )}
            </div>
          ))}
        </div>
      </section>

      {showWebChatForm && (
        <section className="card" style={{ marginBottom: 14 }}>
          <h2 style={{ marginTop: 0, fontSize: 15 }}>
            {tx("Capture Local Web Chat Conversation", "Yerel Web Chat Konuşması Oluştur")}
          </h2>
          <form onSubmit={(e) => void handleWebChatSubmit(e)} style={{ display: "grid", gap: 10 }}>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: 10 }}>
              <input
                className="input"
                value={visitorName}
                onChange={(e) => setVisitorName(e.target.value)}
                placeholder={tx("Customer Name", "Müşteri Adı")}
                required
              />
              <input
                className="input"
                value={visitorMessage}
                onChange={(e) => setVisitorMessage(e.target.value)}
                placeholder={tx("Customer inquiry message...", "Müşteri sorusu...")}
                required
              />
            </div>
            <div style={{ display: "flex", gap: 8 }}>
              <button type="submit" className="btn btn-primary" disabled={submitting}>
                {tx("Create Conversation", "Konuşmayı Oluştur")}
              </button>
              <button type="button" className="btn" onClick={() => setShowWebChatForm(false)}>
                {tx("Cancel", "İptal")}
              </button>
            </div>
          </form>
        </section>
      )}

      {/* Search & Channel Filter Bar */}
      <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 14, alignItems: "center" }}>
        {(["ALL", "WHATSAPP", "TELEGRAM", "GMAIL", "WEB_CHAT"] as const).map((ch) => (
          <button
            key={ch}
            type="button"
            className={`btn ${channelFilter === ch ? "btn-primary" : ""}`}
            onClick={() => setChannelFilter(ch)}
          >
            {ch === "ALL" ? tx("All Channels", "Tüm Kanallar") : ch}
          </button>
        ))}
        <div style={{ position: "relative", flex: 1, minWidth: 200 }}>
          <Search
            size={14}
            style={{ position: "absolute", left: 10, top: "50%", transform: "translateY(-50%)", color: "var(--text-muted)" }}
          />
          <input
            className="input"
            style={{ paddingLeft: 30 }}
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder={tx("Search customer or subject...", "Müşteri veya konu ara...")}
          />
        </div>
      </div>

      {loading ? (
        <LoadingState />
      ) : conversations.length === 0 ? (
        <section className="card" style={{ textAlign: "center", padding: 36 }}>
          <Inbox size={32} style={{ color: "var(--text-muted)", marginBottom: 8 }} />
          <h3 style={{ margin: "0 0 6px" }}>
            {tx("No customer conversations yet", "Henüz müşteri konuşması bulunmuyor")}
          </h3>
          <p style={{ color: "var(--text-secondary)", fontSize: 13, maxWidth: 520, margin: "0 auto 14px" }}>
            {tx(
              "NEXORA never displays fake sample conversations for unconnected channels. Connect WhatsApp, Telegram, or Gmail — or start a Web Chat test above.",
              "NEXORA bağlı olmayan kanallar için sahte konuşma göstermez. WhatsApp, Telegram veya Gmail bağlayın ya da yukarıdan bir Web Chat testi başlatın."
            )}
          </p>
          <div style={{ display: "flex", gap: 8, justifyContent: "center", flexWrap: "wrap" }}>
            <Link to="/integrations" className="btn btn-primary">
              {tx("Connect Telegram / Gmail", "Telegram / Gmail Bağla")}
            </Link>
            <Link to="/whatsapp" className="btn">
              {tx("Configure WhatsApp", "WhatsApp Yapılandır")}
            </Link>
          </div>
        </section>
      ) : (
        <div className="inbox-layout-grid">
          {/* Conversation List */}
          <section className="card" style={{ padding: 10, maxHeight: 620, overflowY: "auto" }}>
            {conversations.map((conv) => {
              const isSelected = activeConv?.id === conv.id;
              return (
                <button
                  key={conv.id}
                  type="button"
                  onClick={() => setSelectedId(conv.id)}
                  style={{
                    width: "100%",
                    textAlign: "left",
                    padding: 12,
                    borderRadius: 10,
                    marginBottom: 8,
                    border: isSelected ? "1px solid var(--accent)" : "1px solid var(--border)",
                    background: isSelected ? "var(--bg-elevated)" : "var(--bg-subtle)",
                    color: "var(--text-primary)",
                    cursor: "pointer",
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 6 }}>
                    <strong style={{ fontSize: 13 }}>{conv.customer_name}</strong>
                    <span className="badge badge-neutral" style={{ fontSize: 10 }}>
                      {conv.channel}
                    </span>
                  </div>
                  <div style={{ fontSize: 12, color: "var(--text-secondary)", marginTop: 4 }}>
                    {conv.subject || conv.customer_handle_masked}
                  </div>
                  <div style={{ display: "flex", gap: 6, marginTop: 6, flexWrap: "wrap" }}>
                    <span className="badge badge-neutral" style={{ fontSize: 10 }}>
                      {conv.status}
                    </span>
                    <span className="badge badge-neutral" style={{ fontSize: 10 }}>
                      {conv.priority}
                    </span>
                    {conv.labels.map((lbl) => (
                      <span key={lbl} className="badge badge-sim" style={{ fontSize: 10 }}>
                        {lbl}
                      </span>
                    ))}
                  </div>
                </button>
              );
            })}
          </section>

          {/* Active Conversation Thread & Operator Controls */}
          {activeConv && (
            <section className="card" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "flex-start",
                  flexWrap: "wrap",
                  gap: 10,
                  paddingBottom: 10,
                  borderBottom: "1px solid var(--border)",
                }}
              >
                <div>
                  <h2 style={{ margin: 0, fontSize: 16 }}>
                    {activeConv.customer_name}{" "}
                    <span className="mono" style={{ fontSize: 12, color: "var(--text-secondary)" }}>
                      ({activeConv.customer_handle_masked})
                    </span>
                  </h2>
                  <div style={{ fontSize: 12, color: "var(--text-secondary)", marginTop: 4 }}>
                    {activeConv.channel} · {activeConv.status} · {activeConv.priority}
                    {activeConv.ai_summary ? ` · ${activeConv.ai_summary}` : ""}
                  </div>
                </div>
                <div style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
                  {activeConv.channel !== "WHATSAPP" && (
                    <>
                      <select
                        aria-label={tx("Conversation Priority", "Konuşma Önceliği")}
                        className="select"
                        style={{ width: "auto", padding: "5px 8px", fontSize: 12 }}
                        value={activeConv.priority}
                        disabled={submitting}
                        onChange={(e) =>
                          void handleStatusUpdate(
                            activeConv.status === "RESOLVED" ? "RESOLVED" : "OPEN",
                            e.target.value as "LOW" | "MEDIUM" | "HIGH" | "URGENT"
                          )
                        }
                      >
                        <option value="LOW">LOW</option>
                        <option value="MEDIUM">MEDIUM</option>
                        <option value="HIGH">HIGH</option>
                        <option value="URGENT">URGENT</option>
                      </select>
                      <button
                        type="button"
                        className="btn"
                        disabled={submitting}
                        onClick={() => void handleHumanHandoff()}
                      >
                        <UserCheck size={14} /> {tx("Human Handoff", "İnsana Devret")}
                      </button>
                      <button
                        type="button"
                        className="btn"
                        disabled={submitting}
                        onClick={() => void handleStatusUpdate("RESOLVED")}
                      >
                        <CheckCircle2 size={14} /> {tx("Resolve", "Çözüldü")}
                      </button>
                    </>
                  )}
                </div>
              </div>

              {/* Message History */}
              <div
                style={{
                  display: "flex",
                  flexDirection: "column",
                  gap: 8,
                  maxHeight: 320,
                  overflowY: "auto",
                  padding: 4,
                }}
              >
                {activeConv.messages.map((m) => {
                  const isInbound = m.direction === "INBOUND";
                  const isNote = m.direction === "NOTE";
                  return (
                    <div
                      key={m.id}
                      style={{
                        alignSelf: isInbound ? "flex-start" : "flex-end",
                        maxWidth: "82%",
                        padding: "10px 12px",
                        borderRadius: 10,
                        border: "1px solid var(--border)",
                        background: isNote
                          ? "var(--bg-subtle)"
                          : isInbound
                          ? "var(--bg-elevated)"
                          : "var(--accent-subtle, rgba(139, 92, 246, 0.14))",
                      }}
                    >
                      <div style={{ fontSize: 11, color: "var(--text-secondary)", marginBottom: 4 }}>
                        <strong>{m.sender_type}</strong> · {m.delivery_status} · {m.execution_mode}
                      </div>
                      <div style={{ fontSize: 13, whiteSpace: "pre-wrap" }}>{m.content_redacted}</div>
                      {activeConv.channel === "GMAIL" &&
                        m.delivery_status === "DRAFT" &&
                        m.approval_status === "PENDING_APPROVAL" &&
                        hasPermission("approvals:decide") && (
                          <div style={{ marginTop: 8 }}>
                            <button
                              type="button"
                              className="btn btn-primary"
                              style={{ padding: "4px 10px", fontSize: 12 }}
                              disabled={submitting}
                              onClick={() => void handleApproveGmailDraft(m.id)}
                            >
                              <CheckCircle2 size={13} />{" "}
                              {tx("Approve & Send Gmail Draft", "Gmail Taslağını Onayla ve Gönder")}
                            </button>
                          </div>
                        )}
                    </div>
                  );
                })}
              </div>

              {/* AI Reply Suggestion Bar (all channels including WhatsApp approval-gated routing) */}
              {agents.length > 0 && hasPermission("agents:run") && (
                <div
                  style={{
                    display: "flex",
                    gap: 8,
                    alignItems: "center",
                    flexWrap: "wrap",
                    padding: 10,
                    borderRadius: 10,
                    background: "var(--bg-subtle)",
                    border: "1px solid var(--border)",
                  }}
                >
                  <Bot size={16} />
                  <select
                    aria-label="Inbox AI Agent"
                    className="select"
                    style={{ width: "auto", minWidth: 180 }}
                    value={selectedAgentId}
                    onChange={(e) => setSelectedAgentId(e.target.value)}
                  >
                    {agents.map((ag) => (
                      <option key={ag.id} value={ag.id}>
                        {ag.name} ({ag.provider})
                      </option>
                    ))}
                  </select>
                  {activeConv.channel === "WHATSAPP" ? (
                    <button
                      type="button"
                      className="btn"
                      disabled={submitting}
                      onClick={() => void handleRouteWhatsAppAgent()}
                    >
                      {tx("Draft WhatsApp AI Reply (Approval-Gated)", "WhatsApp AI Yanıt Taslağı (Onaylı)")}
                    </button>
                  ) : (
                    <button
                      type="button"
                      className="btn"
                      disabled={submitting}
                      onClick={() => void handleSuggestAiReply()}
                    >
                      {tx("Draft AI Reply Suggestion", "AI Yanıt Önerisi Hazırla")}
                    </button>
                  )}
                </div>
              )}

              {/* Operator Reply Composer */}
              {activeConv.channel !== "WHATSAPP" && hasPermission("notifications:write") && (
                <form onSubmit={(e) => void handleSendReply(e)} style={{ display: "grid", gap: 8 }}>
                  <textarea
                    className="input"
                    rows={3}
                    value={replyText}
                    onChange={(e) => setReplyText(e.target.value)}
                    placeholder={tx(
                      "Write operator reply or review AI suggestion...",
                      "Operatör yanıtını yazın veya AI önerisini düzenleyin..."
                    )}
                    required
                  />
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8 }}>
                    <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
                      <select
                        className="select"
                        style={{ width: "auto" }}
                        value={replyType}
                        onChange={(e) =>
                          setReplyType(e.target.value as "HUMAN_OPERATOR" | "INTERNAL_NOTE")
                        }
                      >
                        <option value="HUMAN_OPERATOR">{tx("Customer Reply", "Müşteri Yanıtı")}</option>
                        <option value="INTERNAL_NOTE">{tx("Internal Note", "İç Not")}</option>
                      </select>
                      {replyType === "HUMAN_OPERATOR" && activeConv.channel !== "GMAIL" && (
                        <label style={{ display: "flex", gap: 6, alignItems: "center", fontSize: 12 }}>
                          <input
                            type="checkbox"
                            checked={sendToChannel}
                            onChange={(e) => setSendToChannel(e.target.checked)}
                          />
                          {tx("Dispatch to channel", "Kanala gönder")}
                        </label>
                      )}
                      {activeConv.channel === "GMAIL" && (
                        <span style={{ fontSize: 11, color: "var(--text-secondary)" }}>
                          {tx(
                            "Gmail emails require draft creation & explicit approval before sending.",
                            "Gmail gönderimleri önce taslak ve açık onay gerektirir."
                          )}
                        </span>
                      )}
                    </div>
                    <button type="submit" className="btn btn-primary" disabled={submitting}>
                      <Send size={14} /> {tx("Send", "Gönder")}
                    </button>
                  </div>
                </form>
              )}
            </section>
          )}
        </div>
      )}
    </>
  );
}
