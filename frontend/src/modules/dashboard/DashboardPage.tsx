import { useCallback, useEffect, useState } from "react";
import {
  ArrowRight,
  Bot,
  CalendarClock,
  GitBranch,
  Mail,
  MessageSquare,
  Send,
  ShieldCheck,
  Users,
} from "lucide-react";
import { Link } from "react-router-dom";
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
  BYOKCredentialItem,
  DashboardSummary,
  InboxChannelStatusItem,
} from "../../shared/types/api";

interface BusinessUseCase {
  id: string;
  icon: React.ReactNode;
  titleEn: string;
  titleTr: string;
  descEn: string;
  descTr: string;
  status: "TESTED" | "SIMULATION" | "NOT CONNECTED";
  statusNoteEn: string;
  statusNoteTr: string;
  to: string;
  ctaEn: string;
  ctaTr: string;
}

const SMB_USE_CASES: BusinessUseCase[] = [
  {
    id: "whatsapp-qa",
    icon: <MessageSquare size={18} style={{ color: "var(--nx-live)" }} />,
    titleEn: "Answer Customer Questions on WhatsApp",
    titleTr: "WhatsApp Müşteri Sorularını Yanıtlama",
    descEn: "Draft replies with 24-hour window compliance and human approval before sending.",
    descTr: "24 saat penceresi uyumu ve gönderim öncesi insan onayı ile müşteri yanıt taslakları oluşturun.",
    status: "SIMULATION",
    statusNoteEn: "Local simulation ready · Live Meta Cloud API not connected",
    statusNoteTr: "Yerel simülasyon hazır · Canlı Meta Cloud API bağlı değil",
    to: "/whatsapp",
    ctaEn: "Open WhatsApp Hub",
    ctaTr: "WhatsApp Merkezini Aç",
  },
  {
    id: "gmail-triage",
    icon: <Mail size={18} style={{ color: "var(--nx-primary-bright)" }} />,
    titleEn: "Classify Incoming Emails & Draft Replies (Gmail)",
    titleTr: "Gelen E-postaları Sınıflandırma ve Taslak Cevap (Gmail)",
    descEn: "Connect Google Workspace OAuth to classify inbox threads and prepare reviewable drafts.",
    descTr: "Gelen e-postaları sınıflandırmak ve onaylanabilir taslaklar hazırlamak için Google Workspace bağlayın.",
    status: "NOT CONNECTED",
    statusNoteEn: "Requires Google Workspace OAuth credentials",
    statusNoteTr: "Google Workspace OAuth kimlik bilgileri gerekir",
    to: "/marketplace",
    ctaEn: "Setup in Integrations",
    ctaTr: "Entegrasyonlarda Kur",
  },
  {
    id: "telegram-alerts",
    icon: <Send size={18} style={{ color: "var(--nx-sandbox)" }} />,
    titleEn: "Operations Notifications via Telegram",
    titleTr: "Telegram Üzerinden Operasyon Bildirimleri",
    descEn: "Dispatch workflow alerts and escalation notices through an allowlisted Telegram Bot webhook connector.",
    descTr: "İzin listeli Telegram Bot webhook bağlayıcısı ile iş akışı uyarıları ve eskalasyon bildirimleri gönderin.",
    status: "NOT CONNECTED",
    statusNoteEn: "Configure Bot API connector in API & Webhooks",
    statusNoteTr: "API ve Webhook ekranından Bot API bağlayıcısı kurun",
    to: "/integrations",
    ctaEn: "Configure Connector",
    ctaTr: "Bağlayıcıyı Ayarla",
  },
  {
    id: "crm-lead-sync",
    icon: <Users size={18} style={{ color: "var(--nx-tested)" }} />,
    titleEn: "Capture & Sync New Customers into CRM",
    titleTr: "Yeni Müşteri Kayıtlarını CRM'e Aktarma",
    descEn: "Convert leads into companies, contacts, and pipeline deals manually, via CSV, or via workflows.",
    descTr: "Aday müşterileri manuel, CSV veya iş akışlarıyla otomatik olarak şirket, kişi ve satış fırsatına dönüştürün.",
    status: "TESTED",
    statusNoteEn: "Working live on your local NEXORA database",
    statusNoteTr: "Yerel NEXORA veritabanınızda çalışır durumda",
    to: "/crm",
    ctaEn: "Open Customers & CRM",
    ctaTr: "Müşteriler ve CRM'i Aç",
  },
  {
    id: "followup-reminders",
    icon: <CalendarClock size={18} style={{ color: "var(--nx-simulation)" }} />,
    titleEn: "Appointment & Follow-Up Reminders",
    titleTr: "Randevu ve Takip Hatırlatmaları",
    descEn: "Track overdue operational tasks, assign owners, and emit internal inbox notifications.",
    descTr: "Geciken operasyon görevlerini izleyin, sorumlulara atayın ve gelen kutusu bildirimleri oluşturun.",
    status: "TESTED",
    statusNoteEn: "Tasks & internal notifications operational",
    statusNoteTr: "Görevler ve dahili bildirimler aktif",
    to: "/operations",
    ctaEn: "Manage Tasks",
    ctaTr: "Görevleri Yönet",
  },
  {
    id: "ai-routing",
    icon: <Bot size={18} style={{ color: "var(--nx-primary-bright)" }} />,
    titleEn: "Route Requests to Specialist AI Agents",
    titleTr: "Gelen Talepleri İlgili AI Ajanına Yönlendirme",
    descEn: "Chat with AI agents connected to your CRM and Knowledge Base with persistent session memory.",
    descTr: "CRM ve Bilgi Tabanınıza bağlı, kalıcı oturum hafızalı AI ajanlarınıza doğal dille görev verin.",
    status: "TESTED",
    statusNoteEn: "Works offline (Simulation) or live via BYOK / Gemini key",
    statusNoteTr: "Çevrimdışı (Simülasyon) veya BYOK / Gemini anahtarıyla canlı",
    to: "/agents",
    ctaEn: "Give AI Agent a Task",
    ctaTr: "AI Ajanına Görev Ver",
  },
  {
    id: "hitl-approvals",
    icon: <ShieldCheck size={18} style={{ color: "var(--nx-live)" }} />,
    titleEn: "Human-Approved Payments, Records & Outbound Actions",
    titleTr: "İnsan Onaylı Ödeme, Kayıt ve Dış Mesajlaşma İşlemleri",
    descEn: "Every sensitive write or outbound send pauses safely in the Unified Approval Center until approved.",
    descTr: "Hassas kayıt değişiklikleri ve dış mesajlar onaylanana kadar Birleşik Onay Merkezinde güvenle bekler.",
    status: "TESTED",
    statusNoteEn: "Single-use approval gates active across agents & workflows",
    statusNoteTr: "Ajanlar ve iş akışlarında tek kullanımlık onay kapıları aktif",
    to: "/approvals",
    ctaEn: "Review Approvals",
    ctaTr: "Onayları İncele",
  },
];

export function DashboardPage() {
  const { activeWorkspace, hasPermission } = useAuth();
  const { t, tx } = useLocale();
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [liveChannels, setLiveChannels] = useState<InboxChannelStatusItem[]>([]);
  const [byokCount, setByokCount] = useState<number>(0);
  const [scopeAllWorkspaces, setScopeAllWorkspaces] = useState(true);
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const canReadInbox = hasPermission("notifications:read");
  const canReadByok = hasPermission("byok:read");

  const loadDashboard = useCallback(async () => {
    setLoading(true);
    setError(null);
    const params = new URLSearchParams();
    if (!scopeAllWorkspaces && activeWorkspace) {
      params.set("workspace_id", activeWorkspace.id);
    }
    if (dateFrom) params.set("date_from", dateFrom);
    if (dateTo) params.set("date_to", dateTo);
    const qs = params.toString() ? `?${params.toString()}` : "";
    try {
      const [res, chRes, byokRes] = await Promise.all([
        apiRequest<DashboardSummary>(`/dashboard/summary${qs}`),
        canReadInbox
          ? apiRequest<{ channels: InboxChannelStatusItem[] }>("/inbox/channels").catch(() => null)
          : Promise.resolve(null),
        canReadByok
          ? apiRequest<BYOKCredentialItem[]>("/byok/credentials").catch(() => null)
          : Promise.resolve(null),
      ]);
      setSummary(res.data);
      const chList = Array.isArray(
        (chRes as unknown as { channels?: InboxChannelStatusItem[] })?.channels
      )
        ? (chRes as unknown as { channels: InboxChannelStatusItem[] }).channels
        : Array.isArray(chRes?.data?.channels)
        ? chRes.data.channels
        : [];
      setLiveChannels(chList);
      if (Array.isArray(byokRes?.data)) {
        setByokCount(byokRes.data.filter((c) => c.status !== "REVOKED").length);
      }
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : tx("Failed to load dashboard summary.", "Panel özeti yüklenemedi.")
      );
    } finally {
      setLoading(false);
    }
  }, [activeWorkspace, canReadByok, canReadInbox, dateFrom, dateTo, scopeAllWorkspaces, tx]);

  useEffect(() => {
    void loadDashboard();
  }, [loadDashboard]);

  const chartBars = summary
    ? [
        {
          label: tx("Companies", "Şirketler"),
          value: summary.crm.active_companies,
          color: "var(--nx-primary)",
        },
        {
          label: tx("Contacts", "Kişiler"),
          value: summary.crm.total_contacts,
          color: "var(--nx-ultraviolet)",
        },
        {
          label: tx("Open Deals", "Açık Fırsatlar"),
          value: summary.crm.open_opportunities,
          color: "var(--nx-live)",
        },
        {
          label: tx("Open Tasks", "Açık Görevler"),
          value: summary.operations.open_tasks,
          color: "var(--nx-simulation)",
        },
        {
          label: tx("Completed", "Tamamlanan"),
          value: summary.operations.completed_tasks,
          color: "var(--nx-sandbox)",
        },
      ]
    : [];
  const maxBar = Math.max(1, ...chartBars.map((b) => b.value));

  return (
    <>
      <div className="page-header">
        <div>
          <h1>{t("page.dashboard.title")}</h1>
          <p className="page-subtitle">
            {tx(
              "Automate business tasks, connect customer channels, assign work to AI agents, and review pending approvals in one clear workspace.",
              "İşletme görevlerinizi otomatikleştirin, müşteri kanallarınızı bağlayın, AI ajanlarınıza görev verin ve onay bekleyen işlemleri tek ekrandan yönetin."
            )}
          </p>
        </div>

        <div className="topbar-controls">
          <label style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 13 }}>
            <input
              type="checkbox"
              checked={scopeAllWorkspaces}
              onChange={(e) => setScopeAllWorkspaces(e.target.checked)}
            />
            <span>{t("common.allWorkspaces")}</span>
          </label>
          <input
            aria-label={tx("Date from", "Başlangıç tarihi")}
            type="date"
            className="input"
            style={{ width: "auto" }}
            value={dateFrom}
            onChange={(e) => setDateFrom(e.target.value)}
          />
          <input
            aria-label={tx("Date to", "Bitiş tarihi")}
            type="date"
            className="input"
            style={{ width: "auto" }}
            value={dateTo}
            onChange={(e) => setDateTo(e.target.value)}
          />
          <button type="button" className="btn btn-primary" onClick={() => void loadDashboard()}>
            {t("common.applyFilter")}
          </button>
        </div>
      </div>

      {/* Primary SMB Action Launcher */}
      <div className="quick-actions-bar" aria-label={tx("Quick business actions", "Hızlı işletme eylemleri")}>
        {hasPermission("agents:read") && (
          <Link to="/agents" className="btn btn-primary">
            <Bot size={15} />
            <span>{tx("Give AI Agent a Task", "AI Ajanına Görev Ver")}</span>
          </Link>
        )}
        {hasPermission("workflows:read") && (
          <Link to="/workflows" className="btn">
            <GitBranch size={15} />
            <span>{tx("Build Visual Automation", "Görsel Otomasyon Oluştur")}</span>
          </Link>
        )}
        {hasPermission("notifications:read") && (
          <Link to="/inbox" className="btn">
            <MessageSquare size={15} />
            <span>{tx("Unified Inbox", "Birleşik Gelen Kutusu")}</span>
          </Link>
        )}
        {hasPermission("connectors:read") && (
          <Link to="/integrations" className="btn">
            <Send size={15} />
            <span>{tx("Connect Telegram / Gmail", "Telegram / Gmail Bağla")}</span>
          </Link>
        )}
        {hasPermission("approvals:read") && (
          <Link to="/approvals" className="btn">
            <ShieldCheck size={15} />
            <span>{tx("Review Pending Approvals", "Bekleyen Onayları Gör")}</span>
          </Link>
        )}
        <Link to="/settings" className="btn">
          <span>{tx("AI Provider & Themes", "AI Sağlayıcı ve Temalar")}</span>
        </Link>
      </div>

      <ErrorBanner error={error} onDismiss={() => setError(null)} />

      {/* Business Quick-Start Onboarding Guide (Nontechnical SMB Flow) */}
      <section className="card" style={{ marginBottom: 16 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8, marginBottom: 10 }}>
          <div>
            <h2 style={{ margin: 0, fontSize: 15 }}>
              {tx("5-Step Business Quick-Start", "5 Adımda İşletme Hızlı Başlangıç")}
            </h2>
            <p style={{ margin: "3px 0 0", fontSize: 12, color: "var(--text-secondary)" }}>
              {tx(
                "Go from workspace setup to your first AI-assisted customer workflow without writing code.",
                "Kod yazmadan çalışma alanı kurulumundan ilk AI destekli müşteri otomasyonunuza geçin."
              )}
            </p>
          </div>
          <Link to="/docs-onboarding" className="btn" style={{ padding: "5px 10px", fontSize: 12 }}>
            {tx("Full Onboarding Guide", "Tam Kurulum Rehberi")} <ArrowRight size={13} />
          </Link>
        </div>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(185px, 1fr))", gap: 8 }}>
          <Link to="/workspaces" style={{ padding: 10, borderRadius: 8, border: "1px solid var(--border)", background: "var(--bg-subtle)", textDecoration: "none", color: "inherit" }}>
            <div style={{ fontSize: 11, fontWeight: 700, color: "var(--nx-live)" }}>
              1. {tx("Workspace Ready", "Çalışma Alanı Hazır")}
            </div>
            <div style={{ fontSize: 12, marginTop: 3 }}>
              {activeWorkspace ? activeWorkspace.name : tx("Organization active", "Organizasyon aktif")}
            </div>
          </Link>
          <Link to="/settings" style={{ padding: 10, borderRadius: 8, border: "1px solid var(--border)", background: "var(--bg-subtle)", textDecoration: "none", color: "inherit" }}>
            <div style={{ fontSize: 11, fontWeight: 700, color: byokCount > 0 ? "var(--nx-live)" : "var(--nx-primary-bright)" }}>
              2. {tx("AI Provider (BYOK)", "AI Sağlayıcı (BYOK)")}
            </div>
            <div style={{ fontSize: 12, marginTop: 3 }}>
              {byokCount > 0
                ? tx(`${byokCount} encrypted key(s)`, `${byokCount} şifreli anahtar`)
                : tx("Connect Gemini / OpenAI / NIM", "Gemini / OpenAI / NIM bağla")}
            </div>
          </Link>
          <Link to="/integrations" style={{ padding: 10, borderRadius: 8, border: "1px solid var(--border)", background: "var(--bg-subtle)", textDecoration: "none", color: "inherit" }}>
            <div style={{ fontSize: 11, fontWeight: 700, color: liveChannels.some((c) => c.channel !== "WEB_CHAT" && c.connected) ? "var(--nx-live)" : "var(--nx-primary-bright)" }}>
              3. {tx("Customer Channels", "Müşteri Kanalları")}
            </div>
            <div style={{ fontSize: 12, marginTop: 3 }}>
              {liveChannels.filter((c) => c.channel !== "WEB_CHAT" && c.connected).length > 0
                ? tx(
                    `${liveChannels.filter((c) => c.channel !== "WEB_CHAT" && c.connected).length} channel(s) connected`,
                    `${liveChannels.filter((c) => c.channel !== "WEB_CHAT" && c.connected).length} kanal bağlı`
                  )
                : tx("Connect WhatsApp / Telegram / Gmail", "WhatsApp / Telegram / Gmail bağla")}
            </div>
          </Link>
          <Link to="/workflows" style={{ padding: 10, borderRadius: 8, border: "1px solid var(--border)", background: "var(--bg-subtle)", textDecoration: "none", color: "inherit" }}>
            <div style={{ fontSize: 11, fontWeight: 700, color: "var(--nx-primary-bright)" }}>
              4. {tx("Business Templates", "Hazır Otomasyonlar")}
            </div>
            <div style={{ fontSize: 12, marginTop: 3 }}>
              {tx("Pick from 10 ready workflows", "10 hazır iş akışından seç")}
            </div>
          </Link>
          <Link to="/agents" style={{ padding: 10, borderRadius: 8, border: "1px solid var(--border)", background: "var(--bg-subtle)", textDecoration: "none", color: "inherit" }}>
            <div style={{ fontSize: 11, fontWeight: 700, color: "var(--nx-primary-bright)" }}>
              5. {tx("Run AI Assistant", "AI Asistanı Çalıştır")}
            </div>
            <div style={{ fontSize: 12, marginTop: 3 }}>
              {tx("Give a task & verify tools", "Görev ver ve araçları gör")}
            </div>
          </Link>
        </div>
      </section>

      {loading || !summary ? (
        <LoadingState
          label={tx("Computing live business overview...", "Canlı işletme özeti hesaplanıyor...")}
        />
      ) : (
        <div style={{ display: "grid", gap: 18 }}>
          {/* Key Business Metrics */}
          <div className="kpi-strip">
            <div className="kpi-card">
              <div className="kpi-label">{t("dash.activeAccounts")}</div>
              <div className="kpi-value">{summary.crm.active_companies}</div>
              <div className="kpi-meta">
                {summary.crm.total_companies} {tx("total", "toplam")} · {summary.crm.total_contacts}{" "}
                {tx("active contacts", "aktif kişi")}
              </div>
            </div>

            <div className="kpi-card accent-lime">
              <div className="kpi-label">{t("dash.pipelineValue")}</div>
              <div className="kpi-value">${summary.crm.pipeline_value}</div>
              <div className="kpi-meta">
                {summary.crm.open_opportunities} {tx("open deals", "açık fırsat")} ·{" "}
                {summary.crm.new_leads} {tx("new leads", "yeni aday")}
              </div>
            </div>

            <div className="kpi-card accent-amber">
              <div className="kpi-label">{t("dash.wonVsLost")}</div>
              <div className="kpi-value">
                {summary.crm.won_opportunities} / {summary.crm.lost_opportunities}
              </div>
              <div className="kpi-meta">
                {tx("Won value", "Kazanılan")}: ${summary.crm.won_value} ·{" "}
                {tx("Win rate", "Kazanma oranı")}:{" "}
                {summary.crm.win_rate_pct === null
                  ? tx("N/A (no closed deals)", "Yok (kapalı fırsat yok)")
                  : `${summary.crm.win_rate_pct}%`}
              </div>
            </div>

            <div className="kpi-card accent-magenta">
              <div className="kpi-label">{t("dash.operationalTasks")}</div>
              <div className="kpi-value">
                {summary.operations.open_tasks} {tx("Open", "Açık")}
              </div>
              <div className="kpi-meta">
                {summary.operations.completed_tasks} {tx("completed", "tamamlandı")} ·{" "}
                {summary.operations.overdue_tasks} {tx("overdue", "gecikmiş")} ·{" "}
                {summary.operations.unassigned_tasks} {tx("unassigned", "atanmamış")}
              </div>
            </div>
          </div>

          {/* Section 5: Real Business Use Cases with Honest Statuses */}
          <section className="card" aria-label={tx("What can you automate in NEXORA", "NEXORA ile neleri otomatikleştirebilirsiniz")}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 12, flexWrap: "wrap", marginBottom: 14 }}>
              <div>
                <h2 style={{ margin: 0, fontSize: 17 }}>
                  {tx("What Can You Automate Today?", "Bugün Hangi İşinizi Otomatikleştirebilirsiniz?")}
                </h2>
                <p style={{ margin: "4px 0 0", fontSize: 13, color: "var(--nx-on-surface-muted)" }}>
                  {tx(
                    "Each scenario displays its honest connection status. External channels remain labeled NOT CONNECTED or SIMULATION until you supply real credentials.",
                    "Her senaryo gerçek bağlantı durumunu dürüstçe gösterir. Harici kanallar siz gerçek hesap bağlayana kadar BAĞLI DEĞİL veya SİMÜLASYON olarak işaretlenir."
                  )}
                </p>
              </div>
            </div>

            <div className="usecase-grid">
              {SMB_USE_CASES.map((uc) => (
                <div key={uc.id} className="usecase-card">
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                    {uc.icon}
                    <ModeBadge mode={uc.status} />
                  </div>
                  <strong style={{ fontSize: 14, color: "var(--nx-on-surface)" }}>
                    {tx(uc.titleEn, uc.titleTr)}
                  </strong>
                  <p style={{ margin: 0, fontSize: 12.5, color: "var(--nx-on-surface-muted)", flex: 1 }}>
                    {tx(uc.descEn, uc.descTr)}
                  </p>
                  <div style={{ fontSize: 11.5, color: "var(--nx-on-surface-subtle)" }}>
                    {tx(uc.statusNoteEn, uc.statusNoteTr)}
                  </div>
                  <div>
                    <Link to={uc.to} className="btn" style={{ width: "100%", justifyContent: "space-between" }}>
                      <span>{tx(uc.ctaEn, uc.ctaTr)}</span>
                      <ArrowRight size={14} />
                    </Link>
                  </div>
                </div>
              ))}
            </div>
          </section>

          <div className="grid-cards">
            <section className="card">
              <h2 style={{ marginTop: 0, fontSize: 16 }}>
                {tx("Workspace Activity Distribution (Live DB)", "Çalışma Alanı Aktivite Dağılımı (Canlı DB)")}
              </h2>
              <svg
                viewBox="0 0 460 150"
                width="100%"
                height="150"
                role="img"
                aria-label={tx("Workspace CRM and task distribution chart", "Çalışma alanı CRM ve görev dağılım grafiği")}
              >
                {chartBars.map((bar, idx) => {
                  const barHeight = Math.max(8, Math.round((bar.value / maxBar) * 94));
                  const x = 18 + idx * 88;
                  const y = 112 - barHeight;
                  return (
                    <g key={bar.label}>
                      <rect
                        x={x}
                        y={y}
                        width={54}
                        height={barHeight}
                        rx={8}
                        fill={bar.color}
                        fillOpacity={0.86}
                      />
                      <text
                        x={x + 27}
                        y={y - 6}
                        textAnchor="middle"
                        fill="var(--nx-chart-text)"
                        fontSize="12"
                        fontWeight="700"
                        fontFamily="JetBrains Mono, monospace"
                      >
                        {bar.value}
                      </text>
                      <text
                        x={x + 27}
                        y={134}
                        textAnchor="middle"
                        fill="var(--nx-chart-muted)"
                        fontSize="10.5"
                      >
                        {bar.label}
                      </text>
                    </g>
                  );
                })}
              </svg>
            </section>

            <section className="card">
              <h2 style={{ marginTop: 0, fontSize: 16 }}>{t("dash.periodComparison")}</h2>
              {summary.period_comparison.available ? (
                <p style={{ margin: 0, lineHeight: 1.6 }}>
                  {tx("Compared to", "Karşılaştırılan dönem")}{" "}
                  <code>{summary.period_comparison.prior_period_start}</code> –{" "}
                  <code>{summary.period_comparison.prior_period_end}</code>:{" "}
                  {tx("Leads delta", "Aday farkı")}{" "}
                  <strong>{summary.period_comparison.leads_delta}</strong>,{" "}
                  {tx("Tasks delta", "Görev farkı")}{" "}
                  <strong>{summary.period_comparison.tasks_delta}</strong>.
                </p>
              ) : (
                <p style={{ margin: 0, color: "var(--nx-on-surface-muted)", lineHeight: 1.6 }}>
                  {tx("Unavailable", "Kullanılamıyor")}: {summary.period_comparison.reason}
                </p>
              )}
              <div style={{ marginTop: 14, fontSize: 12, color: "var(--nx-on-surface-subtle)" }}>
                {tx(
                  "All values above are computed directly from your tenant-isolated database tables.",
                  "Yukarıdaki tüm değerler doğrudan kiracı-izole veritabanı tablolarınızdan hesaplanır."
                )}
              </div>
            </section>
          </div>

          {summary.reliability_and_ai && (
            <section className="card">
              <h2 style={{ marginTop: 0, fontSize: 16 }}>
                {tx(
                  `Operational Reliability & AI Telemetry (${summary.reliability_and_ai.window_hours}h)`,
                  `Operasyonel Güvenilirlik ve Yapay Zeka Telemetrisi (${summary.reliability_and_ai.window_hours}s)`
                )}
              </h2>
              <div className="kpi-strip">
                <div className="kpi-card">
                  <div className="kpi-label">
                    {tx("Workflow Success", "İş Akışı Başarısı")} (
                    {summary.reliability_and_ai.metric_provenance.workflow_success_rate_pct})
                  </div>
                  <div className="kpi-value" style={{ fontSize: 22 }}>
                    {summary.reliability_and_ai.workflow_success_rate_pct === null
                      ? "N/A"
                      : `${summary.reliability_and_ai.workflow_success_rate_pct}%`}
                  </div>
                  <div className="kpi-meta">
                    {summary.reliability_and_ai.workflow_total_runs} {tx("runs", "çalıştırma")} ·{" "}
                    {summary.reliability_and_ai.automation_failures_24h} {tx("failures", "hata")}
                  </div>
                </div>
                <div className="kpi-card accent-lime">
                  <div className="kpi-label">
                    {tx("AI Tokens & Est. Cost", "AI Token ve Tahmini Maliyet")} (
                    {summary.reliability_and_ai.metric_provenance.estimated_ai_cost_usd})
                  </div>
                  <div className="kpi-value" style={{ fontSize: 20 }}>
                    {summary.reliability_and_ai.ai_total_tokens} tok ·{" "}
                    {summary.reliability_and_ai.estimated_ai_cost_usd === null
                      ? "UNKNOWN"
                      : `$${summary.reliability_and_ai.estimated_ai_cost_usd.toFixed(6)}`}
                  </div>
                  <div className="kpi-meta">
                    {summary.reliability_and_ai.ai_total_executions} {tx("executions", "çalıştırma")} (
                    {summary.reliability_and_ai.ai_cost_status})
                  </div>
                </div>
                <div className="kpi-card accent-amber">
                  <div className="kpi-label">
                    {tx("API Health & p95", "API Sağlığı ve p95")} (
                    {summary.reliability_and_ai.metric_provenance.api_p95_latency_ms})
                  </div>
                  <div className="kpi-value" style={{ fontSize: 22 }}>
                    {summary.reliability_and_ai.api_p95_latency_ms === null
                      ? "N/A"
                      : `${summary.reliability_and_ai.api_p95_latency_ms}ms`}
                  </div>
                  <div className="kpi-meta">
                    {summary.reliability_and_ai.api_request_count} {tx("requests", "istek")} ·{" "}
                    {summary.reliability_and_ai.api_error_rate_pct === null
                      ? tx("N/A err", "Yok hata")
                      : `${summary.reliability_and_ai.api_error_rate_pct}% ${tx("err", "hata")}`}
                  </div>
                </div>
                <div className="kpi-card accent-magenta">
                  <div className="kpi-label">
                    {tx("DLQ & Circuit Breakers (MEASURED)", "DLQ ve Devre Kesiciler (ÖLÇÜLEN)")}
                  </div>
                  <div className="kpi-value" style={{ fontSize: 22 }}>
                    {summary.reliability_and_ai.open_dlq_jobs} DLQ ·{" "}
                    {summary.reliability_and_ai.open_circuit_breakers} {tx("Open CB", "Açık CB")}
                  </div>
                  <div className="kpi-meta">
                    {summary.reliability_and_ai.error_events_24h}{" "}
                    {tx("classified error events", "sınıflandırılmış hata olayı")}
                  </div>
                </div>
              </div>
            </section>
          )}

          <div className="grid-cards">
            <section className="card">
              <h2 style={{ marginTop: 0, fontSize: 16 }}>{t("dash.teamWorkload")}</h2>
              {summary.operations.workload_by_assignee.length === 0 ? (
                <EmptyState
                  title={t("dash.noOpenTasksTitle")}
                  description={t("dash.noOpenTasksDesc")}
                />
              ) : (
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>{tx("Assignee", "Atanan Kişi")}</th>
                        <th>{tx("Open Tasks", "Açık Görevler")}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {summary.operations.workload_by_assignee.map((row) => (
                        <tr key={row.assignee_user_id ?? "unassigned"}>
                          <td>{row.assignee_name}</td>
                          <td className="mono">{row.open_tasks}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>

            <section className="card">
              <h2 style={{ marginTop: 0, fontSize: 16 }}>{t("dash.recentActivities")}</h2>
              {summary.recent_activities.length === 0 ? (
                <EmptyState
                  title={t("dash.noActivityTitle")}
                  description={t("dash.noActivityDesc")}
                />
              ) : (
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>{tx("Source", "Kaynak")}</th>
                        <th>{tx("Summary", "Özet")}</th>
                        <th>{t("common.time")}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {summary.recent_activities.map((act) => (
                        <tr key={`${act.source}-${act.id}`}>
                          <td>
                            <span className="badge badge-neutral">{act.source}</span>
                          </td>
                          <td>{act.summary}</td>
                          <td>{new Date(act.created_at).toLocaleString()}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          </div>
        </div>
      )}
    </>
  );
}
