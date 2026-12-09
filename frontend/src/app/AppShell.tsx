import { useEffect, useMemo, useState, type ReactNode } from "react";
import {
  Activity,
  BarChart3,
  Bell,
  BookOpen,
  Bot,
  Boxes,
  Briefcase,
  Building2,
  CheckSquare,
  ChevronDown,
  ChevronRight,
  Database,
  FileCode2,
  FlaskConical,
  FolderKanban,
  GitBranch,
  Globe,
  GraduationCap,
  HeartPulse,
  HelpCircle,
  Inbox,
  KeyRound,
  LayoutDashboard,
  LifeBuoy,
  LogOut,
  Menu,
  MessageSquare,
  Palette,
  PhoneCall,
  Plug,
  ScrollText,
  Search,
  Settings,
  Shield,
  ShieldAlert,
  ShieldCheck,
  Store,
  UserCheck,
  Webhook,
  X,
} from "lucide-react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { useAuth } from "./AuthContext";
import { CommandPalette, type CommandPaletteItem } from "../shared/components/CommandPalette";
import { useLocale } from "../shared/i18n/LocaleContext";
import type { Locale } from "../shared/i18n/translations";
import { useTheme, type ThemeId } from "../shared/theme/ThemeContext";

interface NavItemDef {
  to: string;
  label: string;
  icon: ReactNode;
  visible: boolean;
  keywords?: string;
}

interface NavGroupDef {
  id: string;
  label: string;
  items: NavItemDef[];
}

export function AppShell() {
  const {
    user,
    workspaces,
    activeWorkspace,
    hasPermission,
    switchOrganization,
    selectWorkspace,
    logout,
  } = useAuth();
  const { locale, setLocale, t, tx } = useLocale();
  const { theme, themes, setTheme } = useTheme();
  const location = useLocation();

  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [cmdOpen, setCmdOpen] = useState(false);
  const [collapsedGroups, setCollapsedGroups] = useState<Record<string, boolean>>({});

  useEffect(() => {
    setMobileNavOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    function handleKeyDown(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setCmdOpen((prev) => !prev);
      } else if (e.key === "Escape" && mobileNavOpen) {
        setMobileNavOpen(false);
      }
    }
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [mobileNavOpen]);

  // Task-first SMB navigation groups (all 30 routes & RBAC guards preserved)
  const navGroups: NavGroupDef[] = useMemo(
    () => [
      {
        id: "business-workspace",
        label: tx("Business Workspace", "İşletme Çalışma Alanı"),
        items: [
          {
            to: "/dashboard",
            label: t("nav.dashboard"),
            icon: <LayoutDashboard size={16} />,
            visible: hasPermission("dashboard:read"),
            keywords: "overview home kpi genel bakış özet panel",
          },
          {
            to: "/agents",
            label: t("nav.agents"),
            icon: <Bot size={16} />,
            visible: hasPermission("agents:read"),
            keywords: "assistant chat ai ajan asistan gemini openai anthropic",
          },
          {
            to: "/workflows",
            label: t("nav.workflows"),
            icon: <GitBranch size={16} />,
            visible: hasPermission("workflows:read"),
            keywords: "automation visual builder canvas replay otomasyon iş akışları",
          },
          {
            to: "/approvals",
            label: t("nav.approvals"),
            icon: <UserCheck size={16} />,
            visible: hasPermission("approvals:read"),
            keywords: "human approval hitl queue onaylar bekleyen",
          },
          {
            to: "/crm",
            label: t("nav.crm"),
            icon: <Briefcase size={16} />,
            visible: hasPermission("crm:read"),
            keywords: "customers companies contacts leads deals müşteriler crm",
          },
          {
            to: "/operations",
            label: t("nav.operations"),
            icon: <CheckSquare size={16} />,
            visible: hasPermission("ops:read"),
            keywords: "tasks reminders followups görevler hatırlatmalar",
          },
          {
            to: "/knowledge",
            label: t("nav.knowledge"),
            icon: <BookOpen size={16} />,
            visible: hasPermission("rag:read"),
            keywords: "files documents rag wiki bilgi dosyalar",
          },
          {
            to: "/data",
            label: t("nav.data"),
            icon: <Database size={16} />,
            visible: hasPermission("data:import") || hasPermission("data:export"),
            keywords: "csv import export veri aktar",
          },
          {
            to: "/reports",
            label: t("nav.reports"),
            icon: <BarChart3 size={16} />,
            visible: hasPermission("reports:read"),
            keywords: "analytics insights analizler raporlar",
          },
        ],
      },
      {
        id: "channels-integrations",
        label: tx("Inbox, Channels & Integrations", "Gelen Kutusu, Kanallar ve Entegrasyonlar"),
        items: [
          {
            to: "/inbox",
            label: tx("Unified Inbox", "Birleşik Gelen Kutusu"),
            icon: <Inbox size={16} />,
            visible: hasPermission("notifications:read"),
            keywords: "unified inbox whatsapp telegram gmail webchat gelen kutusu mesajlar",
          },
          {
            to: "/notifications",
            label: t("nav.notifications"),
            icon: <Bell size={16} />,
            visible: hasPermission("notifications:read"),
            keywords: "inbox alerts bildirimler gelen kutusu",
          },
          {
            to: "/whatsapp",
            label: t("nav.whatsapp"),
            icon: <MessageSquare size={16} />,
            visible: hasPermission("whatsapp:read"),
            keywords: "whatsapp meta customer messaging",
          },
          {
            to: "/voice",
            label: t("nav.voice"),
            icon: <PhoneCall size={16} />,
            visible: hasPermission("voice:read"),
            keywords: "phone calls voice ai sesli aramalar",
          },
          {
            to: "/marketplace",
            label: t("nav.marketplace"),
            icon: <Store size={16} />,
            visible: hasPermission("marketplace:read"),
            keywords: "integrations gmail telegram n8n make zapier entegrasyonlar",
          },
          {
            to: "/integrations",
            label: t("nav.integrations"),
            icon: <Webhook size={16} />,
            visible: hasPermission("connectors:read") || hasPermission("webhooks:history:read"),
            keywords: "api connectors webhooks telegram bot bağlayıcılar",
          },
        ],
      },
      {
        id: "ai-studio-tools",
        label: tx("AI Studio & Tools", "Yapay Zeka Stüdyosu ve Araçlar"),
        items: [
          {
            to: "/prompts",
            label: t("nav.prompts"),
            icon: <FileCode2 size={16} />,
            visible: hasPermission("prompts:read"),
            keywords: "prompt templates versions istem şablonları",
          },
          {
            to: "/evaluations",
            label: t("nav.evaluations"),
            icon: <FlaskConical size={16} />,
            visible: hasPermission("evals:read"),
            keywords: "evals benchmarks test değerlendirmeler",
          },
          {
            to: "/mcp",
            label: t("nav.mcp"),
            icon: <Plug size={16} />,
            visible: hasPermission("mcp:servers:read"),
            keywords: "mcp tools servers gateway",
          },
          {
            to: "/capabilities",
            label: t("nav.capabilities"),
            icon: <Boxes size={16} />,
            visible: true,
            keywords: "catalog modules yetenekler",
          },
        ],
      },
      {
        id: "governance-reliability",
        label: tx("Governance, Security & Health", "Yönetişim, Güvenlik ve Sistem Sağlığı"),
        items: [
          {
            to: "/observability",
            label: t("nav.observability"),
            icon: <Activity size={16} />,
            visible: hasPermission("observability:read"),
            keywords: "otel traces metrics latency gözlemlenebilirlik",
          },
          {
            to: "/reliability",
            label: t("nav.reliability"),
            icon: <HeartPulse size={16} />,
            visible: hasPermission("reliability:read"),
            keywords: "dlq retries circuit breakers dayanıklılık",
          },
          {
            to: "/reliability-lab",
            label: t("nav.reliabilityLab"),
            icon: <ShieldCheck size={16} />,
            visible: hasPermission("reliability_lab:read"),
            keywords: "release gate evaluation güvenilirlik lab",
          },
          {
            to: "/security-testing",
            label: t("nav.securityTesting"),
            icon: <ShieldAlert size={16} />,
            visible: hasPermission("security:read"),
            keywords: "security scan audit güvenlik testi",
          },
          {
            to: "/audit",
            label: t("nav.audit"),
            icon: <ScrollText size={16} />,
            visible: hasPermission("audit:read"),
            keywords: "audit log compliance hash chain denetim",
          },
          {
            to: "/vault",
            label: t("nav.vault"),
            icon: <KeyRound size={16} />,
            visible: hasPermission("vault:read_meta"),
            keywords: "secrets keys aes vault gizli kasa",
          },
        ],
      },
      {
        id: "account-owner",
        label: tx("Settings, Help & Administration", "Ayarlar, Destek ve Yönetim"),
        items: [
          {
            to: "/settings",
            label: t("nav.settings"),
            icon: <Settings size={16} />,
            visible: true,
            keywords: "themes language byok keys settings ayarlar temalar",
          },
          {
            to: "/workspaces",
            label: t("nav.workspaces"),
            icon: <FolderKanban size={16} />,
            visible: true,
            keywords: "workspaces teams çalışma alanları",
          },
          {
            to: "/docs-onboarding",
            label: t("nav.docsOnboarding"),
            icon: <HelpCircle size={16} />,
            visible: hasPermission("docs:read"),
            keywords: "guide help onboarding rehber",
          },
          {
            to: "/training",
            label: t("nav.training"),
            icon: <GraduationCap size={16} />,
            visible: hasPermission("training:read"),
            keywords: "academy training eğitim",
          },
          {
            to: "/support",
            label: t("nav.support"),
            icon: <LifeBuoy size={16} />,
            visible: hasPermission("support:read"),
            keywords: "support diagnostics help destek",
          },
          {
            to: "/owner-console",
            label: t("nav.ownerConsole"),
            icon: <Shield size={16} />,
            visible: Boolean(user?.is_platform_owner),
            keywords: "owner admin analytics capacity sahip konsolu",
          },
        ],
      },
    ],
    [hasPermission, t, tx, user?.is_platform_owner]
  );

  const paletteItems: CommandPaletteItem[] = useMemo(() => {
    const routeItems: CommandPaletteItem[] = navGroups.flatMap((group) =>
      group.items
        .filter((item) => item.visible)
        .map((item) => ({
          id: `route:${item.to}`,
          label: item.label,
          group: group.label,
          path: item.to,
          keywords: item.keywords,
        }))
    );

    const themeActions: CommandPaletteItem[] = themes.map((th) => ({
      id: `theme:${th.id}`,
      label: tx(`Theme: ${th.nameEn}`, `Tema: ${th.nameTr}`),
      group: tx("Appearance", "Görünüm"),
      keywords: `theme tema ${th.nameEn} ${th.nameTr} ${th.id}`,
      action: () => setTheme(th.id),
    }));

    const quickActions: CommandPaletteItem[] = [
      {
        id: "action:toggle-locale",
        label: tx("Switch Interface to Turkish (TR)", "Arayüzü İngilizceye (EN) Geçir"),
        group: tx("Quick Action", "Hızlı İşlem"),
        keywords: "language locale tr en dil türkçe english",
        action: () => setLocale(locale === "en" ? "tr" : "en"),
      },
      {
        id: "action:sign-out",
        label: t("common.signOut"),
        group: tx("Quick Action", "Hızlı İşlem"),
        keywords: "logout exit çıkış",
        action: () => void logout(),
      },
    ];

    return [...routeItems, ...themeActions, ...quickActions];
  }, [locale, logout, navGroups, setLocale, setTheme, t, themes, tx]);

  function toggleGroup(groupId: string) {
    setCollapsedGroups((prev) => ({ ...prev, [groupId]: !prev[groupId] }));
  }

  return (
    <div className="app-layout">
      <div
        className={`sidebar-backdrop ${mobileNavOpen ? "open" : ""}`}
        aria-hidden="true"
        onClick={() => setMobileNavOpen(false)}
      />

      <aside
        className={`sidebar ${mobileNavOpen ? "open" : ""}`}
        aria-label={tx("Main navigation", "Ana gezinme menüsü")}
      >
        <div className="brand-header">
          <div className="brand-mark">
            <span className="brand-orb" aria-hidden="true">
              N
            </span>
            <div>
              <span className="brand-title">NEXORA</span>
              <span className="brand-sub">
                {tx("AI BUSINESS PLATFORM", "AI İŞLETME PLATFORMU")}
              </span>
            </div>
          </div>
          {mobileNavOpen && (
            <button
              type="button"
              className="btn btn-ghost mobile-menu-btn"
              aria-label={t("common.close")}
              onClick={() => setMobileNavOpen(false)}
            >
              <X size={16} />
            </button>
          )}
        </div>

        <nav className="nav-list">
          {navGroups.map((group) => {
            const visibleItems = group.items.filter((i) => i.visible);
            if (visibleItems.length === 0) return null;
            const isCollapsed = Boolean(collapsedGroups[group.id]);

            return (
              <div key={group.id} className="nav-group">
                <button
                  type="button"
                  className="nav-group-btn"
                  aria-expanded={!isCollapsed}
                  onClick={() => toggleGroup(group.id)}
                >
                  <span>{group.label}</span>
                  {isCollapsed ? <ChevronRight size={13} /> : <ChevronDown size={13} />}
                </button>
                {!isCollapsed &&
                  visibleItems.map((item) => (
                    <NavLink
                      key={item.to}
                      to={item.to}
                      className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}
                    >
                      {item.icon}
                      <span>{item.label}</span>
                    </NavLink>
                  ))}
              </div>
            );
          })}
        </nav>

        <div className="sidebar-footer">
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 6 }}>
            <span style={{ fontSize: 11, color: "var(--nx-on-surface-subtle)" }}>
              {t("common.signedInAs")}
            </span>
            <span className={`badge ${user?.is_platform_owner ? "badge-tested" : "badge-neutral"}`}>
              {user?.is_platform_owner ? tx("OWNER", "SAHİP") : tx("BETA", "BETA")}
            </span>
          </div>
          <strong style={{ color: "var(--nx-on-surface)", display: "block", marginTop: 4, fontSize: 13 }}>
            {user?.full_name}
          </strong>
          <div style={{ fontSize: 11, color: "var(--nx-on-surface-subtle)", marginTop: 2 }}>
            {user?.active_organization.name} · {user?.active_organization.role}
          </div>
        </div>
      </aside>

      <div className="main-area">
        <header className="topbar">
          <div className="topbar-controls">
            <button
              type="button"
              className="btn mobile-menu-btn"
              aria-label={tx("Open navigation menu", "Gezinme menüsünü aç")}
              aria-expanded={mobileNavOpen}
              onClick={() => setMobileNavOpen(true)}
            >
              <Menu size={16} />
            </button>

            <button
              type="button"
              className="cmd-trigger"
              onClick={() => setCmdOpen(true)}
              aria-label={tx("Open command palette (Ctrl+K)", "Komut paletini aç (Ctrl+K)")}
            >
              <span style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
                <Search size={14} style={{ color: "var(--nx-primary-bright)" }} />
                <span>{tx("Search tasks, agents, integrations...", "Görev, ajan, entegrasyon ara...")}</span>
              </span>
              <span className="kbd-chip">Ctrl K</span>
            </button>
          </div>

          <div className="topbar-controls">
            <div className="topbar-context-pill" title={t("common.organization")}>
              <Building2 size={13} aria-hidden="true" />
              <select
                id="org-switcher"
                aria-label={t("common.organization")}
                className="select"
                style={{
                  width: "auto",
                  border: "none",
                  background: "transparent",
                  padding: "2px 4px",
                  fontSize: 12.5,
                  minWidth: 110,
                }}
                value={user?.active_organization.id ?? ""}
                onChange={(e) => void switchOrganization(e.target.value)}
              >
                {user?.organizations.map((org) => (
                  <option key={org.id} value={org.id}>
                    {org.name}
                  </option>
                ))}
              </select>
              <span style={{ opacity: 0.4 }}>/</span>
              <select
                id="ws-switcher"
                aria-label={t("common.workspace")}
                className="select"
                style={{
                  width: "auto",
                  border: "none",
                  background: "transparent",
                  padding: "2px 4px",
                  fontSize: 12.5,
                  minWidth: 100,
                }}
                value={activeWorkspace?.id ?? ""}
                onChange={(e) => selectWorkspace(e.target.value)}
              >
                {workspaces.map((ws) => (
                  <option key={ws.id} value={ws.id}>
                    {ws.name}
                  </option>
                ))}
              </select>
            </div>

            <label
              htmlFor="topbar-theme"
              className="topbar-context-pill"
              title={tx("Switch visual theme", "Görünüm temasını değiştir")}
            >
              <Palette size={13} aria-hidden="true" />
              <select
                id="topbar-theme"
                aria-label={tx("Theme", "Tema")}
                className="select"
                style={{
                  width: "auto",
                  border: "none",
                  background: "transparent",
                  padding: "2px 4px",
                  fontSize: 12,
                }}
                value={theme}
                onChange={(e) => setTheme(e.target.value as ThemeId)}
              >
                {themes.map((th) => (
                  <option key={th.id} value={th.id}>
                    {locale === "tr" ? th.nameTr : th.nameEn}
                  </option>
                ))}
              </select>
            </label>

            <label htmlFor="topbar-locale" className="topbar-context-pill">
              <Globe size={13} aria-hidden="true" />
              <select
                id="topbar-locale"
                aria-label={t("common.language")}
                className="select"
                style={{
                  width: "auto",
                  border: "none",
                  background: "transparent",
                  padding: "2px 4px",
                  fontSize: 12,
                }}
                value={locale}
                onChange={(e) => setLocale(e.target.value as Locale)}
              >
                <option value="en">EN</option>
                <option value="tr">TR</option>
              </select>
            </label>

            <button type="button" className="btn btn-ghost" onClick={() => void logout()} title={t("common.signOut")}>
              <LogOut size={15} />
              <span>{t("common.signOut")}</span>
            </button>
          </div>
        </header>

        <main className="page-content">
          <Outlet />
        </main>
      </div>

      <CommandPalette open={cmdOpen} onClose={() => setCmdOpen(false)} items={paletteItems} />
    </div>
  );
}
