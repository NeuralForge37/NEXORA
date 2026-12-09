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
  APIConnector,
  ExecutionMode,
  GmailConnectionItem,
  TelegramBotConnectionItem,
  VaultSecretMeta,
  WebhookDelivery,
  WebhookEndpoint,
} from "../../shared/types/api";

export function IntegrationsHubPage() {
  const { activeWorkspace, hasPermission } = useAuth();
  const { t, tx } = useLocale();
  const [connectors, setConnectors] = useState<APIConnector[]>([]);
  const [webhooks, setWebhooks] = useState<WebhookEndpoint[]>([]);
  const [deliveries, setDeliveries] = useState<WebhookDelivery[]>([]);
  const [vaultSecrets, setVaultSecrets] = useState<VaultSecretMeta[]>([]);
  const [tgConnections, setTgConnections] = useState<TelegramBotConnectionItem[]>([]);
  const [gmailConnections, setGmailConnections] = useState<GmailConnectionItem[]>([]);
  const [tgName, setTgName] = useState("Operations Telegram Bot");
  const [tgToken, setTgToken] = useState("");
  const [tgMode, setTgMode] = useState<"SIMULATION" | "SANDBOX" | "LIVE">("SIMULATION");
  const [tgLastWebhookSecret, setTgLastWebhookSecret] = useState<string | null>(null);
  const [gmailEmail, setGmailEmail] = useState("");
  const [gmailAccessToken, setGmailAccessToken] = useState("");
  const [gmailMode, setGmailMode] = useState<"SIMULATION" | "SANDBOX" | "LIVE">("SIMULATION");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Connector form
  const [cName, setCName] = useState("");
  const [cSlug, setCSlug] = useState("");
  const [cUrl, setCUrl] = useState("");
  const [cAuthType, setCAuthType] = useState<"NONE" | "API_KEY_VAULT" | "BEARER_VAULT">("NONE");
  const [cSecretId, setCSecretId] = useState("");
  const [cEnv, setCEnv] = useState<ExecutionMode>("LOCAL");

  // Webhook form
  const [wDir, setWDir] = useState<"INBOUND" | "OUTBOUND">("INBOUND");
  const [wName, setWName] = useState("");
  const [wSlug, setWSlug] = useState("");
  const [wTargetUrl, setWTargetUrl] = useState("");
  const [wSecretId, setWSecretId] = useState("");

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const promises: Array<Promise<unknown>> = [];
      if (hasPermission("connectors:read")) {
        promises.push(
          apiRequest<APIConnector[]>("/integrations/connectors").then((r) => setConnectors(r.data)),
          apiRequest<TelegramBotConnectionItem[]>("/telegram/connections")
            .then((r) => setTgConnections(Array.isArray(r) ? (r as unknown as TelegramBotConnectionItem[]) : Array.isArray(r.data) ? r.data : []))
            .catch(() => null),
          apiRequest<GmailConnectionItem[]>("/gmail/connections")
            .then((r) => setGmailConnections(Array.isArray(r) ? (r as unknown as GmailConnectionItem[]) : Array.isArray(r.data) ? r.data : []))
            .catch(() => null)
        );
      }
      if (hasPermission("webhooks:history:read")) {
        promises.push(
          apiRequest<WebhookEndpoint[]>("/integrations/webhooks").then((r) => setWebhooks(r.data)),
          apiRequest<WebhookDelivery[]>("/integrations/webhooks/deliveries?limit=25").then((r) =>
            setDeliveries(r.data)
          )
        );
      }
      if (hasPermission("vault:read_meta")) {
        promises.push(
          apiRequest<VaultSecretMeta[]>("/vault/secrets").then((r) => setVaultSecrets(r.data))
        );
      }
      await Promise.all(promises);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : tx("Failed to load API & Webhook Hub.", "API ve Webhook Merkezi yüklenemedi."));
    } finally {
      setLoading(false);
    }
  }, [hasPermission, tx]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  async function handleCreateConnector(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      await apiRequest("/integrations/connectors", {
        method: "POST",
        body: JSON.stringify({
          name: cName,
          slug: cSlug,
          base_url: cUrl,
          auth_type: cAuthType,
          vault_secret_id: cAuthType === "NONE" ? null : cSecretId || null,
          environment_mode: cEnv,
          workspace_id: activeWorkspace?.id ?? null,
          allowed_methods: ["GET", "POST"],
        }),
      });
      setNotice(tx(`Registered API connector "${cName}".`, `"${cName}" API bağlayıcısı kaydedildi.`));
      setCName("");
      setCSlug("");
      setCUrl("");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : tx("Connector registration failed.", "Bağlayıcı kaydı başarısız."));
    }
  }

  async function handleDisableConnector(id: string) {
    setError(null);
    try {
      await apiRequest(`/integrations/connectors/${id}/disable`, { method: "POST" });
      setNotice(tx("Connector disabled.", "Bağlayıcı devre dışı bırakıldı."));
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : tx("Disable failed.", "Devre dışı bırakma başarısız."));
    }
  }

  async function handleCreateWebhook(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      await apiRequest("/integrations/webhooks", {
        method: "POST",
        body: JSON.stringify({
          direction: wDir,
          name: wName,
          slug: wSlug,
          target_url: wDir === "OUTBOUND" ? wTargetUrl : null,
          vault_secret_id: wSecretId,
          workspace_id: activeWorkspace?.id ?? null,
          environment_mode: "LOCAL",
        }),
      });
      setNotice(tx(`Registered ${wDir} HMAC-SHA256 webhook "${wName}".`, `${wDir} HMAC-SHA256 webhook "${wName}" kaydedildi.`));
      setWName("");
      setWSlug("");
      setWTargetUrl("");
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : tx("Webhook registration failed.", "Webhook kaydı başarısız."));
    }
  }

  async function handleConnectTelegram(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      const res = await apiRequest<TelegramBotConnectionItem>("/telegram/connections", {
        method: "POST",
        body: JSON.stringify({
          name: tgName,
          bot_token: tgToken,
          workspace_id: activeWorkspace?.id ?? null,
          environment_mode: tgMode,
        }),
      });
      const item = (res.data ?? res) as TelegramBotConnectionItem;
      setTgToken("");
      setTgLastWebhookSecret(item.webhook_secret_token ?? null);
      setNotice(
        tx(
          `Telegram bot "${item.name}" encrypted in Vault. Webhook path: ${item.webhook_path}`,
          `"${item.name}" Telegram botu Kasa'da şifrelendi. Webhook yolu: ${item.webhook_path}`
        )
      );
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : tx("Telegram connection failed.", "Telegram bağlantısı başarısız."));
    }
  }

  async function handleTestTelegram(id: string) {
    setError(null);
    try {
      const res = await apiRequest<{ status: string; message: string }>(`/telegram/connections/${id}/test`, {
        method: "POST",
      });
      const payload = (res.data ?? res) as { status: string; message: string };
      setNotice(`${payload.status}: ${payload.message}`);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : tx("Telegram test failed.", "Telegram testi başarısız."));
    }
  }

  async function handleDisconnectTelegram(id: string) {
    setError(null);
    try {
      await apiRequest(`/telegram/connections/${id}`, { method: "DELETE" });
      setNotice(tx("Telegram bot disconnected and Vault token destroyed.", "Telegram botu ayrıldı ve Kasa token'ı silindi."));
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : tx("Disconnect failed.", "Bağlantı kesme başarısız."));
    }
  }

  async function handleConnectGmail(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      const res = await apiRequest<GmailConnectionItem>("/gmail/connections", {
        method: "POST",
        body: JSON.stringify({
          account_email: gmailEmail,
          access_token: gmailAccessToken,
          workspace_id: activeWorkspace?.id ?? null,
          require_approval_to_send: true,
          environment_mode: gmailMode,
        }),
      });
      const item = (res.data ?? res) as GmailConnectionItem;
      setGmailAccessToken("");
      setNotice(
        tx(
          `Gmail mailbox ${item.account_email} connected (approval-gated outbound send enabled).`,
          `${item.account_email} Gmail hesabı bağlandı (gönderim öncesi insan onayı etkin).`
        )
      );
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : tx("Gmail connection failed.", "Gmail bağlantısı başarısız."));
    }
  }

  async function handleTestGmail(id: string) {
    setError(null);
    try {
      const res = await apiRequest<{ status: string; message: string }>(`/gmail/connections/${id}/test`, {
        method: "POST",
      });
      const payload = (res.data ?? res) as { status: string; message: string };
      setNotice(`${payload.status}: ${payload.message}`);
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : tx("Gmail test failed.", "Gmail testi başarısız."));
    }
  }

  async function handleSendTelegramTest(id: string) {
    setError(null);
    setNotice(null);
    try {
      const res = await apiRequest<{ delivery_status: string; execution_mode: string }>(
        `/telegram/connections/${id}/send`,
        {
          method: "POST",
          body: JSON.stringify({
            chat_id: "sim_ops_chat_1",
            text: "NEXORA operational connectivity test message.",
          }),
        }
      );
      const data = (res.data ?? res) as { delivery_status: string; execution_mode: string };
      setNotice(
        tx(
          `Telegram test dispatched (${data.delivery_status} · ${data.execution_mode}).`,
          `Telegram testi gönderildi (${data.delivery_status} · ${data.execution_mode}).`
        )
      );
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : tx("Telegram test send failed.", "Telegram test gönderimi başarısız.")
      );
    }
  }

  async function handleSimulateGmailTriageAndDraft(id: string) {
    setError(null);
    setNotice(null);
    try {
      const ingRes = await apiRequest<{ id: string; priority: string; labels: string[] }>(
        `/gmail/connections/${id}/ingest`,
        {
          method: "POST",
          body: JSON.stringify({
            sender_email: "customer@demo-company.example",
            sender_name: "Deniz Arslan",
            subject: "Quote request for annual automation license",
            body_text: "Hello, could you share enterprise pricing and onboarding timeline?",
          }),
        }
      );
      const conv = (ingRes.data ?? ingRes) as { id: string; priority: string; labels: string[] };
      await apiRequest(`/gmail/connections/${id}/drafts`, {
        method: "POST",
        body: JSON.stringify({
          to_email: "customer@demo-company.example",
          subject: "Re: Quote request for annual automation license",
          body_text:
            "Thank you for reaching out. Our team has prepared your NEXORA pilot proposal for review.",
          conversation_id: conv.id,
        }),
      });
      setNotice(
        tx(
          `Gmail triage completed (${conv.labels?.join(", ") || "SALES"} · ${conv.priority}) and approval-gated draft created. Open Unified Inbox to approve & send.`,
          `Gmail sınıflandırması tamamlandı (${conv.labels?.join(", ") || "SALES"} · ${conv.priority}) ve onay bekleyen taslak oluşturuldu. Onaylayıp göndermek için Birleşik Gelen Kutusunu açın.`
        )
      );
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : tx("Gmail triage/draft simulation failed.", "Gmail sınıflandırma/taslak simülasyonu başarısız.")
      );
    }
  }

  async function handleRevokeGmail(id: string) {
    setError(null);
    try {
      await apiRequest(`/gmail/connections/${id}`, { method: "DELETE" });
      setNotice(tx("Gmail OAuth credentials revoked and deleted from Vault.", "Gmail OAuth yetkileri iptal edildi ve Kasa'dan silindi."));
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : tx("Gmail revoke failed.", "Gmail iptali başarısız."));
    }
  }

  return (
    <>
      <div className="page-header">
        <div>
          <h1>{t("page.integrations.title")}</h1>
          <p className="page-subtitle">
            {t("page.integrations.subtitle")}
          </p>
        </div>
        <ModeBadge mode="LOCAL" />
      </div>

      <ErrorBanner error={error} onDismiss={() => setError(null)} />
      {notice && (
        <div className="card" style={{ marginBottom: 16, borderLeft: "4px solid var(--accent)" }}>
          {notice}
        </div>
      )}

      {loading ? (
        <LoadingState label={tx("Loading connectors and webhooks...", "Bağlayıcılar ve webhook'lar yükleniyor...")} />
      ) : (
        <div style={{ display: "grid", gap: 16 }}>
          <div className="grid-cards">
            {hasPermission("connectors:write") && (
              <section className="card">
                <h2 style={{ marginTop: 0, fontSize: 17 }}>{tx("Register API Connector", "API Bağlayıcısı Kaydet")}</h2>
                <form
                  onSubmit={(e) => void handleCreateConnector(e)}
                  style={{ display: "grid", gap: 8 }}
                >
                  <input
                    className="input"
                    placeholder={tx("Connector name", "Bağlayıcı adı")}
                    value={cName}
                    onChange={(e) => setCName(e.target.value)}
                    required
                  />
                  <input
                    className="input"
                    placeholder={tx("slug (e.g. erp-orders-api)", "kısa ad (örn. erp-siparis-api)")}
                    value={cSlug}
                    onChange={(e) => setCSlug(e.target.value)}
                    required
                  />
                  <input
                    className="input"
                    placeholder="https://allowlisted-api.example.com"
                    value={cUrl}
                    onChange={(e) => setCUrl(e.target.value)}
                    required
                  />
                  <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                    <select
                      className="select"
                      value={cAuthType}
                      onChange={(e) =>
                        setCAuthType(e.target.value as "NONE" | "API_KEY_VAULT" | "BEARER_VAULT")
                      }
                    >
                      <option value="NONE">{tx("Auth: NONE", "Kimlik: YOK")}</option>
                      <option value="API_KEY_VAULT">{tx("Auth: API_KEY_VAULT", "Kimlik: API_KEY_VAULT")}</option>
                      <option value="BEARER_VAULT">{tx("Auth: BEARER_VAULT", "Kimlik: BEARER_VAULT")}</option>
                    </select>
                    <select
                      className="select"
                      value={cEnv}
                      onChange={(e) => setCEnv(e.target.value as ExecutionMode)}
                    >
                      <option value="LOCAL">{tx("Env: LOCAL", "Ortam: LOCAL")}</option>
                      <option value="SANDBOX">{tx("Env: SANDBOX", "Ortam: SANDBOX")}</option>
                      <option value="LIVE">{tx("Env: LIVE", "Ortam: LIVE")}</option>
                    </select>
                  </div>
                  {cAuthType !== "NONE" && (
                    <select
                      className="select"
                      value={cSecretId}
                      onChange={(e) => setCSecretId(e.target.value)}
                      required
                    >
                      <option value="">{tx("Select Vault Secret...", "Kasa Gizli Anahtarı Seçin...")}</option>
                      {vaultSecrets.map((s) => (
                        <option key={s.id} value={s.id}>
                          {s.name} ({s.provider})
                        </option>
                      ))}
                    </select>
                  )}
                  <button type="submit" className="btn btn-primary">
                    {tx("Register Connector", "Bağlayıcıyı Kaydet")}
                  </button>
                </form>
              </section>
            )}

            {hasPermission("webhooks:manage") && (
              <section className="card">
                <h2 style={{ marginTop: 0, fontSize: 17 }}>{tx("Register Signed Webhook", "İmzalı Webhook Kaydet")}</h2>
                <form
                  onSubmit={(e) => void handleCreateWebhook(e)}
                  style={{ display: "grid", gap: 8 }}
                >
                  <select
                    className="select"
                    value={wDir}
                    onChange={(e) => setWDir(e.target.value as "INBOUND" | "OUTBOUND")}
                  >
                    <option value="INBOUND">{tx("Direction: INBOUND (Receive Signed Events)", "Yön: GELEN (İmzalı Olay Al)")}</option>
                    <option value="OUTBOUND">{tx("Direction: OUTBOUND (Dispatch Signed Events)", "Yön: GİDEN (İmzalı Olay Gönder)")}</option>
                  </select>
                  <input
                    className="input"
                    placeholder={tx("Webhook name", "Webhook adı")}
                    value={wName}
                    onChange={(e) => setWName(e.target.value)}
                    required
                  />
                  <input
                    className="input"
                    placeholder={tx("slug (e.g. billing-events-hook)", "kısa ad (örn. fatura-olaylari)")}
                    value={wSlug}
                    onChange={(e) => setWSlug(e.target.value)}
                    required
                  />
                  {wDir === "OUTBOUND" && (
                    <input
                      className="input"
                      placeholder="https://allowlisted-receiver.example.com/hook"
                      value={wTargetUrl}
                      onChange={(e) => setWTargetUrl(e.target.value)}
                      required
                    />
                  )}
                  <select
                    className="select"
                    value={wSecretId}
                    onChange={(e) => setWSecretId(e.target.value)}
                    required
                  >
                    <option value="">{tx("Select Vault HMAC Signing Secret...", "Kasa HMAC İmzalama Anahtarı Seçin...")}</option>
                    {vaultSecrets.map((s) => (
                      <option key={s.id} value={s.id}>
                        {s.name} ({s.masked_preview})
                      </option>
                    ))}
                  </select>
                  <button type="submit" className="btn btn-primary">
                    {tx("Register Webhook", "Webhook Kaydet")}
                  </button>
                </form>
              </section>
            )}
          </div>

          <section className="card">
            <h2 style={{ marginTop: 0, fontSize: 17 }}>{tx(`API Connectors (${connectors.length})`, `API Bağlayıcıları (${connectors.length})`)}</h2>
            {connectors.length === 0 ? (
              <EmptyState
                title={tx("No API connectors registered", "Kayıtlı API bağlayıcısı yok")}
                description={tx("Register an authorized REST connector above to connect external company APIs.", "Harici şirket API'lerini bağlamak için yukarıdan yetkili bir REST bağlayıcısı kaydedin.")}
              />
            ) : (
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th>{tx("Connector", "Bağlayıcı")}</th>
                      <th>{tx("Base URL", "Temel URL")}</th>
                      <th>{tx("Auth / Env", "Kimlik / Ortam")}</th>
                      <th>{tx("Status / Health", "Durum / Sağlık")}</th>
                      <th>{t("common.actions")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {connectors.map((c) => (
                      <tr key={c.id}>
                        <td>
                          <strong>{c.name}</strong> (<code>{c.slug}</code>)
                        </td>
                        <td style={{ fontSize: 12 }}>{c.base_url}</td>
                        <td>
                          {c.auth_type} • <ModeBadge mode={c.environment_mode} />
                        </td>
                        <td>
                          {c.status} / {c.health_status}
                        </td>
                        <td>
                          {hasPermission("connectors:disable") && c.status === "ENABLED" && (
                            <button
                              type="button"
                              className="btn"
                              onClick={() => void handleDisableConnector(c.id)}
                            >
                              {tx("Disable", "Devre Dışı Bırak")}
                            </button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          <section className="card">
            <h2 style={{ marginTop: 0, fontSize: 17 }}>
              {tx(
                `Webhooks (${webhooks.length}) & Recent Deliveries (${deliveries.length})`,
                `Webhook'lar (${webhooks.length}) ve Son Teslimatlar (${deliveries.length})`
              )}
            </h2>
            {webhooks.length === 0 ? (
              <EmptyState
                title={tx("No webhooks registered", "Kayıtlı webhook yok")}
                description={tx("Register a Vault-backed HMAC-SHA256 webhook above.", "Yukarıdan Kasa destekli bir HMAC-SHA256 webhook kaydedin.")}
              />
            ) : (
              <div className="table-wrap" style={{ marginBottom: 14 }}>
                <table className="table">
                  <thead>
                    <tr>
                      <th>Webhook</th>
                      <th>{tx("Direction", "Yön")}</th>
                      <th>{tx("HMAC Signing", "HMAC İmzalama")}</th>
                      <th>{tx("Endpoint / Target", "Uç Nokta / Hedef")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {webhooks.map((w) => (
                      <tr key={w.id}>
                        <td>
                          <strong>{w.name}</strong> (<code>{w.slug}</code>)
                        </td>
                        <td>{w.direction}</td>
                        <td>{w.signature_configured ? tx("HMAC-SHA256 (Vault)", "HMAC-SHA256 (Kasa)") : tx("Unconfigured", "Yapılandırılmamış")}</td>
                        <td style={{ fontSize: 12 }}>{w.inbound_path || w.target_url}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {deliveries.length > 0 && (
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th>{tx("Event", "Olay")}</th>
                      <th>{tx("Direction", "Yön")}</th>
                      <th>{t("common.status")}</th>
                      <th>{tx("Idempotency Key", "Tekrarlanabilirlik Anahtarı")}</th>
                      <th>{tx("Sig / Attempts", "İmza / Deneme")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {deliveries.map((d) => (
                      <tr key={d.id}>
                        <td>{d.event_type}</td>
                        <td>{d.direction}</td>
                        <td>
                          <span className="badge badge-neutral">{d.status}</span>
                        </td>
                        <td style={{ fontSize: 12 }}>{d.idempotency_key ?? "-"}</td>
                        <td style={{ fontSize: 12 }}>
                          {d.signature_valid ? tx("Valid", "Geçerli") : tx("Rejected", "Reddedildi")} • {d.attempt_count}x
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          <section className="card">
            <h2 style={{ marginTop: 0, fontSize: 17 }}>
              {tx("Telegram Bot Connections (Vault-Encrypted)", "Telegram Bot Bağlantıları (Kasa Şifreli)")}
            </h2>
            {tgLastWebhookSecret && (
              <div
                style={{
                  padding: 10,
                  marginBottom: 10,
                  borderRadius: 8,
                  border: "1px solid var(--accent)",
                  background: "var(--bg-subtle)",
                  fontSize: 12,
                }}
              >
                <strong>{tx("One-time X-Telegram-Bot-Api-Secret-Token:", "Tek seferlik X-Telegram-Bot-Api-Secret-Token:")}</strong>{" "}
                <code className="mono">{tgLastWebhookSecret}</code>
              </div>
            )}
            {hasPermission("connectors:write") && (
              <form onSubmit={(e) => void handleConnectTelegram(e)} style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 12 }}>
                <input
                  className="input"
                  style={{ width: 190 }}
                  required
                  value={tgName}
                  onChange={(e) => setTgName(e.target.value)}
                  placeholder={tx("Bot display name", "Bot adı")}
                />
                <input
                  type="password"
                  className="input mono"
                  style={{ flex: 1, minWidth: 220 }}
                  required
                  value={tgToken}
                  onChange={(e) => setTgToken(e.target.value)}
                  placeholder="123456789:AA... (BotFather token)"
                />
                <select
                  className="select"
                  style={{ width: "auto" }}
                  value={tgMode}
                  onChange={(e) => setTgMode(e.target.value as "SIMULATION" | "SANDBOX" | "LIVE")}
                >
                  <option value="SIMULATION">SIMULATION</option>
                  <option value="SANDBOX">SANDBOX</option>
                  <option value="LIVE">LIVE</option>
                </select>
                <button type="submit" className="btn btn-primary">
                  {tx("Connect Telegram Bot", "Telegram Botu Bağla")}
                </button>
              </form>
            )}
            {tgConnections.length === 0 ? (
              <EmptyState
                title={tx("No Telegram bots connected", "Bağlı Telegram botu yok")}
                description={tx("Connect a BotFather token to enable webhook triage and Unified Inbox routing.", "Webhook işleme ve Birleşik Gelen Kutusu yönlendirmesi için BotFather token'ı bağlayın.")}
              />
            ) : (
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th>{tx("Bot", "Bot")}</th>
                      <th>{tx("Webhook Endpoint", "Webhook Yolu")}</th>
                      <th>{t("common.status")}</th>
                      <th>{t("common.actions")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {tgConnections.map((b) => (
                      <tr key={b.id}>
                        <td>
                          <strong>{b.name}</strong> {b.bot_username ? `(@${b.bot_username})` : ""}
                          <div className="mono" style={{ fontSize: 11 }}>{b.masked_token_preview}</div>
                        </td>
                        <td className="mono" style={{ fontSize: 11 }}>{b.webhook_path}</td>
                        <td><ModeBadge mode={b.connection_status} /></td>
                        <td style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                          <button type="button" className="btn" onClick={() => void handleTestTelegram(b.id)}>
                            {tx("Test", "Test Et")}
                          </button>
                          {b.connection_status !== "REVOKED" && (
                            <>
                              <button type="button" className="btn" onClick={() => void handleSendTelegramTest(b.id)}>
                                {tx("Send Test", "Test Mesajı")}
                              </button>
                              <button type="button" className="btn" onClick={() => void handleDisconnectTelegram(b.id)}>
                                {tx("Disconnect", "Ayır")}
                              </button>
                            </>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          <section className="card">
            <h2 style={{ marginTop: 0, fontSize: 17 }}>
              {tx("Gmail / Google Workspace Connections (Approval-Gated Send)", "Gmail / Google Workspace Bağlantıları (Onay Korumalı Gönderim)")}
            </h2>
            {hasPermission("connectors:write") && (
              <form onSubmit={(e) => void handleConnectGmail(e)} style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 12 }}>
                <input
                  type="email"
                  className="input"
                  style={{ width: 220 }}
                  required
                  value={gmailEmail}
                  onChange={(e) => setGmailEmail(e.target.value)}
                  placeholder="ops@company.com"
                />
                <input
                  type="password"
                  className="input mono"
                  style={{ flex: 1, minWidth: 220 }}
                  required
                  value={gmailAccessToken}
                  onChange={(e) => setGmailAccessToken(e.target.value)}
                  placeholder={tx("OAuth Access Token (stored in Vault)", "OAuth Erişim Token'ı (Kasa'da saklanır)")}
                />
                <select
                  className="select"
                  style={{ width: "auto" }}
                  value={gmailMode}
                  onChange={(e) => setGmailMode(e.target.value as "SIMULATION" | "SANDBOX" | "LIVE")}
                >
                  <option value="SIMULATION">SIMULATION</option>
                  <option value="SANDBOX">SANDBOX</option>
                  <option value="LIVE">LIVE</option>
                </select>
                <button type="submit" className="btn btn-primary">
                  {tx("Connect Gmail", "Gmail Bağla")}
                </button>
              </form>
            )}
            {gmailConnections.length === 0 ? (
              <EmptyState
                title={tx("No Gmail accounts connected", "Bağlı Gmail hesabı yok")}
                description={tx("Connect Gmail to classify inbound mail and create safe reply drafts without unauthorized auto-sending.", "Gelen e-postaları sınıflandırmak ve izinsiz gönderim yapmadan güvenli cevap taslağı oluşturmak için Gmail bağlayın.")}
              />
            ) : (
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th>{tx("Mailbox", "Posta Kutusu")}</th>
                      <th>{tx("Approval Gate", "Onay Kapısı")}</th>
                      <th>{t("common.status")}</th>
                      <th>{t("common.actions")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {gmailConnections.map((g) => (
                      <tr key={g.id}>
                        <td><strong>{g.account_email}</strong></td>
                        <td>{g.require_approval_to_send ? tx("Required before send", "Gönderim öncesi zorunlu") : tx("Optional", "İsteğe bağlı")}</td>
                        <td><ModeBadge mode={g.connection_status} /></td>
                        <td style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                          <button type="button" className="btn" onClick={() => void handleTestGmail(g.id)}>
                            {tx("Test", "Test Et")}
                          </button>
                          {g.connection_status !== "REVOKED" && (
                            <>
                              <button
                                type="button"
                                className="btn"
                                onClick={() => void handleSimulateGmailTriageAndDraft(g.id)}
                              >
                                {tx("Simulate Triage + Draft", "Sınıflandırma + Taslak")}
                              </button>
                              <button type="button" className="btn" onClick={() => void handleRevokeGmail(g.id)}>
                                {tx("Revoke", "İptal Et")}
                              </button>
                            </>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </div>
      )}
    </>
  );
}
