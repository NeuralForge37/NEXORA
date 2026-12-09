import { useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  Bot,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  KeyRound,
  MessageSquarePlus,
  RefreshCw,
  Send,
  ShieldAlert,
  Sparkles,
  Trash2,
  Wrench,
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
  AgentExecution,
  AgentToolMeta,
  AIAgent,
  MultiAgentRun,
} from "../../shared/types/api";

interface AgentMemoryMessageItem {
  id: string;
  role: string;
  content: string;
  execution_id?: string | null;
  created_at: string;
}

interface AgentMemorySessionItem {
  id: string;
  session_key: string;
  agent_id: string;
  message_count: number;
  last_message_at: string;
  created_at: string;
  messages: AgentMemoryMessageItem[];
}

type AgentProviderChoice =
  | "simulation"
  | "gemini"
  | "openai"
  | "anthropic"
  | "nvidia_nim"
  | "openai_compatible";

const DEFAULT_MODEL_BY_PROVIDER: Record<AgentProviderChoice, string> = {
  simulation: "nexora-sim-deterministic-v1",
  gemini: "gemini-3.5-flash-lite",
  openai: "gpt-4o-mini",
  anthropic: "claude-3-5-haiku-latest",
  nvidia_nim: "meta/llama-3.3-70b-instruct",
  openai_compatible: "custom-model",
};

interface ErrorClassification {
  kind: "PERMISSION" | "CONNECTION" | "APPROVAL" | "ERROR";
  titleEn: string;
  titleTr: string;
  hintEn: string;
  hintTr: string;
  ctaPath?: string;
  ctaEn?: string;
  ctaTr?: string;
}

function classifyAgentError(raw: string): ErrorClassification {
  const lower = raw.toLowerCase();
  if (lower.includes("403") || lower.includes("permission") || lower.includes("forbidden") || lower.includes("lacks")) {
    return {
      kind: "PERMISSION",
      titleEn: "Permission Required",
      titleTr: "Yetki Eksikliği",
      hintEn: "Your role does not allow this agent or tool action. Ask your Tenant Admin to grant access.",
      hintTr: "Rolünüz bu ajan veya araç işlemine izin vermiyor. Kiracı Yöneticinizden yetki isteyin.",
    };
  }
  if (
    lower.includes("api key") ||
    lower.includes("byok") ||
    lower.includes("unconfigured") ||
    lower.includes("not configured") ||
    lower.includes("connect") ||
    lower.includes("503") ||
    lower.includes("network")
  ) {
    return {
      kind: "CONNECTION",
      titleEn: "AI Provider Not Connected",
      titleTr: "AI Sağlayıcısı Bağlı Değil",
      hintEn: "Add your Gemini, OpenAI, or Anthropic API key in Settings (BYOK) or select an offline Simulation agent.",
      hintTr: "Ayarlar (BYOK) bölümünden Gemini, OpenAI veya Anthropic anahtarınızı ekleyin ya da çevrimdışı Simülasyon ajanını seçin.",
      ctaPath: "/settings",
      ctaEn: "Open AI Key Settings",
      ctaTr: "AI Anahtar Ayarlarını Aç",
    };
  }
  if (lower.includes("approval") || lower.includes("blocked")) {
    return {
      kind: "APPROVAL",
      titleEn: "Waiting for Human Approval",
      titleTr: "İnsan Onayı Bekliyor",
      hintEn: "This action modifies records or sends external communication and paused safely for approval.",
      hintTr: "Bu işlem kayıt değişikliği veya dış iletişim içerdiği için güvenle onay kuyruğunda duraklatıldı.",
      ctaPath: "/approvals",
      ctaEn: "Open Approval Center",
      ctaTr: "Onay Merkezini Aç",
    };
  }
  return {
    kind: "ERROR",
    titleEn: "Execution Error",
    titleTr: "Çalıştırma Hatası",
    hintEn: "Inspect the error details below or try simplifying the task prompt.",
    hintTr: "Aşağıdaki hata detayını inceleyin veya görev istemini sadeleştirerek tekrar deneyin.",
  };
}

function formatAssistantBubbleText(
  rawText: string,
  structured?: Record<string, unknown> | null
): string {
  const extractFromObj = (obj: Record<string, unknown>): string | null => {
    const answer = typeof obj.answer === "string" ? obj.answer.trim() : "";
    const summary = typeof obj.summary === "string" ? obj.summary.trim() : "";
    const lead = answer || summary;
    const bulletsRaw = obj.key_points ?? obj.findings ?? obj.recommendations;
    const bullets = Array.isArray(bulletsRaw)
      ? bulletsRaw.map((b) => String(b).trim()).filter(Boolean)
      : [];
    if (lead && bullets.length > 0) {
      return `${lead}\n\n${bullets.map((b) => `• ${b}`).join("\n")}`;
    }
    if (lead) return lead;
    if (bullets.length > 0) return bullets.map((b) => `• ${b}`).join("\n");
    return null;
  };

  if (structured && typeof structured === "object") {
    const formatted = extractFromObj(structured);
    if (formatted) return formatted;
  }

  const trimmed = rawText.trim();
  if (trimmed.startsWith("{") && trimmed.endsWith("}")) {
    try {
      const parsed = JSON.parse(trimmed) as unknown;
      if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
        const formatted = extractFromObj(parsed as Record<string, unknown>);
        if (formatted) return formatted;
      }
    } catch {
      // Keep original text if not JSON
    }
  }
  return rawText;
}

export function AgentsPage() {
  const { activeWorkspace, hasPermission } = useAuth();
  const { t, tx } = useLocale();
  const [agents, setAgents] = useState<AIAgent[]>([]);
  const [tools, setTools] = useState<AgentToolMeta[]>([]);
  const [executions, setExecutions] = useState<AgentExecution[]>([]);
  const [multiRuns, setMultiRuns] = useState<MultiAgentRun[]>([]);
  const [sessions, setSessions] = useState<AgentMemorySessionItem[]>([]);
  const [activeSessionKey, setActiveSessionKey] = useState<string>("default-session");
  const [memoryWindow, setMemoryWindow] = useState<number>(10);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [showMultiAgent, setShowMultiAgent] = useState(false);
  const [showInspector, setShowInspector] = useState(true);

  // Create agent form
  const [name, setName] = useState("");
  const [roleType, setRoleType] = useState<"GENERAL" | "COORDINATOR" | "SPECIALIST">("GENERAL");
  const [provider, setProvider] = useState<AgentProviderChoice>("simulation");
  const [modelName, setModelName] = useState<string>(DEFAULT_MODEL_BY_PROVIDER.simulation);
  const [description, setDescription] = useState("");
  const [systemInstructions, setSystemInstructions] = useState(
    "Assist operations teams using only authorized organization data."
  );
  const [selectedTools, setSelectedTools] = useState<string[]>(["rag_search_knowledge"]);
  const [outputSchema, setOutputSchema] = useState<"" | "generic_answer" | "specialist_report">(
    "generic_answer"
  );

  // Chat / Single-agent execution form
  const [runAgentId, setRunAgentId] = useState("");
  const [runInput, setRunInput] = useState("");
  const [running, setRunning] = useState(false);
  const [activeExecId, setActiveExecId] = useState<string | null>(null);
  const [livePhase, setLivePhase] = useState<string | null>(null);

  // Multi-agent form
  const [coordId, setCoordId] = useState("");
  const [specIds, setSpecIds] = useState<string[]>([]);
  const [multiTask, setMultiTask] = useState("");
  const [maxDelegations, setMaxDelegations] = useState(2);

  const loadSessions = useCallback(async (agentId: string) => {
    if (!agentId) {
      setSessions([]);
      return;
    }
    try {
      const res = await apiRequest<AgentMemorySessionItem[]>(`/agents/${agentId}/sessions?limit=20`);
      const valid = Array.isArray(res.data)
        ? res.data.filter(
            (item): item is AgentMemorySessionItem =>
              Boolean(item && typeof item.session_key === "string" && Array.isArray(item.messages))
          )
        : [];
      setSessions(valid);
    } catch {
      setSessions([]);
    }
  }, []);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [agentsRes, toolsRes, execRes, multiRes] = await Promise.all([
        apiRequest<AIAgent[]>("/agents"),
        apiRequest<AgentToolMeta[]>("/agents/tools/catalog"),
        apiRequest<AgentExecution[]>("/agents/executions?limit=20"),
        apiRequest<MultiAgentRun[]>("/agents/multi-runs?limit=10"),
      ]);
      setAgents(agentsRes.data);
      setTools(toolsRes.data);
      setExecutions(execRes.data);
      setMultiRuns(multiRes.data);
      const effectiveAgentId = runAgentId || agentsRes.data[0]?.id || "";
      if (!runAgentId && effectiveAgentId) {
        setRunAgentId(effectiveAgentId);
      }
      if (effectiveAgentId) {
        await loadSessions(effectiveAgentId);
      }
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : tx("Failed to load AI Agent Engine data.", "AI Ajan Motoru verileri yüklenemedi.")
      );
    } finally {
      setLoading(false);
    }
  }, [loadSessions, runAgentId, tx]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  useEffect(() => {
    if (runAgentId) {
      void loadSessions(runAgentId);
    }
  }, [runAgentId, loadSessions]);

  function toggleTool(toolName: string) {
    setSelectedTools((prev) =>
      prev.includes(toolName) ? prev.filter((item) => item !== toolName) : [...prev, toolName]
    );
  }

  function toggleSpecialist(agentId: string) {
    setSpecIds((prev) =>
      prev.includes(agentId) ? prev.filter((id) => id !== agentId) : [...prev, agentId]
    );
  }

  function handleProviderChange(nextProvider: AgentProviderChoice) {
    setProvider(nextProvider);
    setModelName(DEFAULT_MODEL_BY_PROVIDER[nextProvider]);
  }

  async function handleCreateAgent(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      const res = await apiRequest<AIAgent>("/agents", {
        method: "POST",
        body: JSON.stringify({
          name,
          workspace_id: activeWorkspace?.id ?? null,
          role_type: roleType,
          description,
          provider,
          model_name: modelName.trim() || DEFAULT_MODEL_BY_PROVIDER[provider],
          system_instructions: systemInstructions,
          allowed_tools: selectedTools,
          output_schema_name: outputSchema || null,
        }),
      });
      setNotice(
        tx(
          `Created assistant "${res.data.name}" (${res.data.provider} / ${res.data.model_name}).`,
          `"${res.data.name}" asistanı oluşturuldu (${res.data.provider} / ${res.data.model_name}).`
        )
      );
      setName("");
      setDescription("");
      setRunAgentId(res.data.id);
      setShowCreateForm(false);
      await loadAll();
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : tx("Failed to create AI agent.", "AI ajanı oluşturulamadı.")
      );
    }
  }

  async function handleRunAgent(e: React.FormEvent) {
    e.preventDefault();
    if (!runAgentId || !runInput.trim()) return;
    const chosenAgent = agents.find((a) => a.id === runAgentId);
    setRunning(true);
    setError(null);
    setNotice(null);
    setLivePhase(
      tx(
        `Working with ${chosenAgent?.name ?? "assistant"} (${chosenAgent?.provider ?? "unknown"} · ${chosenAgent?.model_name ?? "default"})...`,
        `${chosenAgent?.name ?? "asistan"} çalışıyor (${chosenAgent?.provider ?? "bilinmiyor"} · ${chosenAgent?.model_name ?? "varsayılan"})...`
      )
    );
    try {
      const bodyPayload: Record<string, unknown> = {
        input_text: runInput,
        workspace_id: activeWorkspace?.id ?? null,
        memory_window: memoryWindow,
      };
      if (activeSessionKey.trim()) {
        bodyPayload.session_id = activeSessionKey.trim();
      }
      const res = await apiRequest<AgentExecution>(`/agents/${runAgentId}/run`, {
        method: "POST",
        body: JSON.stringify(bodyPayload),
      });
      setActiveExecId(res.data.id);
      setRunInput("");
      setLivePhase(null);
      setNotice(
        res.data.tool_calls_used > 0
          ? tx(
              `Done: ${res.data.status} — used ${res.data.tool_calls_used} tool(s) across ${res.data.rounds_used} round(s).`,
              `Tamamlandı: ${res.data.status} — ${res.data.rounds_used} turda ${res.data.tool_calls_used} araç kullanıldı.`
            )
          : tx(
              `Done: ${res.data.status} — answered directly (no external tools invoked).`,
              `Tamamlandı: ${res.data.status} — doğrudan yanıtlandı (harici araç çağrısı yapılmadı).`
            )
      );
      await loadAll();
    } catch (err) {
      setLivePhase(null);
      setError(
        err instanceof ApiError
          ? err.message
          : tx("Agent execution failed.", "Ajan çalıştırması başarısız oldu.")
      );
    } finally {
      setRunning(false);
    }
  }

  async function handleClearSession(sessionKey: string) {
    if (!runAgentId || !sessionKey) return;
    setError(null);
    setNotice(null);
    try {
      await apiRequest(`/agents/${runAgentId}/sessions/${encodeURIComponent(sessionKey)}`, {
        method: "DELETE",
      });
      setNotice(
        tx(
          `Cleared conversation memory "${sessionKey}".`,
          `"${sessionKey}" sohbet hafızası temizlendi.`
        )
      );
      await loadSessions(runAgentId);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : tx("Failed to clear memory session.", "Hafıza oturumu temizlenemedi.")
      );
    }
  }

  function handleStartNewSession() {
    const stamp = new Date().toISOString().slice(11, 19).replace(/:/g, "");
    setActiveSessionKey(`chat-${stamp}`);
  }

  async function handleRunMultiAgent(e: React.FormEvent) {
    e.preventDefault();
    if (!coordId || specIds.length === 0 || !multiTask.trim()) return;
    setRunning(true);
    setError(null);
    setNotice(null);
    try {
      const res = await apiRequest<MultiAgentRun>("/agents/multi-run", {
        method: "POST",
        body: JSON.stringify({
          coordinator_agent_id: coordId,
          specialist_agent_ids: specIds,
          task_input: multiTask,
          workspace_id: activeWorkspace?.id ?? null,
          max_delegations: maxDelegations,
        }),
      });
      setNotice(
        tx(
          `Multi-agent run finished: ${res.data.status} (${res.data.delegations_used}/${res.data.max_delegations} delegations).`,
          `Çoklu ajan çalıştırması tamamlandı: ${res.data.status} (${res.data.delegations_used}/${res.data.max_delegations} delegasyon).`
        )
      );
      await loadAll();
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : tx("Multi-agent run failed.", "Çoklu ajan çalıştırması başarısız oldu.")
      );
    } finally {
      setRunning(false);
    }
  }

  const activeAgent = agents.find((a) => a.id === runAgentId) ?? agents[0] ?? null;
  const activeSession = sessions.find((s) => s.session_key === activeSessionKey) ?? null;
  const coordinators = agents.filter((a) => a.role_type === "COORDINATOR");
  const specialists = agents.filter((a) => a.role_type === "SPECIALIST");
  const inspectedExecution =
    executions.find((ex) => ex.id === activeExecId) ?? executions[0] ?? null;

  // Map execution IDs for enriching assistant bubbles with honest tool-usage & mode metadata
  const execById = Object.fromEntries(executions.map((ex) => [ex.id, ex]));

  // Honest page status derived from the active agent & latest execution (NOT hardcoded global SIMULATION)
  const agentHeaderStatus = (() => {
    if (inspectedExecution?.execution_mode === "LIVE") return "LIVE";
    if (inspectedExecution?.execution_mode === "UNCONFIGURED") return "NOT CONNECTED";
    if (activeAgent?.provider === "simulation") return "SIMULATION";
    if (
      activeAgent &&
      ["gemini", "openai", "anthropic", "nvidia_nim", "openai_compatible"].includes(
        activeAgent.provider
      )
    ) {
      return "TESTED";
    }
    return "TESTED";
  })();

  const errorClass = error ? classifyAgentError(error) : null;

  function toOutcomeBadge(status: string): "PASS" | "BLOCKED" | "FAIL" {
    if (status === "COMPLETED") return "PASS";
    if (status === "BLOCKED_APPROVAL_REQUIRED" || status === "BLOCKED") return "BLOCKED";
    return "FAIL";
  }

  function renderExecutionOutcomeSummary(ex: AgentExecution) {
    const usedTools = Array.from(
      new Set(ex.steps.filter((s) => s.step_type === "TOOL_CALL" && s.tool_name).map((s) => s.tool_name as string))
    );
    const isBlocked = ex.status.includes("BLOCKED");
    const isFailed = ex.status === "FAILED";

    return (
      <div className="chat-outcome-meta">
        <ModeBadge mode={ex.execution_mode === "UNCONFIGURED" ? "NOT CONNECTED" : ex.execution_mode} />
        <span style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
          {isFailed ? (
            <AlertCircle size={13} style={{ color: "var(--nx-critical)" }} />
          ) : isBlocked ? (
            <ShieldAlert size={13} style={{ color: "var(--nx-simulation)" }} />
          ) : (
            <CheckCircle2 size={13} style={{ color: "var(--nx-live)" }} />
          )}
          <strong>
            {isBlocked
              ? tx("Paused for Human Approval", "İnsan Onayı İçin Duraklatıldı")
              : isFailed
                ? tx("Could Not Complete Task", "Görev Tamamlanamadı")
                : tx("Task Completed", "Görev Tamamlandı")}
          </strong>
        </span>
        <span>·</span>
        <span>
          {usedTools.length > 0
            ? tx(`Tools used: ${usedTools.join(", ")}`, `Kullanılan araçlar: ${usedTools.join(", ")}`)
            : tx(
                "No tools called (direct model reply)",
                "Araç çağrısı yapılmadı (doğrudan model yanıtı)"
              )}
        </span>
        {ex.execution_mode === "SIMULATION" && (
          <span>
            · {tx("Offline simulator (connect a BYOK key in Settings for live AI)", "Çevrimdışı simülatör (canlı AI için Ayarlar'dan anahtar bağlayın)")}
          </span>
        )}
        {isBlocked && (
          <Link to="/approvals" style={{ fontWeight: 600 }}>
            {tx("Review in Approval Center →", "Onay Merkezinde İncele →")}
          </Link>
        )}
        <button
          type="button"
          className="btn btn-ghost"
          style={{ padding: "2px 6px", fontSize: 11, marginLeft: "auto" }}
          onClick={() => {
            setActiveExecId(ex.id);
            setShowInspector(true);
          }}
        >
          <Wrench size={12} />
          <span>{tx("Details", "Ayrıntılar")}</span>
        </button>
      </div>
    );
  }

  const starterTasks = [
    tx("Search our CRM companies and summarize active accounts", "CRM şirketlerimizi ara ve aktif hesapları özetle"),
    tx("List our open operational tasks and highlight overdue items", "Açık operasyon görevlerimizi listele ve gecikenleri vurgula"),
    tx("Search our knowledge base for customer refund and SLA policies", "Bilgi tabanımızda müşteri iade ve SLA politikalarını ara"),
  ];

  return (
    <>
      <div className="page-header">
        <div>
          <h1>{t("page.agents.title")}</h1>
          <p className="page-subtitle">
            {tx(
              "Type a business task in plain language. Your assistant remembers conversation context, uses only authorized tools, and clearly shows what happened.",
              "Görevinizi doğal dille yazın. Asistanınız sohbet bağlamını hatırlar, yalnızca yetkili araçları kullanır ve ne yapıldığını açıkça gösterir."
            )}
          </p>
        </div>
        <div className="topbar-controls">
          <ModeBadge mode={agentHeaderStatus} />
          {hasPermission("agents:manage") && (
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => setShowCreateForm((prev) => !prev)}
            >
              <Bot size={15} />
              <span>
                {showCreateForm
                  ? tx("Close Agent Builder", "Ajan Oluşturucuyu Kapat")
                  : tx("New AI Agent", "Yeni AI Ajanı")}
              </span>
            </button>
          )}
          <button
            type="button"
            className="btn"
            onClick={() => setShowInspector((prev) => !prev)}
          >
            <Wrench size={14} />
            <span>
              {showInspector
                ? tx("Hide Trace Panel", "İz Panelini Gizle")
                : tx("Show Trace Panel", "İz Panelini Göster")}
            </span>
          </button>
          <button type="button" className="btn" onClick={() => void loadAll()}>
            <RefreshCw size={14} />
            <span>{t("common.refresh")}</span>
          </button>
        </div>
      </div>

      {error && errorClass && (
        <div className="alert alert-error" role="alert">
          <div>
            <strong>
              {tx(errorClass.titleEn, errorClass.titleTr)}:
            </strong>{" "}
            {error}
            <div style={{ fontSize: 12, marginTop: 4, opacity: 0.92 }}>
              {tx(errorClass.hintEn, errorClass.hintTr)}{" "}
              {errorClass.ctaPath && (
                <Link to={errorClass.ctaPath} style={{ fontWeight: 600 }}>
                  {tx(errorClass.ctaEn ?? "", errorClass.ctaTr ?? "")} →
                </Link>
              )}
            </div>
          </div>
          <button type="button" className="btn" onClick={() => setError(null)}>
            {t("common.close")}
          </button>
        </div>
      )}
      {!error && <ErrorBanner error={null} />}
      <SuccessBanner message={notice} />

      {loading ? (
        <LoadingState
          label={tx("Loading your AI Assistant & conversation memory...", "AI Asistanınız ve sohbet hafızası yükleniyor...")}
        />
      ) : (
        <div style={{ display: "grid", gap: 16 }}>
          {showCreateForm && hasPermission("agents:manage") && (
            <section className="card">
              <h2 style={{ marginTop: 0, fontSize: 17 }}>
                {tx("Create AI Agent (BYOK & Offline Simulator)", "AI Ajanı Oluştur (BYOK ve Çevrimdışı Simülatör)")}
              </h2>
              <form onSubmit={(e) => void handleCreateAgent(e)} style={{ display: "grid", gap: 10 }}>
                <div style={{ display: "grid", gridTemplateColumns: "2fr 1fr 1fr", gap: 8 }}>
                  <input
                    className="input"
                    placeholder={tx(
                      "Agent name (e.g. Customer Support Assistant)",
                      "Ajan adı (örn. Müşteri Destek Asistanı)"
                    )}
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    required
                  />
                  <select
                    className="select"
                    value={roleType}
                    onChange={(e) =>
                      setRoleType(e.target.value as "GENERAL" | "COORDINATOR" | "SPECIALIST")
                    }
                  >
                    <option value="GENERAL">{tx("Role: GENERAL", "Rol: GENEL")}</option>
                    <option value="COORDINATOR">{tx("Role: COORDINATOR", "Rol: KOORDİNATÖR")}</option>
                    <option value="SPECIALIST">{tx("Role: SPECIALIST", "Rol: UZMAN")}</option>
                  </select>
                  <select
                    className="select"
                    aria-label={tx("AI Provider", "AI Sağlayıcısı")}
                    value={provider}
                    onChange={(e) => handleProviderChange(e.target.value as AgentProviderChoice)}
                  >
                    <option value="simulation">
                      {tx("Provider: simulation (Offline)", "Sağlayıcı: simulation (Çevrimdışı)")}
                    </option>
                    <option value="gemini">
                      {tx("Provider: gemini (BYOK / Key)", "Sağlayıcı: gemini (BYOK / Anahtar)")}
                    </option>
                    <option value="openai">
                      {tx("Provider: openai (BYOK)", "Sağlayıcı: openai (BYOK)")}
                    </option>
                    <option value="anthropic">
                      {tx("Provider: anthropic (BYOK)", "Sağlayıcı: anthropic (BYOK)")}
                    </option>
                    <option value="nvidia_nim">
                      {tx("Provider: nvidia_nim (BYOK)", "Sağlayıcı: nvidia_nim (BYOK)")}
                    </option>
                    <option value="openai_compatible">
                      {tx("Provider: openai_compatible (Custom BYOK)", "Sağlayıcı: openai_compatible (Özel BYOK)")}
                    </option>
                  </select>
                </div>

                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                  <input
                    className="input mono"
                    aria-label={tx("Model Name", "Model Adı")}
                    placeholder={tx("Model identifier", "Model kimliği")}
                    value={modelName}
                    onChange={(e) => setModelName(e.target.value)}
                  />
                  <select
                    className="select"
                    value={outputSchema}
                    onChange={(e) =>
                      setOutputSchema(
                        e.target.value as "" | "generic_answer" | "specialist_report"
                      )
                    }
                  >
                    <option value="generic_answer">
                      {tx("Output Schema: generic_answer", "Çıktı Şeması: generic_answer")}
                    </option>
                    <option value="specialist_report">
                      {tx("Output Schema: specialist_report", "Çıktı Şeması: specialist_report")}
                    </option>
                    <option value="">
                      {tx("Output Schema: Free text", "Çıktı Şeması: Serbest metin")}
                    </option>
                  </select>
                </div>

                <input
                  className="input"
                  placeholder={tx("What business area should this assistant handle?", "Bu asistan hangi iş alanından sorumlu olacak?")}
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                />
                <textarea
                  className="input"
                  rows={2}
                  value={systemInstructions}
                  onChange={(e) => setSystemInstructions(e.target.value)}
                  placeholder={tx("Instructions & rules for the assistant", "Asistan için talimatlar ve kurallar")}
                />
                <div>
                  <strong style={{ fontSize: 13 }}>
                    {tx("Authorized Business Tools", "Yetkili İş Araçları")}
                  </strong>
                  <div style={{ display: "flex", flexWrap: "wrap", gap: 10, marginTop: 6 }}>
                    {tools.map((tool) => (
                      <label key={tool.name} style={{ fontSize: 12.5, display: "flex", gap: 6, alignItems: "center" }}>
                        <input
                          type="checkbox"
                          checked={selectedTools.includes(tool.name)}
                          onChange={() => toggleTool(tool.name)}
                        />
                        <span>
                          <code>{tool.name}</code> ({tool.required_permission}
                          {tool.requires_human_approval
                            ? tx(" • Approval Gate", " • Onay Kapısı")
                            : ""}
                          )
                        </span>
                      </label>
                    ))}
                  </div>
                </div>
                <div>
                  <button type="submit" className="btn btn-primary">
                    {tx("Create Agent", "Ajan Oluştur")}
                  </button>
                </div>
              </form>
            </section>
          )}

          {/* Main Human-First 3-Pane / 2-Pane Chat Workspace */}
          <div
            className="agent-workspace-grid"
            style={!showInspector ? { gridTemplateColumns: "270px minmax(0, 1fr)" } : undefined}
          >
            {/* Left Rail: Simplified Assistant Picker + Conversation Memory */}
            <aside className="card" aria-label={tx("Assistant and conversations", "Asistan ve sohbetler")}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
                <strong style={{ fontSize: 14 }}>{tx("My Assistant", "AI Asistanım")}</strong>
                <button
                  type="button"
                  className="btn btn-ghost"
                  style={{ padding: "4px 8px", fontSize: 12 }}
                  onClick={handleStartNewSession}
                >
                  <MessageSquarePlus size={14} />
                  <span>{tx("New Chat", "Yeni Sohbet")}</span>
                </button>
              </div>

              <label style={{ display: "block", fontSize: 12, color: "var(--nx-on-surface-subtle)", marginBottom: 8 }}>
                {tx("Choose Assistant", "Asistan Seçin")}
                <select
                  className="select"
                  style={{ marginTop: 4 }}
                  value={runAgentId}
                  onChange={(e) => setRunAgentId(e.target.value)}
                >
                  <option value="">{tx("Select an agent...", "Bir ajan seçin...")}</option>
                  {agents.map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.name} ({a.provider})
                    </option>
                  ))}
                </select>
              </label>

              {activeAgent && (
                <div
                  style={{
                    padding: 11,
                    borderRadius: "var(--radius-sm)",
                    background: "var(--nx-surface-elevated)",
                    border: "1px solid var(--nx-outline-subtle)",
                    fontSize: 12,
                    marginBottom: 12,
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 6 }}>
                    <strong>{activeAgent.name}</strong>
                    <ModeBadge mode={activeAgent.provider === "simulation" ? "SIMULATION" : "TESTED"} />
                  </div>
                  <div style={{ marginTop: 6, color: "var(--nx-on-surface-muted)" }}>
                    {tx("Provider:", "Sağlayıcı:")} <strong>{activeAgent.provider}</strong>
                  </div>
                  <div className="mono" style={{ fontSize: 11, color: "var(--nx-on-surface-subtle)", marginTop: 2 }}>
                    {activeAgent.model_name}
                  </div>
                  <div style={{ marginTop: 8 }}>
                    <Link
                      to="/settings"
                      style={{ display: "inline-flex", alignItems: "center", gap: 5, fontSize: 11.5 }}
                    >
                      <KeyRound size={12} />
                      <span>{tx("Manage API Keys (BYOK)", "API Anahtarlarını Yönet (BYOK)")}</span>
                    </Link>
                  </div>
                </div>
              )}

              <div style={{ display: "grid", gridTemplateColumns: "1fr 72px", gap: 6, marginBottom: 12 }}>
                <label style={{ fontSize: 11.5, color: "var(--nx-on-surface-subtle)" }}>
                  {tx("Conversation ID", "Sohbet Anahtarı")}
                  <input
                    className="input mono"
                    style={{ marginTop: 4, fontSize: 12 }}
                    value={activeSessionKey}
                    onChange={(e) => setActiveSessionKey(e.target.value)}
                    placeholder="default-session"
                  />
                </label>
                <label style={{ fontSize: 11.5, color: "var(--nx-on-surface-subtle)" }}>
                  {tx("Memory", "Hafıza")}
                  <input
                    className="input mono"
                    type="number"
                    min={1}
                    max={40}
                    style={{ marginTop: 4, fontSize: 12 }}
                    value={memoryWindow}
                    onChange={(e) => setMemoryWindow(Number(e.target.value))}
                  />
                </label>
              </div>

              <div style={{ fontSize: 12, fontWeight: 700, color: "var(--nx-on-surface-subtle)", marginBottom: 8 }}>
                {tx(`Saved Memory Sessions (${sessions.length})`, `Kayıtlı Hafıza Oturumları (${sessions.length})`)}
              </div>

              {sessions.length === 0 ? (
                <div style={{ fontSize: 12, color: "var(--nx-on-surface-subtle)", padding: "6px 0" }}>
                  {tx(
                    "Your conversations will appear here automatically once you send a task.",
                    "Bir görev gönderdiğinizde sohbet geçmişiniz burada otomatik olarak görünür."
                  )}
                </div>
              ) : (
                <div style={{ display: "grid", gap: 6, maxHeight: 280, overflowY: "auto" }}>
                  {sessions.map((sess) => {
                    const isSelected = sess.session_key === activeSessionKey;
                    return (
                      <div
                        key={sess.id}
                        style={{
                          padding: "8px 10px",
                          borderRadius: "var(--radius-sm)",
                          border: isSelected
                            ? "1px solid var(--nx-primary)"
                            : "1px solid var(--nx-outline-subtle)",
                          background: isSelected
                            ? "var(--nx-primary-soft)"
                            : "var(--nx-surface-elevated)",
                          display: "flex",
                          justifyContent: "space-between",
                          alignItems: "center",
                          gap: 6,
                        }}
                      >
                        <button
                          type="button"
                          onClick={() => setActiveSessionKey(sess.session_key)}
                          style={{
                            background: "transparent",
                            border: "none",
                            color: "var(--nx-on-surface)",
                            textAlign: "left",
                            cursor: "pointer",
                            padding: 0,
                            flex: 1,
                          }}
                        >
                          <div className="mono" style={{ fontSize: 12, fontWeight: 600 }}>
                            {sess.session_key}
                          </div>
                          <div style={{ fontSize: 11, color: "var(--nx-on-surface-subtle)" }}>
                            {sess.message_count} {tx("msgs", "mesaj")}
                          </div>
                        </button>
                        {hasPermission("agents:manage") && (
                          <button
                            type="button"
                            className="btn btn-ghost"
                            style={{ padding: 4 }}
                            title={tx("Clear session memory", "Oturum hafızasını temizle")}
                            aria-label={tx(`Clear session ${sess.session_key}`, `${sess.session_key} oturumunu temizle`)}
                            onClick={() => void handleClearSession(sess.session_key)}
                          >
                            <Trash2 size={13} />
                          </button>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
            </aside>

            {/* Primary Center Focus: Conversational Task Workspace */}
            <section className="card" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                <div>
                  <h2 style={{ margin: 0, fontSize: 16 }}>
                    {activeAgent
                      ? `${activeAgent.name}`
                      : tx("AI Assistant Conversation", "AI Asistan Sohbeti")}
                  </h2>
                  <div style={{ fontSize: 12, color: "var(--nx-on-surface-subtle)", marginTop: 2 }}>
                    {activeAgent
                      ? `${activeAgent.provider} · ${activeAgent.model_name}`
                      : tx("Create or select an assistant on the left to begin.", "Başlamak için soldan bir asistan seçin veya oluşturun.")}
                  </div>
                </div>
                <span className="badge badge-neutral mono">
                  {tx("Session", "Oturum")}: {activeSessionKey || tx("stateless", "durumsuz")}
                </span>
              </div>

              <div className="chat-thread" aria-live="polite">
                {activeSession && activeSession.messages.length > 0 ? (
                  activeSession.messages.map((msg) => {
                    const linkedExec = msg.execution_id ? execById[msg.execution_id] : undefined;
                    return (
                      <div
                        key={msg.id}
                        className={`chat-bubble ${msg.role === "user" ? "user" : "assistant"}`}
                      >
                        <div
                          style={{
                            fontSize: 11,
                            fontWeight: 700,
                            textTransform: "uppercase",
                            color: msg.role === "user" ? "var(--nx-primary-bright)" : "var(--nx-live)",
                            marginBottom: 4,
                          }}
                        >
                          {msg.role === "user" ? tx("You", "Siz") : activeAgent?.name ?? tx("Assistant", "Asistan")}
                        </div>
                        <div style={{ whiteSpace: "pre-wrap" }}>
                          {msg.role === "user"
                            ? msg.content
                            : formatAssistantBubbleText(
                                msg.content,
                                linkedExec?.structured_output_json
                              )}
                        </div>
                        {msg.role !== "user" && linkedExec && renderExecutionOutcomeSummary(linkedExec)}
                        {msg.role !== "user" && !linkedExec && msg.execution_id && (
                          <div className="chat-outcome-meta">
                            <button
                              type="button"
                              className="btn btn-ghost"
                              style={{ padding: "2px 6px", fontSize: 11 }}
                              onClick={() => {
                                setActiveExecId(msg.execution_id ?? null);
                                setShowInspector(true);
                              }}
                            >
                              <Wrench size={12} />
                              <span>{tx("Inspect Trace", "İzi İncele")}</span>
                            </button>
                          </div>
                        )}
                      </div>
                    );
                  })
                ) : inspectedExecution && inspectedExecution.agent_id === runAgentId ? (
                  <>
                    <div className="chat-bubble user">
                      <div style={{ fontSize: 11, fontWeight: 700, color: "var(--nx-primary-bright)", marginBottom: 4 }}>
                        {tx("You", "Siz")}
                      </div>
                      <div style={{ whiteSpace: "pre-wrap" }}>{inspectedExecution.input_text}</div>
                    </div>
                    <div className="chat-bubble assistant">
                      <div style={{ fontSize: 11, fontWeight: 700, color: "var(--nx-live)", marginBottom: 4 }}>
                        {activeAgent?.name ?? tx("Assistant", "Asistan")}
                      </div>
                      <div style={{ whiteSpace: "pre-wrap" }}>
                        {inspectedExecution.output_text
                          ? formatAssistantBubbleText(
                              inspectedExecution.output_text,
                              inspectedExecution.structured_output_json
                            )
                          : inspectedExecution.error_message ||
                            tx("No text response returned.", "Metin yanıtı dönmedi.")}
                      </div>
                      {renderExecutionOutcomeSummary(inspectedExecution)}
                    </div>
                  </>
                ) : (
                  <div style={{ padding: "28px 14px", textAlign: "center" }}>
                    <Sparkles size={26} style={{ color: "var(--nx-primary-bright)", marginBottom: 8 }} />
                    <h3 style={{ margin: "0 0 6px" }}>
                      {tx("What task can your AI assistant handle for you?", "AI asistanınız sizin için hangi görevi yapsın?")}
                    </h3>
                    <p style={{ margin: "0 auto 14px", maxWidth: 500, fontSize: 13, color: "var(--nx-on-surface-muted)" }}>
                      {tx(
                        "Ask about customers, tasks, or company policies. Sensitive writes pause safely for your approval.",
                        "Müşteriler, görevler veya şirket politikaları hakkında sorun. Hassas işlemler onayınız için güvenle duraklatılır."
                      )}
                    </p>
                    <div className="starter-chips" style={{ justifyContent: "center" }}>
                      {starterTasks.map((promptText) => (
                        <button
                          key={promptText}
                          type="button"
                          className="starter-chip"
                          onClick={() => setRunInput(promptText)}
                        >
                          {promptText}
                        </button>
                      ))}
                    </div>
                  </div>
                )}

                {livePhase && (
                  <div className="chat-bubble assistant">
                    <strong style={{ color: "var(--nx-primary-bright)" }}>
                      {tx("Working...", "Çalışılıyor...")}
                    </strong>{" "}
                    <span>{livePhase}</span>
                  </div>
                )}
              </div>

              {hasPermission("agents:run") && (
                <form onSubmit={(e) => void handleRunAgent(e)} style={{ display: "grid", gap: 8 }}>
                  <textarea
                    className="input"
                    rows={3}
                    placeholder={tx(
                      "Describe your task in plain language (e.g. Find active logistics companies in CRM and summarize)...",
                      "Görevinizi doğal dille yazın (örn. CRM'deki aktif lojistik şirketlerini bul ve özetle)..."
                    )}
                    value={runInput}
                    onChange={(e) => setRunInput(e.target.value)}
                    required
                  />
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                    <span style={{ fontSize: 12, color: "var(--nx-on-surface-subtle)" }}>
                      {tx(
                        "Results show exact tools called, sources, and any human approvals required.",
                        "Sonuçlar çağrılan araçları, kaynakları ve varsa gerekli insan onaylarını açıkça gösterir."
                      )}
                    </span>
                    <button
                      type="submit"
                      className="btn btn-primary"
                      disabled={running || !runAgentId}
                    >
                      <Send size={14} />
                      <span>
                        {running
                          ? tx("Working...", "Çalıştırılıyor...")
                          : tx("Send Task", "Görevi Gönder")}
                      </span>
                    </button>
                  </div>
                </form>
              )}
            </section>

            {/* Right Expandable Technical Trace Drawer (Preserved for Power Users & Test Compatibility) */}
            {showInspector && (
              <aside className="card" aria-label="Live Execution Inspector">
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                  <h2 style={{ margin: 0, fontSize: 15 }}>
                    {tx("Live Execution & Tool-Call Inspector", "Canlı Çalıştırma ve Araç Çağrısı İnceleyici")}
                  </h2>
                  {livePhase ? (
                    <span className="badge badge-sandbox">RUNNING</span>
                  ) : inspectedExecution ? (
                    <span
                      className={`badge ${
                        inspectedExecution.status === "COMPLETED"
                          ? "badge-live"
                          : inspectedExecution.status.includes("BLOCKED")
                            ? "badge-sim"
                            : "badge-failed"
                      }`}
                    >
                      {toOutcomeBadge(inspectedExecution.status)} ({inspectedExecution.status})
                    </span>
                  ) : null}
                </div>

                {!livePhase && !inspectedExecution && (
                  <p style={{ fontSize: 12.5, color: "var(--nx-on-surface-subtle)", marginTop: 10 }}>
                    {tx(
                      "Send a task in the chat to inspect tool calls, token usage, and security guardrails here.",
                      "Araç çağrılarını, token kullanımını ve güvenlik kapılarını görmek için sohbette bir görev gönderin."
                    )}
                  </p>
                )}

                {!livePhase && inspectedExecution && (
                  <div style={{ marginTop: 10, display: "grid", gap: 8, fontSize: 12.5 }}>
                    <div>
                      <strong>{tx("Execution ID:", "Çalıştırma ID:")}</strong>{" "}
                      <code>{inspectedExecution.id}</code>
                    </div>
                    <div>
                      <strong>{tx("Provider / Model:", "Sağlayıcı / Model:")}</strong>{" "}
                      {inspectedExecution.provider} / <code>{inspectedExecution.model_name}</code> (
                      {inspectedExecution.execution_mode})
                    </div>
                    <div className="mono" style={{ fontSize: 11.5, color: "var(--nx-on-surface-muted)" }}>
                      {tx("Rounds", "Tur")}: {inspectedExecution.rounds_used} ·{" "}
                      {tx("Tools", "Araç")}: {inspectedExecution.tool_calls_used} ·{" "}
                      {tx("Tokens", "Token")}: {inspectedExecution.input_tokens ?? "N/A"}/
                      {inspectedExecution.output_tokens ?? "N/A"} · {inspectedExecution.duration_ms}ms
                    </div>
                    <div style={{ fontSize: 12, color: "var(--nx-on-surface-muted)" }}>
                      {inspectedExecution.tool_calls_used === 0
                        ? tx("Tool activity: No external tools were called.", "Araç etkinliği: Harici araç çağrılmadı.")
                        : tx(
                            `Tool activity: ${inspectedExecution.tool_calls_used} tool call(s) executed.`,
                            `Araç etkinliği: ${inspectedExecution.tool_calls_used} araç çağrısı yapıldı.`
                          )}
                    </div>
                    {inspectedExecution.error_message && (
                      <div style={{ color: "var(--nx-critical)" }}>
                        <strong>{tx("Error / Gate Detail:", "Hata / Kapı Detayı:")}</strong>{" "}
                        {inspectedExecution.error_message}
                      </div>
                    )}
                    {inspectedExecution.steps.length > 0 && (
                      <div className="table-wrap" style={{ maxHeight: 280 }}>
                        <table>
                          <thead>
                            <tr>
                              <th>#</th>
                              <th>{tx("Type", "Tür")}</th>
                              <th>{tx("Tool", "Araç")}</th>
                              <th>{t("common.status")}</th>
                            </tr>
                          </thead>
                          <tbody>
                            {inspectedExecution.steps.map((s) => {
                              const plannedNames = Array.isArray(s.output_summary_json?.planned_tools)
                                ? (s.output_summary_json.planned_tools as string[])
                                : [];
                              return (
                                <tr key={s.id}>
                                  <td className="mono">#{s.step_index}</td>
                                  <td className="mono">{s.step_type}</td>
                                  <td className="mono">
                                    {s.tool_name
                                      ? s.tool_name
                                      : plannedNames.length > 0
                                        ? plannedNames.join(", ")
                                        : "—"}
                                  </td>
                                  <td>
                                    <strong>{s.status}</strong>
                                  </td>
                                </tr>
                              );
                            })}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </div>
                )}
              </aside>
            )}
          </div>

          {/* Collapsible Advanced Multi-Agent Coordination (tucked cleanly so SMB users stay focused) */}
          {hasPermission("agents:run") && (
            <section className="card">
              <button
                type="button"
                className="btn btn-ghost"
                style={{ width: "100%", justifyContent: "space-between", padding: "2px 4px" }}
                aria-expanded={showMultiAgent}
                onClick={() => setShowMultiAgent((prev) => !prev)}
              >
                <strong style={{ fontSize: 15 }}>
                  {tx("Advanced: Multi-Agent Team Coordination", "Gelişmiş: Çoklu Ajan Ekip Koordinasyonu")}
                </strong>
                {showMultiAgent ? <ChevronDown size={16} /> : <ChevronRight size={16} />}
              </button>

              {showMultiAgent && (
                <div style={{ marginTop: 12 }}>
                  <p style={{ fontSize: 13, color: "var(--nx-on-surface-muted)", marginTop: 0 }}>
                    {tx(
                      "Select 1 COORDINATOR and up to 3 SPECIALIST agents. Destructive or external messaging actions automatically pause for human approval.",
                      "1 KOORDİNATÖR ve en fazla 3 UZMAN ajan seçin. Yıkıcı veya harici iletişim işlemleri insan onayı için otomatik olarak duraklatılır."
                    )}
                  </p>
                  <form onSubmit={(e) => void handleRunMultiAgent(e)} style={{ display: "grid", gap: 10 }}>
                    <div style={{ display: "grid", gridTemplateColumns: "2fr 1fr", gap: 8 }}>
                      <select
                        className="select"
                        value={coordId}
                        onChange={(e) => setCoordId(e.target.value)}
                      >
                        <option value="">
                          {tx("Select COORDINATOR agent...", "KOORDİNATÖR ajan seçin...")}
                        </option>
                        {coordinators.map((c) => (
                          <option key={c.id} value={c.id}>
                            {c.name} ({c.provider})
                          </option>
                        ))}
                      </select>
                      <input
                        className="input"
                        type="number"
                        min={1}
                        max={3}
                        value={maxDelegations}
                        onChange={(e) => setMaxDelegations(Number(e.target.value))}
                        title={tx("Max specialist delegations", "Maksimum uzman delegasyonu")}
                      />
                    </div>
                    <div style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
                      {specialists.length === 0 ? (
                        <span style={{ fontSize: 13, color: "var(--nx-on-surface-subtle)" }}>
                          {tx(
                            "Create at least one SPECIALIST agent above to delegate subtasks.",
                            "Alt görev delege etmek için yukarıdan en az bir UZMAN ajan oluşturun."
                          )}
                        </span>
                      ) : (
                        specialists.map((s) => (
                          <label key={s.id} style={{ fontSize: 13, display: "flex", gap: 6 }}>
                            <input
                              type="checkbox"
                              checked={specIds.includes(s.id)}
                              onChange={() => toggleSpecialist(s.id)}
                            />
                            <span>{s.name}</span>
                          </label>
                        ))
                      )}
                    </div>
                    <textarea
                      className="input"
                      rows={2}
                      placeholder={tx(
                        "Task for multi-agent coordination...",
                        "Çoklu ajan koordinasyon görevi..."
                      )}
                      value={multiTask}
                      onChange={(e) => setMultiTask(e.target.value)}
                    />
                    <div>
                      <button
                        type="submit"
                        className="btn btn-primary"
                        disabled={running || !coordId || specIds.length === 0}
                      >
                        {tx("Run Multi-Agent Team", "Çoklu Ajan Ekibini Çalıştır")}
                      </button>
                    </div>
                  </form>

                  {multiRuns.length > 0 && (
                    <div style={{ display: "grid", gap: 8, marginTop: 14 }}>
                      {multiRuns.map((mr) => (
                        <div
                          key={mr.id}
                          style={{
                            padding: 10,
                            border: "1px solid var(--nx-outline-subtle)",
                            borderRadius: "var(--radius-sm)",
                            background: "var(--nx-surface-elevated)",
                            fontSize: 13,
                          }}
                        >
                          <strong>
                            {mr.status} ({mr.execution_mode}) · {mr.delegations_used}/{mr.max_delegations}
                          </strong>
                          <div>{mr.task_input}</div>
                          <div style={{ color: "var(--nx-on-surface-muted)" }}>
                            {mr.final_result_json.result}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </section>
          )}
        </div>
      )}
    </>
  );
}
