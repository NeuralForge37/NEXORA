import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Bot,
  Bell,
  Code2,
  Database,
  GitBranch,
  Globe,
  GripVertical,
  Play,
  Plus,
  RotateCcw,
  ShieldCheck,
  Trash2,
  Wrench,
} from "lucide-react";
import { Link } from "react-router-dom";
import { useAuth } from "../../app/AuthContext";
import { apiRequest, ApiError } from "../../shared/api/client";
import {
  EmptyState,
  ErrorBanner,
  LoadingState,
  ModeBadge,
  SuccessBanner,
} from "../../shared/components/StatusWidgets";
import { useLocale } from "../../shared/i18n/LocaleContext";
import type {
  AutomationWorkflow,
  BusinessWorkflowTemplateItem,
  ExecutionMode,
  WorkflowActionMeta,
  WorkflowApproval,
  WorkflowRun,
} from "../../shared/types/api";

interface VisualWorkflowNode {
  step_id: string;
  action_type: string;
  name: string;
  config: Record<string, unknown>;
  next_step_id?: string;
  on_true_step_id?: string;
  on_false_step_id?: string;
  x: number;
  y: number;
}

interface PaletteTemplate {
  action_type: string;
  labelEn: string;
  labelTr: string;
  category: "CRM" | "AI" | "LOGIC" | "OPS" | "NOTIFY";
  defaultConfig: Record<string, unknown>;
}

const NODE_PALETTE: PaletteTemplate[] = [
  {
    action_type: "crm_lookup_companies",
    labelEn: "CRM: Lookup Companies",
    labelTr: "CRM: Şirketleri Ara",
    category: "CRM",
    defaultConfig: { limit: 5 },
  },
  {
    action_type: "crm_create_company",
    labelEn: "CRM: Create Company",
    labelTr: "CRM: Şirket Oluştur",
    category: "CRM",
    defaultConfig: { name: "New Customer Co", industry: "Services" },
  },
  {
    action_type: "ai_agent_run",
    labelEn: "AI Agent Step",
    labelTr: "AI Ajan Adımı",
    category: "AI",
    defaultConfig: { agent_id: "", input_text: "Summarize incoming request" },
  },
  {
    action_type: "rag_retrieve_knowledge",
    labelEn: "Knowledge Base Search (RAG)",
    labelTr: "Bilgi Tabanı Arama (RAG)",
    category: "AI",
    defaultConfig: { query: "refund policy", top_k: 3 },
  },
  {
    action_type: "condition_branch",
    labelEn: "Condition / Branch (If-Else)",
    labelTr: "Koşul / Dallanma (Eğer)",
    category: "LOGIC",
    defaultConfig: { condition: { op: "gt", field: "steps.lookup_crm.count", value: 0 } },
  },
  {
    action_type: "ops_create_task",
    labelEn: "Operations: Create Task",
    labelTr: "Operasyon: Görev Oluştur",
    category: "OPS",
    defaultConfig: { title: "Follow up with customer", priority: "MEDIUM" },
  },
  {
    action_type: "human_approval_gate",
    labelEn: "Human Approval Gate",
    labelTr: "İnsan Onayı Kapısı",
    category: "LOGIC",
    defaultConfig: { summary: "Approve sensitive step before continuing" },
  },
  {
    action_type: "http_connector_request",
    labelEn: "API / Telegram / Webhook Call",
    labelTr: "API / Telegram / Webhook Çağrısı",
    category: "NOTIFY",
    defaultConfig: { connector_slug: "", method: "POST", path: "/notify" },
  },
  {
    action_type: "emit_notification_event",
    labelEn: "Send Internal Alert / Notice",
    labelTr: "Dahili Bildirim / Uyarı Gönder",
    category: "NOTIFY",
    defaultConfig: { message: "Workflow step completed." },
  },
  {
    action_type: "filter_items",
    labelEn: "Logic: Filter Items",
    labelTr: "Mantık: Öğeleri Filtrele",
    category: "LOGIC",
    defaultConfig: { items: [], field: "status", operator: "eq", value: "ACTIVE" },
  },
  {
    action_type: "merge_outputs",
    labelEn: "Logic: Merge Step Outputs",
    labelTr: "Mantık: Adım Çıktılarını Birleştir",
    category: "LOGIC",
    defaultConfig: { sources: [] },
  },
  {
    action_type: "telegram_send_message",
    labelEn: "Telegram: Send Bot Message",
    labelTr: "Telegram: Bot Mesajı Gönder",
    category: "NOTIFY",
    defaultConfig: { connection_id: "", chat_id: "", text: "Operation update from NEXORA" },
  },
  {
    action_type: "gmail_create_draft",
    labelEn: "Gmail: Create Approval Draft",
    labelTr: "Gmail: Onaylı Taslak Oluştur",
    category: "NOTIFY",
    defaultConfig: { connection_id: "", to_email: "", subject: "Follow-up", body_text: "" },
  },
  {
    action_type: "whatsapp_send_message",
    labelEn: "WhatsApp: Queue / Send Reply",
    labelTr: "WhatsApp: Yanıt Kuyruğa Al / Gönder",
    category: "NOTIFY",
    defaultConfig: { account_id: "", recipient_phone: "", body_text: "" },
  },
];

const INITIAL_NODES: VisualWorkflowNode[] = [
  {
    step_id: "lookup_crm",
    action_type: "crm_lookup_companies",
    name: "Lookup CRM Companies",
    config: { limit: 5 },
    next_step_id: "check_found",
    x: 245,
    y: 44,
  },
  {
    step_id: "check_found",
    action_type: "condition_branch",
    name: "Branch on CRM Count",
    config: { condition: { op: "gt", field: "steps.lookup_crm.count", value: 0 } },
    on_true_step_id: "create_followup",
    on_false_step_id: "notify_empty",
    x: 500,
    y: 44,
  },
  {
    step_id: "create_followup",
    action_type: "ops_create_task",
    name: "Create Account Review Task",
    config: { title: "Review active CRM accounts", priority: "MEDIUM" },
    x: 280,
    y: 220,
  },
  {
    step_id: "notify_empty",
    action_type: "emit_notification_event",
    name: "Record Empty Result",
    config: { message: "No CRM companies matched workflow criteria." },
    x: 535,
    y: 220,
  },
];

function serializeVisualNodes(nodes: VisualWorkflowNode[]): Array<Record<string, unknown>> {
  return nodes.map((n) => {
    const step: Record<string, unknown> = {
      step_id: n.step_id,
      action_type: n.action_type,
      name: n.name,
      config: n.config,
    };
    if (n.action_type === "condition_branch") {
      if (n.on_true_step_id) step.on_true_step_id = n.on_true_step_id;
      if (n.on_false_step_id) step.on_false_step_id = n.on_false_step_id;
    } else if (n.next_step_id) {
      step.next_step_id = n.next_step_id;
    }
    return step;
  });
}

function getActionIcon(actionType: string) {
  if (actionType.startsWith("crm")) return <Database size={14} />;
  if (actionType.startsWith("ai_") || actionType.startsWith("rag")) return <Bot size={14} />;
  if (actionType === "condition_branch") return <GitBranch size={14} />;
  if (actionType === "human_approval_gate") return <ShieldCheck size={14} />;
  if (actionType === "http_connector_request") return <Globe size={14} />;
  if (actionType === "emit_notification_event") return <Bell size={14} />;
  return <Wrench size={14} />;
}

const TEMPLATE_CATEGORY_TR: Record<string, string> = {
  "Customer Support": "Müşteri Desteği",
  "Sales & CRM": "Satış ve CRM",
  "Email Ops": "E-posta Operasyonları",
  Operations: "Operasyonlar",
  "Finance & Docs": "Finans ve Evrak",
  "Logistics & Support": "Lojistik ve Destek",
  "Executive Reporting": "Yönetici Raporlaması",
  "Governance & Security": "Yönetişim ve Güvenlik",
};

export function WorkflowsPage() {
  const { activeWorkspace, hasPermission } = useAuth();
  const { t, tx } = useLocale();
  const [workflows, setWorkflows] = useState<AutomationWorkflow[]>([]);
  const [templates, setTemplates] = useState<BusinessWorkflowTemplateItem[]>([]);
  const [actions, setActions] = useState<WorkflowActionMeta[]>([]);
  const [runs, setRuns] = useState<WorkflowRun[]>([]);
  const [approvals, setApprovals] = useState<WorkflowApproval[]>([]);
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);
  const [replayingId, setReplayingId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Visual Workflow Studio state
  const [name, setName] = useState("");
  const [slug, setSlug] = useState("");
  const [envMode, setEnvMode] = useState<ExecutionMode>("SIMULATION");
  const [triggerType, setTriggerType] = useState("MANUAL");
  const [nodes, setNodes] = useState<VisualWorkflowNode[]>(INITIAL_NODES);
  const [selectedNodeId, setSelectedNodeId] = useState<string>(INITIAL_NODES[0].step_id);
  const [configDraft, setConfigDraft] = useState<string>(
    JSON.stringify(INITIAL_NODES[0].config, null, 2)
  );
  const [configJsonError, setConfigJsonError] = useState<string | null>(null);
  const [showRawJson, setShowRawJson] = useState(false);

  // Dragging state
  const dragRef = useRef<{ stepId: string; offsetX: number; offsetY: number } | null>(null);
  const stageRef = useRef<HTMLDivElement | null>(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [wfRes, actRes, runRes, apprRes, tplRes] = await Promise.all([
        apiRequest<AutomationWorkflow[]>("/workflows"),
        apiRequest<WorkflowActionMeta[]>("/workflows/actions/catalog"),
        apiRequest<WorkflowRun[]>("/workflows/runs?limit=20"),
        apiRequest<WorkflowApproval[]>("/workflows/approvals"),
        apiRequest<BusinessWorkflowTemplateItem[]>("/workflows/templates").catch(() => null),
      ]);
      setWorkflows(wfRes.data);
      setActions(actRes.data);
      setRuns(runRes.data);
      setApprovals(apprRes.data);
      if (Array.isArray(tplRes?.data)) {
        setTemplates(tplRes.data);
      }
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : tx("Failed to load Workflow Automation Center.", "İş Akışı Otomasyon Merkezi yüklenemedi.")
      );
    } finally {
      setLoading(false);
    }
  }, [tx]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const selectedRun = runs.find((r) => r.id === selectedRunId) ?? runs[0] ?? null;

  // Map step statuses from active run onto canvas nodes (if matching step_id) or show run steps
  const runStepStatusById = useMemo(() => {
    const map: Record<string, string> = {};
    if (selectedRun) {
      for (const s of selectedRun.steps) {
        map[s.step_id] = s.status;
      }
    }
    return map;
  }, [selectedRun]);

  // If inspecting a run whose step_ids aren't in current draft canvas, expose them neatly
  const runPreviewNodes: VisualWorkflowNode[] = useMemo(() => {
    if (!selectedRun || selectedRun.steps.length === 0) return nodes;
    const draftIds = new Set(nodes.map((n) => n.step_id));
    const allInDraft = selectedRun.steps.every((s) => draftIds.has(s.step_id));
    if (allInDraft) return nodes;
    return selectedRun.steps.map((s, idx) => ({
      step_id: s.step_id,
      action_type: s.action_type,
      name: s.step_id,
      config: {},
      next_step_id: selectedRun.steps[idx + 1]?.step_id,
      x: 245 + (idx % 3) * 245,
      y: 44 + Math.floor(idx / 3) * 160,
    }));
  }, [nodes, selectedRun]);

  const activeCanvasNodes = selectedRunId ? runPreviewNodes : nodes;
  const selectedNode = nodes.find((n) => n.step_id === selectedNodeId) ?? nodes[0] ?? null;

  function handleAddNode(tpl: PaletteTemplate) {
    setSelectedRunId(null);
    const nextIdx = nodes.length + 1;
    const stepId = `${tpl.action_type.split("_")[0]}_step_${nextIdx}`;
    const newNode: VisualWorkflowNode = {
      step_id: stepId,
      action_type: tpl.action_type,
      name: tx(tpl.labelEn, tpl.labelTr),
      config: { ...tpl.defaultConfig },
      x: 245 + ((nodes.length) % 3) * 240,
      y: 44 + Math.floor(nodes.length / 3) * 165,
    };
    setNodes((prev) => {
      const updated = [...prev];
      if (updated.length > 0 && !updated[updated.length - 1].next_step_id && updated[updated.length - 1].action_type !== "condition_branch") {
        updated[updated.length - 1] = { ...updated[updated.length - 1], next_step_id: stepId };
      }
      updated.push(newNode);
      return updated;
    });
    setSelectedNodeId(stepId);
  }

  function handleUpdateNode(stepId: string, patch: Partial<VisualWorkflowNode>) {
    setNodes((prev) => prev.map((n) => (n.step_id === stepId ? { ...n, ...patch } : n)));
  }

  function handleDeleteNode(stepId: string) {
    setNodes((prev) =>
      prev
        .filter((n) => n.step_id !== stepId)
        .map((n) => ({
          ...n,
          next_step_id: n.next_step_id === stepId ? undefined : n.next_step_id,
          on_true_step_id: n.on_true_step_id === stepId ? undefined : n.on_true_step_id,
          on_false_step_id: n.on_false_step_id === stepId ? undefined : n.on_false_step_id,
        }))
    );
  }

  function handleNodePointerDown(e: React.PointerEvent, node: VisualWorkflowNode) {
    if (selectedRunId) return; // Lock drag when inspecting historical run
    const stageRect = stageRef.current?.getBoundingClientRect();
    if (!stageRect) return;
    dragRef.current = {
      stepId: node.step_id,
      offsetX: e.clientX - stageRect.left - node.x,
      offsetY: e.clientY - stageRect.top - node.y,
    };
    setSelectedNodeId(node.step_id);
  }

  function handleStagePointerMove(e: React.PointerEvent) {
    if (!dragRef.current || !stageRef.current) return;
    const stageRect = stageRef.current.getBoundingClientRect();
    const nx = Math.max(12, Math.round(e.clientX - stageRect.left - dragRef.current.offsetX));
    const ny = Math.max(12, Math.round(e.clientY - stageRect.top - dragRef.current.offsetY));
    const movingId = dragRef.current.stepId;
    setNodes((prev) => prev.map((n) => (n.step_id === movingId ? { ...n, x: nx, y: ny } : n)));
  }

  function handleStagePointerUp() {
    dragRef.current = null;
  }

  // Compute SVG connector edges
  const edges = useMemo(() => {
    const out: Array<{
      id: string;
      x1: number;
      y1: number;
      x2: number;
      y2: number;
      color: string;
      label?: string;
    }> = [];
    const byId = Object.fromEntries(activeCanvasNodes.map((n) => [n.step_id, n]));
    // Trigger (20, 44, w=185, h=86) -> First node
    if (activeCanvasNodes.length > 0) {
      const first = activeCanvasNodes[0];
      out.push({
        id: `trigger->${first.step_id}`,
        x1: 205,
        y1: 86,
        x2: first.x,
        y2: first.y + 42,
        color: "var(--nx-primary-bright)",
      });
    }
    for (const node of activeCanvasNodes) {
      if (node.action_type === "condition_branch") {
        if (node.on_true_step_id && byId[node.on_true_step_id]) {
          const target = byId[node.on_true_step_id];
          out.push({
            id: `${node.step_id}->true->${target.step_id}`,
            x1: node.x + 105,
            y1: node.y + 84,
            x2: target.x + 105,
            y2: target.y,
            color: "var(--nx-live)",
            label: "TRUE",
          });
        }
        if (node.on_false_step_id && byId[node.on_false_step_id]) {
          const target = byId[node.on_false_step_id];
          out.push({
            id: `${node.step_id}->false->${target.step_id}`,
            x1: node.x + 150,
            y1: node.y + 84,
            x2: target.x + 105,
            y2: target.y,
            color: "var(--nx-simulation)",
            label: "FALSE",
          });
        }
      } else if (node.next_step_id && byId[node.next_step_id]) {
        const target = byId[node.next_step_id];
        out.push({
          id: `${node.step_id}->${target.step_id}`,
          x1: node.x + 210,
          y1: node.y + 42,
          x2: target.x,
          y2: target.y + 42,
          color: "var(--nx-primary-bright)",
        });
      }
    }
    return out;
  }, [activeCanvasNodes]);

  useEffect(() => {
    if (selectedNode) {
      setConfigDraft(JSON.stringify(selectedNode.config, null, 2));
      setConfigJsonError(null);
    }
  }, [selectedNode?.step_id]); // eslint-disable-line react-hooks/exhaustive-deps

  function handleMoveNode(stepId: string, direction: -1 | 1) {
    setNodes((prev) => {
      const idx = prev.findIndex((n) => n.step_id === stepId);
      const targetIdx = idx + direction;
      if (idx < 0 || targetIdx < 0 || targetIdx >= prev.length) return prev;
      const copy = [...prev];
      const [moved] = copy.splice(idx, 1);
      copy.splice(targetIdx, 0, moved);
      return copy.map((n, i) => ({
        ...n,
        x: 36 + i * 250,
        y: 64 + (i % 2) * 56,
        next_step_id:
          n.action_type === "condition_branch"
            ? n.next_step_id
            : copy[i + 1]
            ? copy[i + 1].step_id
            : undefined,
      }));
    });
  }

  async function handleCreateWorkflow(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setNotice(null);
    const derivedSlug =
      slug.trim() ||
      name
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, "-")
        .replace(/^-|-$/g, "") ||
      `flow-${Date.now()}`;
    try {
      const res = await apiRequest<AutomationWorkflow>("/workflows", {
        method: "POST",
        body: JSON.stringify({
          name,
          slug: derivedSlug,
          workspace_id: activeWorkspace?.id ?? null,
          environment_mode: envMode,
          trigger_config: { trigger_type: triggerType },
          steps: serializeVisualNodes(nodes),
        }),
      });
      setNotice(
        tx(
          `Saved visual workflow "${res.data.name}" (v1 DRAFT). Click Publish to run a test.`,
          `"${res.data.name}" görsel iş akışı kaydedildi (v1 TASLAK). Test çalıştırmak için Yayınla'ya tıklayın.`
        )
      );
      setName("");
      setSlug("");
      await loadAll();
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : tx("Workflow validation failed. Check required node fields.", "İş akışı doğrulaması başarısız. Zorunlu düğüm alanlarını kontrol edin.")
      );
    }
  }

  async function handlePublish(wf: AutomationWorkflow) {
    setError(null);
    try {
      await apiRequest(`/workflows/${wf.id}/versions/${wf.latest_version}/publish`, {
        method: "POST",
      });
      setNotice(
        tx(
          `Published "${wf.name}" v${wf.latest_version}. Ready to test run.`,
          `"${wf.name}" v${wf.latest_version} yayınlandı. Test çalıştırmasına hazır.`
        )
      );
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : tx("Publish failed.", "Yayınlama başarısız."));
    }
  }

  async function handleDisable(wf: AutomationWorkflow) {
    setError(null);
    try {
      await apiRequest(`/workflows/${wf.id}/disable`, { method: "POST" });
      setNotice(tx(`Disabled workflow "${wf.name}".`, `"${wf.name}" iş akışı devre dışı bırakıldı.`));
      await loadAll();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : tx("Disable failed.", "Devre dışı bırakma başarısız."));
    }
  }

  async function handleExecute(wf: AutomationWorkflow) {
    setError(null);
    try {
      const res = await apiRequest<WorkflowRun>(`/workflows/${wf.id}/execute`, {
        method: "POST",
        body: JSON.stringify({
          workspace_id: activeWorkspace?.id ?? null,
          input_payload: { source: "visual_studio_test" },
        }),
      });
      setSelectedRunId(res.data.id);
      setNotice(
        tx(
          `Test run finished: ${res.data.status} (${res.data.steps.length} step(s)). Step statuses are highlighted on the canvas.`,
          `Test çalıştırması tamamlandı: ${res.data.status} (${res.data.steps.length} adım). Adım durumları tuvalde vurgulanmıştır.`
        )
      );
      await loadAll();
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : tx("Workflow execution failed.", "İş akışı çalıştırması başarısız.")
      );
    }
  }

  async function handleReplayRun(runId: string) {
    setReplayingId(runId);
    setError(null);
    setNotice(null);
    try {
      const res = await apiRequest<WorkflowRun>(`/workflows/runs/${runId}/replay`, {
        method: "POST",
        body: JSON.stringify({ mode: "from_failed_step" }),
      });
      setSelectedRunId(res.data.id);
      setNotice(
        tx(
          `Replayed from failed step without repeating prior side effects → ${res.data.status}.`,
          `Önceki yan etkiler tekrarlanmadan başarısız adımdan yeniden oynatıldı → ${res.data.status}.`
        )
      );
      await loadAll();
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : tx("Failed to replay workflow run.", "İş akışı yeniden oynatılamadı.")
      );
    } finally {
      setReplayingId(null);
    }
  }

  async function handleDecideApproval(approvalId: string, decision: "APPROVE" | "REJECT") {
    setError(null);
    try {
      await apiRequest(`/workflows/approvals/${approvalId}/decide`, {
        method: "POST",
        body: JSON.stringify({ decision, reason: `${decision} via Visual Workflow Studio` }),
      });
      setNotice(
        decision === "APPROVE"
          ? tx("Workflow approval approved.", "İş akışı onayı kabul edildi.")
          : tx("Workflow approval rejected.", "İş akışı onayı reddedildi.")
      );
      await loadAll();
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : tx("Approval decision failed.", "Onay kararı kaydedilemedi.")
      );
    }
  }

  function nodeStatusClass(status?: string): string {
    const up = (status ?? "").toUpperCase();
    if (up === "COMPLETED" || up === "REUSED_PRIOR_OUTPUT") return "status-completed";
    if (up === "FAILED") return "status-failed";
    if (up.includes("BLOCKED") || up.includes("APPROVAL")) return "status-blocked";
    return "";
  }

  function handleLoadTemplate(tpl: BusinessWorkflowTemplateItem) {
    setName(tx(tpl.title_en, tpl.title_tr));
    setSlug(`${tpl.slug}-${Math.floor(Math.random() * 900 + 100)}`);
    setTriggerType(tpl.trigger_type || "MANUAL");
    const mappedNodes: VisualWorkflowNode[] = tpl.steps.map((raw, idx) => {
      const stepId = String(raw.step_id || `step_${idx + 1}`);
      const actionType = String(raw.action_type || "emit_notification_event");
      const nextStep = tpl.steps[idx + 1];
      return {
        step_id: stepId,
        action_type: actionType,
        name: stepId.replace(/_/g, " "),
        config: (raw.config as Record<string, unknown>) || {},
        next_step_id: nextStep ? String(nextStep.step_id) : undefined,
        x: 36 + idx * 250,
        y: 64 + (idx % 2) * 56,
      };
    });
    if (mappedNodes.length > 0) {
      setNodes(mappedNodes);
      setSelectedNodeId(mappedNodes[0].step_id);
    }
    setNotice(
      tx(
        `Loaded business template "${tpl.title_en}" (${mappedNodes.length} real backend step(s)) into Visual Builder.`,
        `"${tpl.title_tr}" işletme şablonu (${mappedNodes.length} gerçek backend adımı) Görsel Editöre yüklendi.`
      )
    );
  }

  return (
    <>
      <div className="page-header">
        <div>
          <h1>{t("page.workflows.title")}</h1>
          <p className="page-subtitle">
            {tx(
              "Design automations visually: choose a trigger, add & drag nodes, connect conditional branches, test run, and replay failed steps.",
              "Otomasyonlarınızı görsel olarak tasarlayın: tetikleyici seçin, düğüm ekleyip sürükleyin, koşullu dallanma bağlayın, test edin ve başarısız adımdan yeniden oynatın."
            )}
          </p>
        </div>
        <div className="topbar-controls">
          <ModeBadge mode="TESTED" />
          <button type="button" className="btn" onClick={() => setShowRawJson((p) => !p)}>
            <Code2 size={14} />
            <span>{showRawJson ? tx("Hide JSON", "JSON'u Gizle") : tx("View Step JSON", "Adım JSON'unu Gör")}</span>
          </button>
        </div>
      </div>

      <ErrorBanner error={error} onDismiss={() => setError(null)} />
      <SuccessBanner message={notice} />

      {loading ? (
        <LoadingState
          label={tx("Loading Visual Workflow Studio...", "Görsel İş Akışı Stüdyosu yükleniyor...")}
        />
      ) : (
        <div style={{ display: "grid", gap: 16 }}>
          {/* Phase 2: 10 Ready-to-Use Business Solution Templates with Honest Channel Setup Wizard */}
          {templates.length > 0 && (
            <section className="card">
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap", marginBottom: 10 }}>
                <div>
                  <h2 style={{ margin: 0, fontSize: 16 }}>
                    {tx(
                      `Ready-to-Use Business Solution Templates (${templates.length})`,
                      `İşletme İçin Hazır Çözüm Şablonları (${templates.length})`
                    )}
                  </h2>
                  <p style={{ margin: "3px 0 0", fontSize: 12, color: "var(--text-secondary)" }}>
                    {tx(
                      "Backed by real NEXORA workflow actions. Templates requiring unconnected channels guide you through setup first.",
                      "Gerçek NEXORA iş akışı eylemleriyle desteklenir. Eksik kanalı olan şablonlar önce kurulum sihirbazına yönlendirir."
                    )}
                  </p>
                </div>
              </div>
              <div
                style={{
                  display: "grid",
                  gridTemplateColumns: "repeat(auto-fill, minmax(min(100%, 250px), 1fr))",
                  gap: 10,
                }}
              >
                {templates.map((tpl) => (
                  <div
                    key={tpl.id}
                    style={{
                      padding: 12,
                      borderRadius: 10,
                      border: "1px solid var(--border)",
                      background: "var(--bg-subtle)",
                      display: "flex",
                      flexDirection: "column",
                      gap: 6,
                      justifyContent: "space-between",
                      minWidth: 0,
                    }}
                  >
                    <div>
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
                        <span className="badge badge-neutral" style={{ fontSize: 10 }}>
                          {tx(tpl.category, TEMPLATE_CATEGORY_TR[tpl.category] ?? tpl.category)}
                        </span>
                        <ModeBadge
                          mode={tpl.setup_status === "READY" ? "TESTED" : "NOT_CONNECTED"}
                        />
                      </div>
                      <strong style={{ display: "block", marginTop: 6, fontSize: 13 }}>
                        {tx(tpl.title_en, tpl.title_tr)}
                      </strong>
                      <p style={{ margin: "4px 0 0", fontSize: 12, color: "var(--text-secondary)" }}>
                        {tx(tpl.description_en, tpl.description_tr)}
                      </p>
                    </div>
                    <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginTop: 6 }}>
                      <button
                        type="button"
                        className="btn btn-primary"
                        style={{ padding: "5px 10px", fontSize: 12 }}
                        onClick={() => handleLoadTemplate(tpl)}
                      >
                        {tx("Load into Builder", "Editöre Yükle")}
                      </button>
                      {tpl.setup_wizard_steps.map((sw) => (
                        <Link
                          key={sw.channel}
                          to={sw.route}
                          className="btn"
                          style={{ padding: "5px 10px", fontSize: 11 }}
                        >
                          {tx(`Setup ${sw.channel}`, `${sw.channel} Kur`)}
                        </Link>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            </section>
          )}

          {/* Visual Studio Top Save Bar */}
          {hasPermission("workflows:write") && (
            <form
              onSubmit={(e) => void handleCreateWorkflow(e)}
              className="card"
              style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}
            >
              <input
                className="input"
                style={{ flex: "1 1 200px" }}
                placeholder={tx("Automation name (e.g. New Lead to CRM & Task)", "Otomasyon adı (örn. Yeni Müşteri CRM ve Görev)")}
                value={name}
                onChange={(e) => setName(e.target.value)}
                required
              />
              <input
                className="input mono"
                style={{ width: 170 }}
                placeholder={tx("slug (optional)", "kısa ad (isteğe bağlı)")}
                value={slug}
                onChange={(e) => setSlug(e.target.value)}
              />
              <select
                aria-label={tx("Trigger type", "Tetikleyici türü")}
                className="select"
                style={{ width: "auto" }}
                value={triggerType}
                onChange={(e) => setTriggerType(e.target.value)}
              >
                <option value="MANUAL">{tx("Trigger: Manual Run", "Tetikleyici: Manuel Çalıştır")}</option>
                <option value="INBOUND_WEBHOOK">{tx("Trigger: Incoming Webhook", "Tetikleyici: Gelen Webhook")}</option>
                <option value="INTERNAL_EVENT">{tx("Trigger: Internal Event", "Tetikleyici: İç Olay")}</option>
                <option value="SCHEDULED">{tx("Trigger: Scheduled (Contract Only)", "Tetikleyici: Zamanlanmış (Yalnızca Sözleşme)")}</option>
                <option value="EXTERNAL_INTEGRATION">{tx("Trigger: External Integration", "Tetikleyici: Harici Entegrasyon")}</option>
              </select>
              <select
                aria-label={tx("Execution mode", "Çalışma modu")}
                className="select"
                style={{ width: "auto" }}
                value={envMode}
                onChange={(e) => setEnvMode(e.target.value as ExecutionMode)}
              >
                <option value="SIMULATION">SIMULATION</option>
                <option value="LOCAL">LOCAL</option>
                <option value="SANDBOX">SANDBOX</option>
                <option value="LIVE">LIVE</option>
              </select>
              <button type="submit" className="btn btn-primary">
                {tx("Save Draft Workflow", "Taslak İş Akışını Kaydet")}
              </button>
            </form>
          )}

          {/* 3-Column Interactive Visual Workflow Studio */}
          <div className="wf-studio-grid">
            {/* Left: Node Palette */}
            <aside className="card" aria-label={tx("Workflow node palette", "İş akışı düğüm paleti")}>
              <h2 style={{ margin: "0 0 8px", fontSize: 15 }}>
                {tx("Add Step Nodes", "Adım Düğümü Ekle")}
              </h2>
              <p style={{ margin: "0 0 10px", fontSize: 12, color: "var(--nx-on-surface-subtle)" }}>
                {tx(
                  "Click to add a backend-verified step, then drag nodes on the canvas.",
                  "Backend destekli adım eklemek için tıklayın, ardından tuvalde sürükleyin."
                )}
              </p>
              <div style={{ display: "grid", gap: 6 }}>
                {NODE_PALETTE.map((tpl) => (
                  <button
                    key={tpl.action_type}
                    type="button"
                    className="btn"
                    style={{ justifyContent: "flex-start", fontSize: 12, padding: "7px 10px" }}
                    onClick={() => handleAddNode(tpl)}
                  >
                    <Plus size={13} style={{ color: "var(--nx-primary-bright)" }} />
                    {getActionIcon(tpl.action_type)}
                    <span>{tx(tpl.labelEn, tpl.labelTr)}</span>
                  </button>
                ))}
              </div>
              <div
                style={{
                  marginTop: 12,
                  padding: 10,
                  borderRadius: "var(--radius-sm)",
                  background: "var(--nx-surface-elevated)",
                  border: "1px solid var(--nx-outline-subtle)",
                  fontSize: 11.5,
                  color: "var(--nx-on-surface-muted)",
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 4 }}>
                  <strong>{tx("Gmail / Live Telegram", "Gmail / Canlı Telegram")}</strong>
                  <ModeBadge mode="NOT CONNECTED" />
                </div>
                {tx(
                  "Direct Gmail OAuth & live Telegram delivery require external credentials or an allowlisted API Connector.",
                  "Doğrudan Gmail OAuth ve canlı Telegram gönderimi için harici kimlik bilgisi veya izin listeli API Bağlayıcısı gerekir."
                )}
              </div>
            </aside>

            {/* Center: Interactive Draggable Dot-Grid Canvas */}
            <section className="card" style={{ padding: 14 }} aria-label={tx("Visual workflow canvas", "Görsel iş akışı tuvali")}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap", marginBottom: 10 }}>
                <div>
                  <strong style={{ fontSize: 14.5 }}>
                    {selectedRunId && selectedRun
                      ? tx(
                          `Run Trace View: ${selectedRun.id.slice(0, 8)} (${selectedRun.status})`,
                          `Çalıştırma İzi Görünümü: ${selectedRun.id.slice(0, 8)} (${selectedRun.status})`
                        )
                      : tx("Interactive Visual Canvas (Drag Nodes to Arrange)", "Etkileşimli Görsel Tuval (Düzenlemek İçin Düğümleri Sürükleyin)")}
                  </strong>
                </div>
                <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                  {selectedRunId && (
                    <button type="button" className="btn" onClick={() => setSelectedRunId(null)}>
                      {tx("Back to Draft Editor", "Taslak Düzenleyiciye Dön")}
                    </button>
                  )}
                  {selectedRun &&
                    hasPermission("workflows:execute") &&
                    (selectedRun.status === "FAILED" ||
                      selectedRun.status === "BLOCKED_APPROVAL_REQUIRED" ||
                      selectedRun.status === "CANCELLED") && (
                      <button
                        type="button"
                        className="btn btn-primary"
                        disabled={replayingId === selectedRun.id}
                        onClick={() => void handleReplayRun(selectedRun.id)}
                      >
                        <RotateCcw size={13} />
                        <span>
                          {replayingId === selectedRun.id
                            ? tx("Replaying...", "Yeniden Oynatılıyor...")
                            : tx("Replay from Failed Step", "Başarısız Adımdan Yeniden Oynat")}
                        </span>
                      </button>
                    )}
                </div>
              </div>

              <div
                className="canvas-dot-grid"
                onPointerMove={handleStagePointerMove}
                onPointerUp={handleStagePointerUp}
                onPointerLeave={handleStagePointerUp}
              >
                <div ref={stageRef} className="canvas-stage">
                  {/* Smooth SVG Connector Curves */}
                  <svg className="canvas-svg-edges" aria-hidden="true">
                    {edges.map((edge) => {
                      const midX = (edge.x1 + edge.x2) / 2;
                      const d = `M ${edge.x1} ${edge.y1} C ${midX} ${edge.y1}, ${midX} ${edge.y2}, ${edge.x2} ${edge.y2}`;
                      return (
                        <g key={edge.id}>
                          <path
                            d={d}
                            fill="none"
                            stroke={edge.color}
                            strokeWidth={2}
                            strokeOpacity={0.85}
                          />
                          <circle cx={edge.x2} cy={edge.y2} r={3.5} fill={edge.color} />
                          {edge.label && (
                            <text
                              x={midX}
                              y={(edge.y1 + edge.y2) / 2 - 4}
                              textAnchor="middle"
                              fill={edge.color}
                              fontSize="10"
                              fontWeight="700"
                              fontFamily="JetBrains Mono, monospace"
                            >
                              {edge.label}
                            </text>
                          )}
                        </g>
                      );
                    })}
                  </svg>

                  {/* Fixed Trigger Node */}
                  <div
                    className="wf-node"
                    style={{
                      position: "absolute",
                      left: 18,
                      top: 44,
                      width: 186,
                      borderColor: "var(--nx-primary)",
                      cursor: "default",
                    }}
                  >
                    <div style={{ fontSize: 10.5, fontWeight: 700, color: "var(--nx-primary-bright)", textTransform: "uppercase" }}>
                      {tx("Trigger", "Tetikleyici")}
                    </div>
                    <strong style={{ fontSize: 13 }}>{selectedRun?.trigger_type ?? triggerType}</strong>
                    <div style={{ marginTop: 6 }}>
                      <ModeBadge mode={selectedRun?.environment_mode ?? envMode} />
                    </div>
                  </div>

                  {/* Draggable Step Nodes */}
                  {activeCanvasNodes.map((node, idx) => {
                    const stepStatus = runStepStatusById[node.step_id];
                    const isSelected = !selectedRunId && selectedNode?.step_id === node.step_id;
                    return (
                      <div
                        key={node.step_id}
                        role="button"
                        tabIndex={0}
                        aria-label={tx(`Workflow node ${node.name}`, `İş akışı düğümü ${node.name}`)}
                        className={`wf-node ${isSelected ? "selected" : ""} ${nodeStatusClass(stepStatus)}`}
                        style={{ position: "absolute", left: node.x, top: node.y }}
                        onPointerDown={(e) => handleNodePointerDown(e, node)}
                        onClick={() => setSelectedNodeId(node.step_id)}
                        onKeyDown={(e) => {
                          if (e.key === "Enter" || e.key === " ") {
                            e.preventDefault();
                            setSelectedNodeId(node.step_id);
                          }
                        }}
                      >
                        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 4 }}>
                          <span style={{ display: "inline-flex", alignItems: "center", gap: 4, fontSize: 10.5, color: "var(--nx-on-surface-subtle)" }}>
                            <GripVertical size={12} aria-hidden="true" />
                            <span className="mono">#{idx + 1}</span>
                          </span>
                          {stepStatus ? (
                            <ModeBadge mode={stepStatus} />
                          ) : (
                            <span className="mono" style={{ fontSize: 10, color: "var(--nx-on-surface-subtle)" }}>
                              {node.step_id}
                            </span>
                          )}
                        </div>
                        <div style={{ display: "flex", alignItems: "center", gap: 6, marginTop: 5 }}>
                          <span style={{ color: "var(--nx-primary-bright)" }}>{getActionIcon(node.action_type)}</span>
                          <strong style={{ fontSize: 12.5 }}>{node.name}</strong>
                        </div>
                        <div className="mono" style={{ fontSize: 10.5, color: "var(--nx-on-surface-muted)", marginTop: 3 }}>
                          {node.action_type}
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>

              {showRawJson && (
                <pre
                  className="mono"
                  style={{
                    marginTop: 12,
                    padding: 12,
                    background: "var(--nx-surface-elevated)",
                    border: "1px solid var(--nx-outline-subtle)",
                    borderRadius: "var(--radius-sm)",
                    maxHeight: 200,
                    overflow: "auto",
                    fontSize: 11.5,
                  }}
                >
                  {JSON.stringify(serializeVisualNodes(nodes), null, 2)}
                </pre>
              )}
            </section>

            {/* Right: Node Configuration & Branch Inspector */}
            <aside className="card" aria-label={tx("Selected node inspector", "Seçili düğüm inceleyici")}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
                <h2 style={{ margin: 0, fontSize: 15 }}>{tx("Step Settings", "Adım Ayarları")}</h2>
                {selectedNode && nodes.length > 1 && (
                  <button
                    type="button"
                    className="btn btn-danger"
                    style={{ padding: "4px 8px", fontSize: 11.5 }}
                    onClick={() => handleDeleteNode(selectedNode.step_id)}
                  >
                    <Trash2 size={12} />
                    <span>{tx("Remove", "Kaldır")}</span>
                  </button>
                )}
              </div>

              {!selectedNode ? (
                <p className="muted" style={{ fontSize: 12.5 }}>
                  {tx("Select a node on the canvas to configure it.", "Yapılandırmak için tuvalde bir düğüm seçin.")}
                </p>
              ) : (
                <div className="form-stack">
                  <label>
                    {tx("Step Name", "Adım Adı")}
                    <input
                      className="input"
                      value={selectedNode.name}
                      onChange={(e) => handleUpdateNode(selectedNode.step_id, { name: e.target.value })}
                    />
                  </label>
                  <label>
                    {tx("Action Type (Backend Catalog)", "Eylem Türü (Backend Kataloğu)")}
                    <select
                      className="select"
                      value={selectedNode.action_type}
                      onChange={(e) => handleUpdateNode(selectedNode.step_id, { action_type: e.target.value })}
                    >
                      {(actions.length > 0
                        ? actions.map((a) => a.action_type)
                        : NODE_PALETTE.map((p) => p.action_type)
                      ).map((act) => (
                        <option key={act} value={act}>
                          {act}
                        </option>
                      ))}
                    </select>
                  </label>

                  {selectedNode.action_type === "condition_branch" ? (
                    <>
                      <label>
                        {tx("On TRUE → Next Step", "DOĞRU ise → Sonraki Adım")}
                        <select
                          className="select"
                          value={selectedNode.on_true_step_id ?? ""}
                          onChange={(e) =>
                            handleUpdateNode(selectedNode.step_id, {
                              on_true_step_id: e.target.value || undefined,
                            })
                          }
                        >
                          <option value="">{tx("End workflow", "İş akışını bitir")}</option>
                          {nodes
                            .filter((n) => n.step_id !== selectedNode.step_id)
                            .map((n) => (
                              <option key={n.step_id} value={n.step_id}>
                                {n.name} ({n.step_id})
                              </option>
                            ))}
                        </select>
                      </label>
                      <label>
                        {tx("On FALSE → Next Step", "YANLIŞ ise → Sonraki Adım")}
                        <select
                          className="select"
                          value={selectedNode.on_false_step_id ?? ""}
                          onChange={(e) =>
                            handleUpdateNode(selectedNode.step_id, {
                              on_false_step_id: e.target.value || undefined,
                            })
                          }
                        >
                          <option value="">{tx("End workflow", "İş akışını bitir")}</option>
                          {nodes
                            .filter((n) => n.step_id !== selectedNode.step_id)
                            .map((n) => (
                              <option key={n.step_id} value={n.step_id}>
                                {n.name} ({n.step_id})
                              </option>
                            ))}
                        </select>
                      </label>
                    </>
                  ) : (
                    <label>
                      {tx("Connect to Next Step", "Sonraki Adıma Bağla")}
                      <select
                        className="select"
                        value={selectedNode.next_step_id ?? ""}
                        onChange={(e) =>
                          handleUpdateNode(selectedNode.step_id, {
                            next_step_id: e.target.value || undefined,
                          })
                        }
                      >
                        <option value="">{tx("End workflow", "İş akışını bitir")}</option>
                        {nodes
                          .filter((n) => n.step_id !== selectedNode.step_id)
                          .map((n) => (
                            <option key={n.step_id} value={n.step_id}>
                              {n.name} ({n.step_id})
                            </option>
                          ))}
                      </select>
                    </label>
                  )}

                  <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                    <button
                      type="button"
                      className="btn"
                      style={{ padding: "4px 8px", fontSize: 11.5 }}
                      disabled={nodes.findIndex((n) => n.step_id === selectedNode.step_id) <= 0}
                      onClick={() => handleMoveNode(selectedNode.step_id, -1)}
                    >
                      {tx("← Move Earlier", "← Öne Al")}
                    </button>
                    <button
                      type="button"
                      className="btn"
                      style={{ padding: "4px 8px", fontSize: 11.5 }}
                      disabled={
                        nodes.findIndex((n) => n.step_id === selectedNode.step_id) >= nodes.length - 1
                      }
                      onClick={() => handleMoveNode(selectedNode.step_id, 1)}
                    >
                      {tx("Move Later →", "Sona Al →")}
                    </button>
                  </div>
                  <label>
                    {tx("Step Parameters (JSON)", "Adım Parametreleri (JSON)")}
                    <textarea
                      className="input mono"
                      rows={5}
                      style={{ fontSize: 11.5 }}
                      value={configDraft}
                      onChange={(e) => {
                        const raw = e.target.value;
                        setConfigDraft(raw);
                        try {
                          const parsed = JSON.parse(raw) as Record<string, unknown>;
                          setConfigJsonError(null);
                          handleUpdateNode(selectedNode.step_id, { config: parsed });
                        } catch {
                          setConfigJsonError(
                            tx("Invalid JSON syntax — fix before saving.", "Geçersiz JSON biçimi — kaydetmeden düzeltin.")
                          );
                        }
                      }}
                    />
                    {configJsonError && (
                      <span style={{ fontSize: 11, color: "var(--nx-critical)" }}>
                        {configJsonError}
                      </span>
                    )}
                  </label>
                </div>
              )}
            </aside>
          </div>

          {/* Saved Workflows Table */}
          <section className="card">
            <h2 style={{ marginTop: 0, fontSize: 16 }}>
              {tx("Saved Automations & Versions", "Kayıtlı Otomasyonlar ve Sürümler")}
            </h2>
            {workflows.length === 0 ? (
              <EmptyState
                title={tx("No workflows created yet", "Henüz iş akışı oluşturulmadı")}
                description={tx(
                  "Name your automation above, arrange nodes on the canvas, and click Save Draft Workflow.",
                  "Yukarıda otomasyonunuza ad verin, düğümleri tuvalde düzenleyin ve Taslak İş Akışını Kaydet'e tıklayın."
                )}
              />
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>{tx("Workflow", "İş Akışı")}</th>
                      <th>{tx("Env / Status", "Ortam / Durum")}</th>
                      <th>{tx("Versions", "Sürümler")}</th>
                      <th>{t("common.actions")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {workflows.map((wf) => (
                      <tr key={wf.id}>
                        <td>
                          <strong>{wf.name}</strong> (<code>{wf.slug}</code>)
                        </td>
                        <td>
                          <ModeBadge mode={wf.environment_mode} /> • {wf.status}
                        </td>
                        <td className="mono">
                          {tx("latest", "son")} v{wf.latest_version}
                          {wf.published_version ? ` • ${tx("published", "yayında")} v${wf.published_version}` : ""}
                        </td>
                        <td>
                          <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                            {hasPermission("workflows:publish") &&
                              wf.published_version !== wf.latest_version && (
                                <button
                                  type="button"
                                  className="btn btn-primary"
                                  onClick={() => void handlePublish(wf)}
                                >
                                  {tx(`Publish v${wf.latest_version}`, `Yayınla v${wf.latest_version}`)}
                                </button>
                              )}
                            {hasPermission("workflows:execute") && wf.status === "PUBLISHED" && (
                              <button
                                type="button"
                                className="btn btn-primary"
                                onClick={() => void handleExecute(wf)}
                              >
                                <Play size={13} />
                                <span>{tx("Test Run", "Test Çalıştır")}</span>
                              </button>
                            )}
                            {hasPermission("workflows:publish") && wf.status !== "DISABLED" && (
                              <button
                                type="button"
                                className="btn"
                                onClick={() => void handleDisable(wf)}
                              >
                                {tx("Disable", "Devre Dışı Bırak")}
                              </button>
                            )}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          {approvals.length > 0 && (
            <section className="card">
              <h2 style={{ marginTop: 0, fontSize: 16 }}>
                {tx("Workflow Approval Requests", "İş Akışı Onay Talepleri")}
              </h2>
              {approvals.map((ap) => (
                <div
                  key={ap.id}
                  style={{
                    padding: 10,
                    marginBottom: 8,
                    border: "1px solid var(--nx-outline-subtle)",
                    borderRadius: "var(--radius-sm)",
                    background: "var(--nx-surface-elevated)",
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between" }}>
                    <strong>
                      {tx("Step", "Adım")} <code>{ap.step_id}</code> ({ap.action_type}) • v{ap.version_number}
                    </strong>
                    <ModeBadge mode={ap.status} />
                  </div>
                  {ap.status === "PENDING" && hasPermission("workflows:approve") && (
                    <div style={{ display: "flex", gap: 8, marginTop: 8 }}>
                      <button
                        type="button"
                        className="btn btn-primary"
                        onClick={() => void handleDecideApproval(ap.id, "APPROVE")}
                      >
                        {tx("Approve", "Onayla")}
                      </button>
                      <button
                        type="button"
                        className="btn btn-danger"
                        onClick={() => void handleDecideApproval(ap.id, "REJECT")}
                      >
                        {tx("Reject", "Reddet")}
                      </button>
                    </div>
                  )}
                </div>
              ))}
            </section>
          )}

          {/* Execution History & Failed-Run Replay */}
          <section className="card">
            <h2 style={{ marginTop: 0, fontSize: 16 }}>
              {tx("Execution History, Step Results & Replay", "Çalıştırma Geçmişi, Adım Sonuçları ve Yeniden Oynatma")}
            </h2>
            {runs.length === 0 ? (
              <EmptyState
                title={tx("No workflow runs recorded", "Kayıtlı iş akışı çalıştırması yok")}
                description={tx(
                  "Publish and click Test Run on a workflow above to inspect every step result on the canvas.",
                  "Her adımın sonucunu tuvalde görmek için yukarıdan bir iş akışını yayınlayıp Test Çalıştır'a tıklayın."
                )}
              />
            ) : (
              <div style={{ display: "grid", gap: 10 }}>
                {runs.map((r) => {
                  const canReplay =
                    hasPermission("workflows:execute") &&
                    (r.status === "FAILED" ||
                      r.status === "BLOCKED_APPROVAL_REQUIRED" ||
                      r.status === "CANCELLED");
                  return (
                    <div
                      key={r.id}
                      style={{
                        padding: 12,
                        border:
                          selectedRun?.id === r.id
                            ? "1px solid var(--nx-primary)"
                            : "1px solid var(--nx-outline-subtle)",
                        borderRadius: "var(--radius-sm)",
                        background: "var(--nx-surface-elevated)",
                      }}
                    >
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                        <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                          <ModeBadge mode={r.status} />
                          <strong>
                            v{r.version_number} ({r.trigger_type})
                          </strong>
                          <ModeBadge mode={r.environment_mode} />
                        </div>
                        <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
                          <span className="mono" style={{ fontSize: 11.5, color: "var(--nx-on-surface-subtle)" }}>
                            {tx("Correlation:", "Korelasyon:")} {r.correlation_id}
                          </span>
                          <button
                            type="button"
                            className="btn"
                            style={{ padding: "4px 10px", fontSize: 12 }}
                            onClick={() => setSelectedRunId(r.id)}
                          >
                            {tx("View on Canvas", "Tuvalde Göster")}
                          </button>
                          {canReplay && (
                            <button
                              type="button"
                              className="btn btn-primary"
                              style={{ padding: "4px 10px", fontSize: 12 }}
                              disabled={replayingId === r.id}
                              onClick={() => void handleReplayRun(r.id)}
                            >
                              <RotateCcw size={12} />
                              <span>
                                {replayingId === r.id
                                  ? tx("Replaying...", "Oynatılıyor...")
                                  : tx("Replay from Failed Step", "Başarısız Adımdan Yeniden Oynat")}
                              </span>
                            </button>
                          )}
                        </div>
                      </div>
                      {r.error_message && (
                        <div style={{ fontSize: 12, color: "var(--nx-critical)", marginTop: 6 }}>
                          {r.error_message}
                        </div>
                      )}
                      <div className="mono" style={{ fontSize: 12, marginTop: 6, color: "var(--nx-on-surface-muted)" }}>
                        <strong>{tx("Steps:", "Adımlar:")}</strong>{" "}
                        {r.steps
                          .map((s) => `#${s.step_index} ${s.step_id}(${s.action_type}):${s.status}`)
                          .join(" → ")}
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </section>
        </div>
      )}
    </>
  );
}
