export type Locale = "en" | "tr";

export interface TranslationDictionary {
  // Common UI
  "common.loading": string;
  "common.close": string;
  "common.cancel": string;
  "common.save": string;
  "common.create": string;
  "common.refresh": string;
  "common.applyFilter": string;
  "common.details": string;
  "common.inspect": string;
  "common.openReport": string;
  "common.signOut": string;
  "common.signedInAs": string;
  "common.organization": string;
  "common.workspace": string;
  "common.platformMode": string;
  "common.language": string;
  "common.allWorkspaces": string;
  "common.whatToDoNext": string;
  "common.retryHint": string;
  "common.emptyHint": string;
  "common.status": string;
  "common.actions": string;
  "common.name": string;
  "common.email": string;
  "common.role": string;
  "common.version": string;
  "common.mode": string;
  "common.score": string;
  "common.time": string;

  // Navigation
  "nav.dashboard": string;
  "nav.capabilities": string;
  "nav.crm": string;
  "nav.operations": string;
  "nav.data": string;
  "nav.reports": string;
  "nav.agents": string;
  "nav.knowledge": string;
  "nav.prompts": string;
  "nav.evaluations": string;
  "nav.mcp": string;
  "nav.workflows": string;
  "nav.integrations": string;
  "nav.marketplace": string;
  "nav.whatsapp": string;
  "nav.voice": string;
  "nav.notifications": string;
  "nav.approvals": string;
  "nav.securityTesting": string;
  "nav.reliability": string;
  "nav.observability": string;
  "nav.reliabilityLab": string;
  "nav.workspaces": string;
  "nav.vault": string;
  "nav.audit": string;
  "nav.docsOnboarding": string;
  "nav.training": string;
  "nav.support": string;
  "nav.ownerConsole": string;
  "nav.settings": string;

  // Auth
  "auth.signInTitle": string;
  "auth.signInSubtitle": string;
  "auth.workEmail": string;
  "auth.password": string;
  "auth.signInButton": string;
  "auth.signingIn": string;
  "auth.newOrgPrompt": string;
  "auth.createWorkspaceAccount": string;
  "auth.registerTitle": string;
  "auth.registerSubtitle": string;
  "auth.orgName": string;
  "auth.fullName": string;
  "auth.passwordMin8": string;
  "auth.createAccountButton": string;
  "auth.creatingOrg": string;
  "auth.alreadyHaveAccount": string;
  "auth.signInLink": string;
  "auth.unableToSignIn": string;
  "auth.unableToRegister": string;
  "auth.googleSignIn": string;
  "auth.googleRedirecting": string;
  "auth.googleNotConfigured": string;
  "auth.googleCallbackTitle": string;
  "auth.googleCallbackWorking": string;
  "auth.orContinueWith": string;
  "page.ownerConsole.title": string;
  "page.ownerConsole.subtitle": string;
  "page.support.title": string;
  "page.support.subtitle": string;
  "byok.sectionTitle": string;
  "byok.sectionSubtitle": string;
  "byok.addButton": string;
  "byok.testButton": string;
  "byok.revokeButton": string;
  "byok.deleteButton": string;
  "byok.noKeysTitle": string;
  "byok.noKeysDesc": string;
  "usage.sectionTitle": string;
  "usage.ownerExemptBadge": string;
  "usage.betaEnforcedBadge": string;
  "marketplace.reauthorize": string;
  "marketplace.disconnect": string;

  // Module Page Titles & Subtitles
  "page.dashboard.title": string;
  "page.dashboard.subtitle": string;
  "page.capabilities.title": string;
  "page.capabilities.subtitle": string;
  "page.crm.title": string;
  "page.crm.subtitle": string;
  "page.operations.title": string;
  "page.operations.subtitle": string;
  "page.data.title": string;
  "page.data.subtitle": string;
  "page.reports.title": string;
  "page.reports.subtitle": string;
  "page.agents.title": string;
  "page.agents.subtitle": string;
  "page.knowledge.title": string;
  "page.knowledge.subtitle": string;
  "page.prompts.title": string;
  "page.prompts.subtitle": string;
  "page.evaluations.title": string;
  "page.evaluations.subtitle": string;
  "page.mcp.title": string;
  "page.mcp.subtitle": string;
  "page.workflows.title": string;
  "page.workflows.subtitle": string;
  "page.integrations.title": string;
  "page.integrations.subtitle": string;
  "page.marketplace.title": string;
  "page.marketplace.subtitle": string;
  "page.whatsapp.title": string;
  "page.whatsapp.subtitle": string;
  "page.voice.title": string;
  "page.voice.subtitle": string;
  "page.notifications.title": string;
  "page.notifications.subtitle": string;
  "page.approvals.title": string;
  "page.approvals.subtitle": string;
  "page.securityTesting.title": string;
  "page.securityTesting.subtitle": string;
  "page.reliability.title": string;
  "page.reliability.subtitle": string;
  "page.observability.title": string;
  "page.observability.subtitle": string;
  "page.reliabilityLab.title": string;
  "page.reliabilityLab.subtitle": string;
  "page.workspaces.title": string;
  "page.workspaces.subtitle": string;
  "page.vault.title": string;
  "page.vault.subtitle": string;
  "page.audit.title": string;
  "page.audit.subtitle": string;
  "page.docsOnboarding.title": string;
  "page.docsOnboarding.subtitle": string;
  "page.training.title": string;
  "page.training.subtitle": string;
  "page.settings.title": string;
  "page.settings.subtitle": string;

  // Settings & System Information
  "settings.languageSection": string;
  "settings.languageDescription": string;
  "settings.languageSaved": string;
  "settings.profileSection": string;
  "settings.activeOrg": string;
  "settings.addMemberSection": string;
  "settings.initialPassword": string;
  "settings.addMemberButton": string;
  "settings.memberAdded": string;
  "settings.teamSection": string;
  "settings.systemInfoSection": string;
  "settings.systemInfoSubtitle": string;
  "settings.nexoraVersion": string;
  "settings.buildNumber": string;
  "settings.executionMode": string;
  "settings.apiAddress": string;
  "settings.localDevAddress": string;
  "settings.backendHealth": string;
  "settings.databaseConnection": string;
  "settings.activeAiProvider": string;
  "settings.vaultCipher": string;
  "settings.rateLimiter": string;
  "settings.vectorStore": string;
  "settings.connected": string;
  "settings.disconnected": string;
  "settings.healthy": string;
  "settings.degraded": string;
  "settings.unreachable": string;
  "settings.configured": string;
  "settings.notConfigured": string;
  "settings.featureFlagsSection": string;
  "settings.featureFlagsSubtitle": string;

  // Reliability Lab
  "rlab.releaseGateSummary": string;
  "rlab.offlineSimulationGate": string;
  "rlab.liveProviderGate": string;
  "rlab.separationNotice": string;
  "rlab.executeSuite": string;
  "rlab.evaluationSuite": string;
  "rlab.executionTrack": string;
  "rlab.targetRef": string;
  "rlab.runSuiteButton": string;
  "rlab.runningSuite": string;
  "rlab.regressionComparison": string;
  "rlab.baselineRun": string;
  "rlab.candidateRun": string;
  "rlab.compareRuns": string;
  "rlab.historicalRuns": string;
  "rlab.noRunsTitle": string;
  "rlab.noRunsDesc": string;
  "rlab.runEvidence": string;
  "rlab.evidenceArtifact": string;
  "rlab.liveQuotaNotice": string;
  "rlab.liveUnavailableNotice": string;

  // Dashboard
  "dash.activeAccounts": string;
  "dash.pipelineValue": string;
  "dash.wonVsLost": string;
  "dash.operationalTasks": string;
  "dash.periodComparison": string;
  "dash.teamWorkload": string;
  "dash.recentActivities": string;
  "dash.noOpenTasksTitle": string;
  "dash.noOpenTasksDesc": string;
  "dash.noActivityTitle": string;
  "dash.noActivityDesc": string;

  // Audit
  "audit.verifyChain": string;
  "audit.verifying": string;
  "audit.noEventsTitle": string;
  "audit.noEventsDesc": string;

  // Error guidance
  "err.authExpired": string;
  "err.forbidden": string;
  "err.notFound": string;
  "err.validation": string;
  "err.rateLimit": string;
  "err.network": string;
  "err.server": string;
}

export const TRANSLATIONS: Record<Locale, TranslationDictionary> = {
  en: {
    "common.loading": "Loading...",
    "common.close": "Close",
    "common.cancel": "Cancel",
    "common.save": "Save",
    "common.create": "Create",
    "common.refresh": "Refresh",
    "common.applyFilter": "Apply Filter",
    "common.details": "Details",
    "common.inspect": "Inspect",
    "common.openReport": "Open Report",
    "common.signOut": "Sign out",
    "common.signedInAs": "Signed in as",
    "common.organization": "Organization:",
    "common.workspace": "Workspace:",
    "common.platformMode": "Platform Mode:",
    "common.language": "Language",
    "common.allWorkspaces": "All workspaces",
    "common.whatToDoNext": "Recommended next step:",
    "common.retryHint": "Review your input or refresh the page. If the issue persists, check System Information in Settings.",
    "common.emptyHint": "Use the creation form above or switch workspace/filter criteria to populate records.",
    "common.status": "Status",
    "common.actions": "Actions",
    "common.name": "Name",
    "common.email": "Email",
    "common.role": "Role",
    "common.version": "Version",
    "common.mode": "Mode",
    "common.score": "Score",
    "common.time": "Time",

    "nav.dashboard": "Dashboard",
    "nav.capabilities": "Capabilities",
    "nav.crm": "CRM & Pipeline",
    "nav.operations": "Operations",
    "nav.data": "Data Import/Export",
    "nav.reports": "Reports",
    "nav.agents": "AI Agents",
    "nav.knowledge": "Knowledge (RAG)",
    "nav.prompts": "Prompt Studio",
    "nav.evaluations": "AI Evaluations",
    "nav.mcp": "MCP Gateway",
    "nav.workflows": "Workflows",
    "nav.integrations": "API & Webhooks",
    "nav.marketplace": "Marketplace",
    "nav.whatsapp": "WhatsApp Hub",
    "nav.voice": "Voice Ops",
    "nav.notifications": "Notifications",
    "nav.approvals": "Approvals",
    "nav.securityTesting": "Security Center",
    "nav.reliability": "Reliability & DLQ",
    "nav.observability": "Observability",
    "nav.reliabilityLab": "AI Reliability Lab",
    "nav.workspaces": "Workspaces",
    "nav.vault": "Secrets Vault",
    "nav.audit": "Audit Trail",
    "nav.docsOnboarding": "Docs & Onboarding",
    "nav.training": "AI Academy",
    "nav.support": "Support & Diagnostics",
    "nav.ownerConsole": "Owner Console",
    "nav.settings": "Account & Team",

    "auth.signInTitle": "Sign in to NEXORA",
    "auth.signInSubtitle": "AI Business Automation & Agent Operations Platform",
    "auth.workEmail": "Work Email",
    "auth.password": "Password",
    "auth.signInButton": "Sign in",
    "auth.signingIn": "Signing in...",
    "auth.newOrgPrompt": "New organization?",
    "auth.createWorkspaceAccount": "Create workspace account",
    "auth.registerTitle": "Create NEXORA Organization",
    "auth.registerSubtitle": "Set up your isolated tenant, default workspace, and admin account.",
    "auth.orgName": "Organization Name",
    "auth.fullName": "Your Full Name",
    "auth.passwordMin8": "Password (min 8 characters)",
    "auth.createAccountButton": "Create account",
    "auth.creatingOrg": "Creating organization...",
    "auth.alreadyHaveAccount": "Already have an account?",
    "auth.signInLink": "Sign in",
    "auth.unableToSignIn": "Unable to sign in. Verify your email, password, and that the backend server is reachable.",
    "auth.unableToRegister": "Unable to register organization. Check field requirements and try again.",

    "page.dashboard.title": "Executive Dashboard",
    "page.dashboard.subtitle": "Live business metrics computed directly from your authorized organization database records.",
    "page.capabilities.title": "Business Capability Catalog",
    "page.capabilities.subtitle": "Discover active business workflows, prerequisites, and honest execution modes across NEXORA.",
    "page.crm.title": "CRM & Sales Pipeline",
    "page.crm.subtitle": "Manage customer accounts, contacts, leads, sales pipeline stages, and activity history.",
    "page.operations.title": "Business Operations & Tasks",
    "page.operations.subtitle": "Orchestrate projects, controlled task transitions, assignments, and workload visibility.",
    "page.data.title": "Data Import & Export",
    "page.data.subtitle": "Validated CSV import preview, transactional rollback, and formula-safe exports.",
    "page.reports.title": "Business Reporting & Analytics",
    "page.reports.subtitle": "Audited sales, operations, and AI reliability telemetry reports with CSV export.",
    "page.agents.title": "AI Agent Engine & Multi-Agent Operations",
    "page.agents.subtitle": "Configure bounded AI agents, native function calling, multi-agent coordination, and execution traces.",
    "page.knowledge.title": "Knowledge Base & Document Intelligence (RAG)",
    "page.knowledge.subtitle": "Index tenant-isolated documents and retrieve grounded, citation-backed answers.",
    "page.prompts.title": "Prompt Engineering Studio",
    "page.prompts.subtitle": "Manage versioned prompt templates, variable schemas, diffs, and safe test executions.",
    "page.evaluations.title": "AI Evaluation & Regression Testing",
    "page.evaluations.subtitle": "Run repeatable evaluation datasets and compare baseline vs candidate scores.",
    "page.mcp.title": "MCP Gateway & Tool Governance",
    "page.mcp.subtitle": "Register approved MCP servers, enforce 6-tier risk policies, and manage LOCAL_ONLY exposures.",
    "page.workflows.title": "Workflow Automation Center",
    "page.workflows.subtitle": "Design versioned multi-step automations with deterministic branching and human approvals.",
    "page.integrations.title": "API & Webhook Integration Hub",
    "page.integrations.subtitle": "Manage SSRF-guarded REST connectors, HMAC-SHA256 webhooks, and idempotency ledgers.",
    "page.marketplace.title": "Integration Marketplace & Automation Platforms",
    "page.marketplace.subtitle": "Transparent catalog of built-in modules, n8n/Make/Zapier adapters, and planned vendor connectors.",
    "page.whatsapp.title": "WhatsApp Business Communication Hub",
    "page.whatsapp.subtitle": "Manage WhatsApp accounts, Meta HMAC webhooks, consent opt-outs, and approval-gated replies.",
    "page.voice.title": "Voice AI & Telephony Operations",
    "page.voice.subtitle": "Consent-enforced voice sessions, PII-redacted transcripts, AI drafts, and human handoffs.",
    "page.notifications.title": "Omnichannel Notification Center",
    "page.notifications.subtitle": "Monitor operational alerts, approval requests, and per-channel delivery preferences.",
    "page.approvals.title": "Unified Human Approval Center",
    "page.approvals.subtitle": "Central governance queue for MCP tools, Workflows, WhatsApp outbound replies, Voice CRM activities, and high-risk manual operations.",
    "page.securityTesting.title": "Internal Security Testing Center",
    "page.securityTesting.subtitle": "Controlled internal security verification across 10 categories against isolated local targets.",
    "page.reliability.title": "Reliability & Error Handling Center",
    "page.reliability.subtitle": "Inspect retry policies, circuit breakers, classified error events, and Dead-Letter Queue recovery.",
    "page.observability.title": "Monitoring & Observability",
    "page.observability.subtitle": "Track live API latency percentiles, AI token consumption, pricing provenance, and module health.",
    "page.reliabilityLab.title": "NEXORA AI Reliability Lab (RL-1, RL-2, RL-3 & Live Gate)",
    "page.reliabilityLab.subtitle": "Module 28 — Protocol-isolated evaluation suites separating offline SIMULATION gates from optional LIVE Gemini verification with SHA-256 evidence.",
    "page.workspaces.title": "Workspaces",
    "page.workspaces.subtitle": "Organize operational teams into isolated workspaces inside your organization.",
    "page.vault.title": "Secrets Vault",
    "page.vault.subtitle": "AES-256-GCM envelope-encrypted credential storage with masked previews and key rotation.",
    "page.audit.title": "Audit Trail",
    "page.audit.subtitle": "Append-only, secret-redacted, SHA-256 hash-chained security and operational log.",
    "page.docsOnboarding.title": "Documentation Hub & Onboarding Checklist",
    "page.docsOnboarding.subtitle": "Module 24 — Guided tenant setup checklist and curated security, AI operations, and integration playbooks.",
    "page.training.title": "AI Adoption & Governance Academy",
    "page.training.subtitle": "Module 26 — Role-based AI safety training curriculum and live organization adoption tracking.",
    "page.settings.title": "Account, Team & System Settings",
    "page.settings.subtitle": "Manage language preferences, profile, organization RBAC team members, and live system diagnostics.",

    "settings.languageSection": "Interface Language / Arayüz Dili",
    "settings.languageDescription": "Choose your preferred display language. Your preference is saved automatically across sessions.",
    "settings.languageSaved": "Language preference updated and saved.",
    "settings.profileSection": "Your Profile",
    "settings.activeOrg": "Active Organization",
    "settings.addMemberSection": "Add Organization Member",
    "settings.initialPassword": "Initial Password (min 8 chars)",
    "settings.addMemberButton": "Add Member",
    "settings.memberAdded": "Team member added to organization.",
    "settings.teamSection": "Organization Team",
    "settings.systemInfoSection": "System Information & Local Runtime",
    "settings.systemInfoSubtitle": "Live non-secret runtime diagnostics, API endpoints, database connectivity, and active AI provider status.",
    "settings.nexoraVersion": "NEXORA Version",
    "settings.buildNumber": "Build Number",
    "settings.executionMode": "Execution Mode",
    "settings.apiAddress": "API Base Address",
    "settings.localDevAddress": "Local Development URL & Port",
    "settings.backendHealth": "Backend Health Status",
    "settings.databaseConnection": "Database Connection",
    "settings.activeAiProvider": "Active AI Provider",
    "settings.vaultCipher": "Secrets Vault Cipher",
    "settings.rateLimiter": "Rate Limiter Mode",
    "settings.vectorStore": "Vector Store Backend",
    "settings.connected": "CONNECTED",
    "settings.disconnected": "DISCONNECTED",
    "settings.healthy": "HEALTHY",
    "settings.degraded": "DEGRADED",
    "settings.unreachable": "UNREACHABLE",
    "settings.configured": "Configured",
    "settings.notConfigured": "Not configured",
    "settings.featureFlagsSection": "Environment Feature Flags (Module 23)",
    "settings.featureFlagsSubtitle": "Organization-scoped audited runtime toggles controlled by Tenant/System Administrators.",

    "rlab.releaseGateSummary": "Release Gate Summary",
    "rlab.offlineSimulationGate": "Offline Simulation Release Gate (RL-1 / RL-2 / RL-3)",
    "rlab.liveProviderGate": "Live Gemini Function Calling Gate (LIVE-01–LIVE-07)",
    "rlab.separationNotice": "Strict Honesty Separation: Offline SIMULATION results and real LIVE Gemini provider results are evaluated and stored independently and are never mixed.",
    "rlab.executeSuite": "Execute Reliability Suite",
    "rlab.evaluationSuite": "Evaluation Suite",
    "rlab.executionTrack": "Execution Mode",
    "rlab.targetRef": "Target Version / Ref",
    "rlab.runSuiteButton": "Run Evaluation Suite",
    "rlab.runningSuite": "Running Evaluation Suite...",
    "rlab.regressionComparison": "Regression Comparison (Baseline vs Candidate)",
    "rlab.baselineRun": "Baseline Run",
    "rlab.candidateRun": "Candidate Run",
    "rlab.compareRuns": "Compare Runs",
    "rlab.historicalRuns": "Historical Evaluation Runs",
    "rlab.noRunsTitle": "No Reliability Lab runs yet",
    "rlab.noRunsDesc": "Select a built-in RL-1, RL-2, RL-3, or Live Gemini suite above and click Run Evaluation Suite to generate SHA-256 evidence reports.",
    "rlab.runEvidence": "Run Evidence",
    "rlab.evidenceArtifact": "Evidence Report Artifact",
    "rlab.liveQuotaNotice": "LIVE mode calls the configured Gemini API using synthetic PII-free fixtures only. If API quota is exhausted (429), affected cases are reported honestly as NOT_TESTED/BLOCKED.",
    "rlab.liveUnavailableNotice": "LIVE mode is unavailable because GEMINI_API_KEY is not configured on the backend. Running this suite in SIMULATION mode records cases honestly as NOT_TESTED.",

    "dash.activeAccounts": "Active Customer Accounts",
    "dash.pipelineValue": "Sales Pipeline Value (Open)",
    "dash.wonVsLost": "Won vs Lost Deals",
    "dash.operationalTasks": "Operational Tasks",
    "dash.periodComparison": "Period Comparison",
    "dash.teamWorkload": "Team Operational Workload",
    "dash.recentActivities": "Recent Business Activities",
    "dash.noOpenTasksTitle": "No open tasks",
    "dash.noOpenTasksDesc": "Create your first operational task in Operations to track team workload and SLA deadlines here.",
    "dash.noActivityTitle": "No activity yet",
    "dash.noActivityDesc": "Add a CRM account, deal, or operational task to populate the real-time activity timeline.",

    "audit.verifyChain": "Verify Hash Chain",
    "audit.verifying": "Verifying...",
    "audit.noEventsTitle": "No audit events",
    "audit.noEventsDesc": "Security, authentication, vault, and operational events are recorded automatically in this hash-chained log.",

    "err.authExpired": "Your session has expired or credentials are invalid. Sign in again to continue.",
    "err.forbidden": "Your current role does not have permission for this action. Ask a Tenant Admin to review your RBAC role in Account & Team Settings.",
    "err.notFound": "The requested record was not found in the active organization. Refresh the list or verify your selected Organization and Workspace.",
    "err.validation": "One or more input fields failed validation. Check required fields, formats, and length constraints before retrying.",
    "err.rateLimit": "Rate limit or upstream provider quota reached. Wait briefly before retrying and avoid rapid repeated requests.",
    "err.network": "Cannot reach the NEXORA backend API. Verify the backend server is running on port 8000 and check System Information in Settings.",
    "err.server": "The backend encountered an unexpected error. Retry once, then inspect Reliability & DLQ or Audit Trail for details.",
    "auth.googleSignIn": "Continue with Google (PKCE)",
    "auth.googleRedirecting": "Redirecting to Google...",
    "auth.googleNotConfigured": "Google OAuth is not configured on this local server yet. Use email & password or set GOOGLE_OAUTH_CLIENT_ID/SECRET.",
    "auth.googleCallbackTitle": "Completing Google Sign-In",
    "auth.googleCallbackWorking": "Verifying OAuth PKCE state, nonce, and Google identity claims...",
    "auth.orContinueWith": "or continue with Google",
    "page.ownerConsole.title": "Platform Owner Console",
    "page.ownerConsole.subtitle": "Protected owner-only aggregate platform analytics, Free Beta capacity controls, host health, and support triage.",
    "page.support.title": "Support & Diagnostics",
    "page.support.subtitle": "Submit sanitized issue reports with safe diagnostic metadata, check system status, and review troubleshooting guidance.",
    "byok.sectionTitle": "AI Provider Keys — BYOK (AES-256-GCM Vault)",
    "byok.sectionSubtitle": "Connect your own supported AI provider key. Keys are encrypted server-side and never returned in plaintext.",
    "byok.addButton": "Save Encrypted Key",
    "byok.testButton": "Test Connection",
    "byok.revokeButton": "Revoke",
    "byok.deleteButton": "Delete",
    "byok.noKeysTitle": "No BYOK AI keys configured",
    "byok.noKeysDesc": "Add your own Gemini API key for real AI execution, or continue using deterministic Simulation mode.",
    "usage.sectionTitle": "Usage & Free Beta Resource Quotas",
    "usage.ownerExemptBadge": "OWNER FULL ACCESS (Exempt from Beta Quotas)",
    "usage.betaEnforcedBadge": "FREE BETA QUOTAS ACTIVE",
    "marketplace.reauthorize": "Reauthorize Key",
    "marketplace.disconnect": "Disconnect & Revoke",
  },
  tr: {
    "common.loading": "Yükleniyor...",
    "common.close": "Kapat",
    "common.cancel": "İptal",
    "common.save": "Kaydet",
    "common.create": "Oluştur",
    "common.refresh": "Yenile",
    "common.applyFilter": "Filtreyi Uygula",
    "common.details": "Detaylar",
    "common.inspect": "İncele",
    "common.openReport": "Raporu Aç",
    "common.signOut": "Çıkış Yap",
    "common.signedInAs": "Oturum açan",
    "common.organization": "Organizasyon:",
    "common.workspace": "Çalışma Alanı:",
    "common.platformMode": "Platform Modu:",
    "common.language": "Dil",
    "common.allWorkspaces": "Tüm çalışma alanları",
    "common.whatToDoNext": "Önerilen sonraki adım:",
    "common.retryHint": "Girdi alanlarını kontrol edin veya sayfayı yenileyin. Sorun sürerse Ayarlar > Sistem Bilgisi bölümünü inceleyin.",
    "common.emptyHint": "Kayıt eklemek için yukarıdaki oluşturma formunu kullanın veya çalışma alanı/filtre seçimini değiştirin.",
    "common.status": "Durum",
    "common.actions": "İşlemler",
    "common.name": "Ad",
    "common.email": "E-posta",
    "common.role": "Rol",
    "common.version": "Sürüm",
    "common.mode": "Mod",
    "common.score": "Skor",
    "common.time": "Zaman",

    "nav.dashboard": "Yönetici Paneli",
    "nav.capabilities": "Yetkinlik Kataloğu",
    "nav.crm": "CRM & Satış Hattı",
    "nav.operations": "Operasyonlar",
    "nav.data": "Veri İçe/Dışa Aktarım",
    "nav.reports": "Raporlar",
    "nav.agents": "AI Ajanları",
    "nav.knowledge": "Bilgi Bankası (RAG)",
    "nav.prompts": "Prompt Stüdyosu",
    "nav.evaluations": "AI Değerlendirmeleri",
    "nav.mcp": "MCP Ağ Geçidi",
    "nav.workflows": "İş Akışları",
    "nav.integrations": "API & Webhooklar",
    "nav.marketplace": "Entegrasyon Pazarı",
    "nav.whatsapp": "WhatsApp Merkezi",
    "nav.voice": "Sesli AI Operasyonları",
    "nav.notifications": "Bildirimler",
    "nav.approvals": "Onay Merkezi",
    "nav.securityTesting": "Güvenlik Merkezi",
    "nav.reliability": "Dayanıklılık & DLQ",
    "nav.observability": "Gözlemlenebilirlik",
    "nav.reliabilityLab": "AI Güvenilirlik Lab",
    "nav.workspaces": "Çalışma Alanları",
    "nav.vault": "Sırlar Kasası (Vault)",
    "nav.audit": "Denetim İzi (Audit)",
    "nav.docsOnboarding": "Dokümantasyon & Kurulum",
    "nav.training": "AI Akademisi",
    "nav.support": "Destek & Tanılama",
    "nav.ownerConsole": "Platform Sahibi Konsolu",
    "nav.settings": "Hesap, Ekip & Sistem",

    "auth.signInTitle": "NEXORA'ya Giriş Yap",
    "auth.signInSubtitle": "AI İş Otomasyonu, Güvenlik ve Güvenilirlik Platformu",
    "auth.workEmail": "İş E-postası",
    "auth.password": "Parola",
    "auth.signInButton": "Giriş Yap",
    "auth.signingIn": "Giriş yapılıyor...",
    "auth.newOrgPrompt": "Yeni organizasyon mu?",
    "auth.createWorkspaceAccount": "Çalışma alanı hesabı oluştur",
    "auth.registerTitle": "NEXORA Organizasyonu Oluştur",
    "auth.registerSubtitle": "İzole tenant, varsayılan çalışma alanı ve yönetici hesabınızı kurun.",
    "auth.orgName": "Organizasyon Adı",
    "auth.fullName": "Ad Soyad",
    "auth.passwordMin8": "Parola (en az 8 karakter)",
    "auth.createAccountButton": "Hesap Oluştur",
    "auth.creatingOrg": "Organizasyon oluşturuluyor...",
    "auth.alreadyHaveAccount": "Zaten hesabınız var mı?",
    "auth.signInLink": "Giriş Yap",
    "auth.unableToSignIn": "Giriş yapılamadı. E-posta/parolanızı ve backend sunucusunun çalıştığını doğrulayın.",
    "auth.unableToRegister": "Organizasyon oluşturulamadı. Form alanlarını kontrol edip tekrar deneyin.",

    "page.dashboard.title": "Yönetici Paneli",
    "page.dashboard.subtitle": "Yetkili organizasyon veritabanı kayıtlarından canlı hesaplanan iş ve AI güvenilirlik metrikleri.",
    "page.capabilities.title": "İş Yetkinlikleri Kataloğu",
    "page.capabilities.subtitle": "NEXORA genelindeki aktif iş akışlarını, ön koşulları ve dürüst çalışma modlarını keşfedin.",
    "page.crm.title": "CRM ve Satış Hattı",
    "page.crm.subtitle": "Müşteri şirketlerini, kişileri, potansiyel müşterileri, fırsat aşamalarını ve aktiviteleri yönetin.",
    "page.operations.title": "İş Operasyonları ve Görevler",
    "page.operations.subtitle": "Projeleri, kontrollü görev durum geçişlerini, atamaları ve ekip iş yükünü yönetin.",
    "page.data.title": "Veri İçe ve Dışa Aktarım",
    "page.data.subtitle": "Doğrulanmış CSV önizleme, atomik geri alma (rollback) ve formül-korumalı dışa aktarım.",
    "page.reports.title": "İş Raporlama ve Analitik",
    "page.reports.subtitle": "CSV dışa aktarımlı satış, operasyon ve AI güvenilirlik telemetri raporları.",
    "page.agents.title": "AI Ajan Motoru ve Çoklu Ajan Operasyonları",
    "page.agents.subtitle": "Sınırlandırılmış AI ajanlarını, yerel fonksiyon çağırmayı, çoklu ajan eşgüdümünü ve çalışma izlerini yönetin.",
    "page.knowledge.title": "Bilgi Bankası ve Doküman Zekâsı (RAG)",
    "page.knowledge.subtitle": "Tenant izole dokümanları indeksleyin ve kaynak atıflı, doğrulanmış yanıtlar alın.",
    "page.prompts.title": "Prompt Mühendisliği Stüdyosu",
    "page.prompts.subtitle": "Sürümlü prompt şablonlarını, değişken şemalarını, fark karşılaştırmalarını ve güvenli test koşularını yönetin.",
    "page.evaluations.title": "AI Değerlendirme ve Regresyon Testleri",
    "page.evaluations.subtitle": "Tekrarlanabilir değerlendirme veri setlerini çalıştırın ve taban/aday skorlarını karşılaştırın.",
    "page.mcp.title": "MCP Ağ Geçidi ve Araç Yönetişimi",
    "page.mcp.subtitle": "Onaylı MCP sunucularını kaydedin, 6 kademeli risk politikalarını uygulayın ve LOCAL_ONLY erişimini yönetin.",
    "page.workflows.title": "İş Akışı Otomasyon Merkezi",
    "page.workflows.subtitle": "Deterministik dallanma ve insan onaylı, sürümlü çok adımlı iş akışları tasarlayın.",
    "page.integrations.title": "API ve İmzalı Webhook Merkezi",
    "page.integrations.subtitle": "SSRF korumalı REST bağlayıcılarını, HMAC-SHA256 webhooklarını ve idempotency kayıtlarını yönetin.",
    "page.marketplace.title": "Entegrasyon Pazarı ve Otomasyon Platformları",
    "page.marketplace.subtitle": "Yerleşik modüller, n8n/Make/Zapier adaptörleri ve planlanan harici bağlayıcıların şeffaf kataloğu.",
    "page.whatsapp.title": "WhatsApp İş İletişim Merkezi",
    "page.whatsapp.subtitle": "WhatsApp hesaplarını, Meta HMAC webhooklarını, rıza/ret kurallarını ve onaylı yanıtları yönetin.",
    "page.voice.title": "Sesli AI ve Telefon Operasyonları",
    "page.voice.subtitle": "Rıza zorunlu ses oturumları, PII maskeli transkriptler, AI taslakları ve insan devir akışları.",
    "page.notifications.title": "Çok Kanallı Bildirim Merkezi",
    "page.notifications.subtitle": "Operasyonel uyarıları, onay taleplerini ve kanal bazlı bildirim tercihlerini izleyin.",
    "page.approvals.title": "Birleşik İnsan Onay Merkezi (HITL)",
    "page.approvals.subtitle": "MCP araçları, İş Akışları, WhatsApp giden yanıtları, Sesli CRM kayıtları ve yüksek riskli işlemler için merkezi onay kuyruğu.",
    "page.securityTesting.title": "Dahili Güvenlik Test Merkezi",
    "page.securityTesting.subtitle": "10 güvenlik kategorisinde izole yerel hedeflere karşı kontrollü doğrulama taramaları.",
    "page.reliability.title": "Dayanıklılık ve Hata Yönetimi Merkezi",
    "page.reliability.subtitle": "Yeniden deneme politikalarını, devre kesicileri, sınıflandırılmış hataları ve DLQ kurtarma işlemlerini izleyin.",
    "page.observability.title": "İzleme ve Gözlemlenebilirlik",
    "page.observability.subtitle": "Canlı API gecikme yüzdeliklerini, AI token tüketimini, maliyet kaynağını ve modül sağlığını takip edin.",
    "page.reliabilityLab.title": "NEXORA AI Güvenilirlik Laboratuvarı (RL-1, RL-2, RL-3 ve Canlı Kapı)",
    "page.reliabilityLab.subtitle": "Modül 28 — Çevrimdışı SIMULATION kapılarını isteğe bağlı LIVE Gemini doğrulamasından kesin olarak ayıran, SHA-256 kanıtlı değerlendirme paketleri.",
    "page.workspaces.title": "Çalışma Alanları",
    "page.workspaces.subtitle": "Organizasyonunuz içindeki ekipleri izole çalışma alanları altında düzenleyin.",
    "page.vault.title": "Sırlar Kasası (Secrets Vault)",
    "page.vault.subtitle": "Maskeli önizleme ve anahtar rotasyonu destekli AES-256-GCM zarf şifrelemeli kimlik bilgisi kasası.",
    "page.audit.title": "Denetim İzi (Audit Trail)",
    "page.audit.subtitle": "Yalnızca eklenebilir, gizli bilgi maskeli, SHA-256 hash zincirli güvenlik ve operasyon günlüğü.",
    "page.docsOnboarding.title": "Dokümantasyon Merkezi ve Kurulum Kontrol Listesi",
    "page.docsOnboarding.subtitle": "Modül 24 — Adım adım organizasyon kurulum listesi ve güvenlik, AI operasyonları ve entegrasyon rehberleri.",
    "page.training.title": "AI Benimseme ve Yönetişim Akademisi",
    "page.training.subtitle": "Modül 26 — Kurumsal AI güvenlik eğitim modülleri ve gerçek zamanlı organizasyon benimseme ölçümü.",
    "page.settings.title": "Hesap, Ekip ve Sistem Ayarları",
    "page.settings.subtitle": "Dil tercihlerinizi, profilinizi, organizasyon RBAC üyelerini ve canlı sistem tanılama bilgilerini yönetin.",

    "settings.languageSection": "Arayüz Dili / Interface Language",
    "settings.languageDescription": "Tercih ettiğiniz görüntüleme dilini seçin. Seçiminiz oturumlar arasında kalıcı olarak saklanır.",
    "settings.languageSaved": "Dil tercihi güncellendi ve kalıcı olarak kaydedildi.",
    "settings.profileSection": "Profiliniz",
    "settings.activeOrg": "Aktif Organizasyon",
    "settings.addMemberSection": "Organizasyon Üyesi Ekle",
    "settings.initialPassword": "Başlangıç Parolası (en az 8 karakter)",
    "settings.addMemberButton": "Üye Ekle",
    "settings.memberAdded": "Ekip üyesi organizasyona eklendi.",
    "settings.teamSection": "Organizasyon Ekibi",
    "settings.systemInfoSection": "Sistem Bilgisi ve Yerel Çalışma Ortamı",
    "settings.systemInfoSubtitle": "Gizli bilgi içermeyen canlı çalışma durumu, API adresleri, veritabanı bağlantısı ve aktif AI sağlayıcı bilgileri.",
    "settings.nexoraVersion": "NEXORA Sürümü",
    "settings.buildNumber": "Derleme (Build) Numarası",
    "settings.executionMode": "Çalışma Modu",
    "settings.apiAddress": "API Adresi",
    "settings.localDevAddress": "Yerel Geliştirme Adresi ve Portu",
    "settings.backendHealth": "Backend Sağlık Durumu",
    "settings.databaseConnection": "Veritabanı Bağlantısı",
    "settings.activeAiProvider": "Aktif AI Sağlayıcısı",
    "settings.vaultCipher": "Sırlar Kasası Şifrelemesi",
    "settings.rateLimiter": "Hız Sınırlayıcı (Rate Limiter)",
    "settings.vectorStore": "Vektör Deposu Arka Ucu",
    "settings.connected": "BAĞLI",
    "settings.disconnected": "BAĞLANTI YOK",
    "settings.healthy": "SAĞLIKLI",
    "settings.degraded": "KISMİ SORUNLU",
    "settings.unreachable": "ERİŞİLEMİYOR",
    "settings.configured": "Yapılandırıldı",
    "settings.notConfigured": "Yapılandırılmadı",
    "settings.featureFlagsSection": "Ortam Özellik Bayrakları (Modül 23)",
    "settings.featureFlagsSubtitle": "Organizasyon kapsamlı, denetim kayıtlı ve yalnızca yönetici yetkisiyle değiştirilebilen sistem bayrakları.",

    "rlab.releaseGateSummary": "Sürüm Kapısı (Release Gate) Özeti",
    "rlab.offlineSimulationGate": "Çevrimdışı Simülasyon Sürüm Kapısı (RL-1 / RL-2 / RL-3)",
    "rlab.liveProviderGate": "Canlı Gemini Function Calling Kapısı (LIVE-01–LIVE-07)",
    "rlab.separationNotice": "Dürüstlük Ayrımı: Çevrimdışı SIMULATION sonuçları ile gerçek LIVE Gemini sağlayıcı sonuçları bağımsız değerlendirilir ve asla birbirine karıştırılmaz.",
    "rlab.executeSuite": "Güvenilirlik Paketi Çalıştır",
    "rlab.evaluationSuite": "Değerlendirme Paketi",
    "rlab.executionTrack": "Çalışma Modu",
    "rlab.targetRef": "Hedef Sürüm / Referans",
    "rlab.runSuiteButton": "Değerlendirme Paketini Çalıştır",
    "rlab.runningSuite": "Değerlendirme Paketi Çalıştırılıyor...",
    "rlab.regressionComparison": "Regresyon Karşılaştırması (Taban vs Aday)",
    "rlab.baselineRun": "Taban Koşusu (Baseline)",
    "rlab.candidateRun": "Aday Koşusu (Candidate)",
    "rlab.compareRuns": "Koşuları Karşılaştır",
    "rlab.historicalRuns": "Geçmiş Değerlendirme Koşuları",
    "rlab.noRunsTitle": "Henüz Güvenilirlik Lab koşusu yok",
    "rlab.noRunsDesc": "SHA-256 kanıt raporu üretmek için yukarıdan bir RL-1, RL-2, RL-3 veya Canlı Gemini paketi seçip çalıştırın.",
    "rlab.runEvidence": "Koşu Kanıtı",
    "rlab.evidenceArtifact": "Kanıt Raporu Çıktısı",
    "rlab.liveQuotaNotice": "LIVE modu yalnızca sentetik (PII içermeyen) test verileriyle yapılandırılmış Gemini API'sini çağırır. Kota aşımında (429) ilgili vakalar dürüstçe NOT_TESTED/BLOCKED olarak işaretlenir.",
    "rlab.liveUnavailableNotice": "Backend tarafında GEMINI_API_KEY yapılandırılmadığı için LIVE modu kapalıdır. Bu paket SIMULATION modunda çalıştırıldığında vakalar dürüstçe NOT_TESTED olarak kaydedilir.",

    "dash.activeAccounts": "Aktif Müşteri Hesapları",
    "dash.pipelineValue": "Satış Hattı Değeri (Açık)",
    "dash.wonVsLost": "Kazanılan / Kaybedilen Fırsatlar",
    "dash.operationalTasks": "Operasyonel Görevler",
    "dash.periodComparison": "Dönem Karşılaştırması",
    "dash.teamWorkload": "Ekip Operasyonel İş Yükü",
    "dash.recentActivities": "Son İş Aktiviteleri",
    "dash.noOpenTasksTitle": "Açık görev bulunmuyor",
    "dash.noOpenTasksDesc": "Ekip iş yükünü ve SLA tarihlerini burada izlemek için Operasyonlar ekranından ilk görevinizi oluşturun.",
    "dash.noActivityTitle": "Henüz aktivite yok",
    "dash.noActivityDesc": "Gerçek zamanlı aktivite akışını görmek için bir CRM şirketi, fırsat veya operasyon görevi ekleyin.",

    "audit.verifyChain": "Hash Zincirini Doğrula",
    "audit.verifying": "Doğrulanıyor...",
    "audit.noEventsTitle": "Denetim kaydı bulunmuyor",
    "audit.noEventsDesc": "Güvenlik, kimlik doğrulama, kasa ve operasyon olayları bu hash-zincirli günlüğe otomatik kaydedilir.",

    "err.authExpired": "Oturum süreniz doldu veya kimlik bilgileriniz geçersiz. Devam etmek için tekrar giriş yapın.",
    "err.forbidden": "Mevcut rolünüzün bu işlem için yetkisi bulunmuyor. Hesap ve Ekip Ayarları üzerinden bir Tenant Admin'den RBAC rolünüzü güncellemesini isteyin.",
    "err.notFound": "İstenen kayıt aktif organizasyonda bulunamadı. Listeyi yenileyin veya üst çubuktaki Organizasyon/Çalışma Alanı seçimini kontrol edin.",
    "err.validation": "Bir veya daha fazla alan doğrulamadan geçemedi. Zorunlu alanları, biçimleri ve uzunluk sınırlarını kontrol edip tekrar deneyin.",
    "err.rateLimit": "Hız sınırı veya üst sağlayıcı kotası aşıldı. Kısa bir süre bekleyip tekrar deneyin.",
    "err.network": "NEXORA backend API'sine erişilemiyor. Backend sunucusunun 8000 portunda çalıştığını doğrulayın ve Ayarlar > Sistem Bilgisi alanını kontrol edin.",
    "err.server": "Sunucu beklenmeyen bir hata ile karşılaştı. İşlemi bir kez yeniden deneyin; sürerse Dayanıklılık & DLQ veya Denetim İzi kayıtlarını inceleyin.",
    "auth.googleSignIn": "Google ile Devam Et (PKCE)",
    "auth.googleRedirecting": "Google'a yönlendiriliyor...",
    "auth.googleNotConfigured": "Google OAuth bu yerel sunucuda henüz yapılandırılmadı. E-posta/parola ile giriş yapabilir veya GOOGLE_OAUTH_CLIENT_ID/SECRET tanımlayabilirsiniz.",
    "auth.googleCallbackTitle": "Google Girişi Tamamlanıyor",
    "auth.googleCallbackWorking": "OAuth PKCE durumu, nonce ve Google kimlik doğrulaması kontrol ediliyor...",
    "auth.orContinueWith": "veya Google ile devam edin",
    "page.ownerConsole.title": "Platform Sahibi Konsolu",
    "page.ownerConsole.subtitle": "Yalnızca platform sahibine açık toplu analitikler, Ücretsiz Beta kota ayarları, sunucu sağlığı ve destek takibi.",
    "page.support.title": "Destek ve Tanılama",
    "page.support.subtitle": "Sırları otomatik maskelenen hata raporları gönderin, sistem durumunu izleyin ve sorun giderme rehberini inceleyin.",
    "byok.sectionTitle": "AI Sağlayıcı Anahtarları — BYOK (AES-256-GCM Kasa)",
    "byok.sectionSubtitle": "Desteklenen AI sağlayıcı API anahtarınızı güvenle ekleyin. Anahtarlar sunucuda şifrelenir ve asla düz metin döndürülmez.",
    "byok.addButton": "Şifreli Anahtarı Kaydet",
    "byok.testButton": "Bağlantıyı Test Et",
    "byok.revokeButton": "İptal Et",
    "byok.deleteButton": "Sil",
    "byok.noKeysTitle": "Henüz BYOK AI anahtarı eklenmedi",
    "byok.noKeysDesc": "Gerçek Gemini AI çalıştırmak için kendi API anahtarınızı ekleyin veya deterministik Simülasyon modunu kullanın.",
    "usage.sectionTitle": "Kullanım ve Ücretsiz Beta Kaynak Kotaları",
    "usage.ownerExemptBadge": "PLATFORM SAHİBİ TAM ERİŞİM (Beta Kotasından Muaf)",
    "usage.betaEnforcedBadge": "ÜCRETSİZ BETA KOTALARI AKTİF",
    "marketplace.reauthorize": "Anahtarı Yenile",
    "marketplace.disconnect": "Bağlantıyı Kes ve İptal Et",
  },
};

export type TranslationKey = keyof TranslationDictionary;
