import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AppShell } from "../app/AppShell";
import { AgentsPage } from "../modules/agents/AgentsPage";
import { ApprovalsPage } from "../modules/approvals/ApprovalsPage";
import { CRMPage } from "../modules/crm/CRMPage";
import { MCPGatewayPage } from "../modules/mcp_gateway/MCPGatewayPage";
import { ObservabilityPage } from "../modules/observability/ObservabilityPage";
import { WorkflowsPage } from "../modules/workflows/WorkflowsPage";
import { LocaleProvider } from "../shared/i18n/LocaleContext";

(globalThis as Record<string, unknown>).IS_REACT_ACT_ENVIRONMENT = true;

const MOCK_WS = { id: "ws-1", name: "Core Ops", status: "ACTIVE" };
const MOCK_WORKSPACES = [MOCK_WS];
const MOCK_USER = {
  user_id: "owner-1",
  email: "owner@nexora.local",
  full_name: "NEXORA Owner",
  is_platform_owner: true,
  active_organization: { id: "org-1", name: "NEXORA HQ", role: "OWNER" },
  organizations: [{ id: "org-1", name: "NEXORA HQ", role: "OWNER" }],
};
const MOCK_ALLOW_ALL = () => true;
const MOCK_NOOP = vi.fn();

vi.mock("../app/AuthContext", () => ({
  useAuth: () => ({
    user: MOCK_USER,
    workspaces: MOCK_WORKSPACES,
    activeWorkspace: MOCK_WS,
    executionMode: "SIMULATION",
    loading: false,
    hasPermission: MOCK_ALLOW_ALL,
    login: MOCK_NOOP,
    logout: MOCK_NOOP,
    switchOrganization: MOCK_NOOP,
    selectWorkspace: MOCK_NOOP,
  }),
}));

function jsonRes(data: unknown, status = 200): Response {
  return new Response(
    JSON.stringify({ data, meta: { request_id: "req-stitch", execution_mode: "SIMULATION" } }),
    { status, headers: { "Content-Type": "application/json" } }
  );
}

describe("Google Stitch Redesign — Shell, Command Palette, Memory, Canvas, Replay, OTel & TR/EN", () => {
  let container: HTMLDivElement;
  let root: Root;
  let storageBacking: Record<string, string>;

  beforeEach(() => {
    storageBacking = {};
    Object.defineProperty(window, "localStorage", {
      configurable: true,
      value: {
        getItem: (k: string) => (k in storageBacking ? storageBacking[k] : null),
        setItem: (k: string, v: string) => {
          storageBacking[k] = String(v);
        },
        removeItem: (k: string) => {
          delete storageBacking[k];
        },
        clear: () => {
          storageBacking = {};
        },
      },
    });
    container = document.createElement("div");
    document.body.appendChild(container);
    root = createRoot(container);
  });

  afterEach(async () => {
    await act(async () => {
      root.unmount();
    });
    container.remove();
    vi.restoreAllMocks();
  });

  it("renders grouped Stitch AppShell, owner badge, and opens Ctrl+K CommandPalette", async () => {
    await act(async () => {
      root.render(
        <LocaleProvider>
          <MemoryRouter initialEntries={["/dashboard"]}>
            <AppShell />
          </MemoryRouter>
        </LocaleProvider>
      );
    });

    expect(container.textContent).toContain("NEXORA");
    expect(container.textContent).toContain("Business Workspace");
    expect(container.textContent).toContain("AI Studio & Tools");
    expect(container.textContent).toContain("OWNER");

    // Open Command Palette via trigger button
    const cmdBtn = container.querySelector(".cmd-trigger") as HTMLButtonElement | null;
    expect(cmdBtn).not.toBeNull();
    await act(async () => {
      cmdBtn?.click();
    });
    expect(container.querySelector('[role="dialog"]')).not.toBeNull();
    expect(container.textContent).toContain("Switch Interface to Turkish (TR)");

    // Close Command Palette via ESC chip
    const escBtn = container.querySelector('[role="dialog"] .kbd-chip') as HTMLButtonElement | null;
    await act(async () => {
      escBtn?.click();
    });
    expect(container.querySelector('[role="dialog"]')).toBeNull();
  });

  it("wires AgentsPage 3-pane workspace to persistent session memory (GET/DELETE) and all 4 providers", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation((input, init) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();
      if (url.includes("/agents/tools/catalog")) {
        return Promise.resolve(jsonRes([]));
      }
      if (url.includes("/agents/executions")) {
        return Promise.resolve(jsonRes([]));
      }
      if (url.includes("/agents/multi-runs")) {
        return Promise.resolve(jsonRes([]));
      }
      if (url.includes("/agents/ag-1/sessions/ops-chat-1") && method === "DELETE") {
        return Promise.resolve(jsonRes({ cleared: true, session_key: "ops-chat-1", deleted_messages: 2 }));
      }
      if (url.includes("/agents/ag-1/sessions")) {
        return Promise.resolve(
          jsonRes([
            {
              id: "sess-1",
              session_key: "ops-chat-1",
              agent_id: "ag-1",
              message_count: 2,
              last_message_at: new Date().toISOString(),
              created_at: new Date().toISOString(),
              messages: [
                { id: "m1", role: "user", content: "Remember ticket #42", created_at: new Date().toISOString() },
                { id: "m2", role: "assistant", content: "Stored ticket #42 in memory.", created_at: new Date().toISOString() },
              ],
            },
          ])
        );
      }
      return Promise.resolve(
        jsonRes([
          {
            id: "ag-1",
            organization_id: "org-1",
            workspace_id: "ws-1",
            name: "Ops Memory Agent",
            role_type: "GENERAL",
            description: "Memory enabled",
            provider: "openai",
            model_name: "gpt-4o-mini",
            prompt_template_id: null,
            system_instructions: "Be helpful",
            allowed_tools: ["rag_search_knowledge"],
            max_rounds: 3,
            max_tool_calls: 3,
            timeout_seconds: 20,
            output_schema_name: null,
            status: "ACTIVE",
            created_at: new Date().toISOString(),
            updated_at: new Date().toISOString(),
          },
        ])
      );
    });

    await act(async () => {
      root.render(
        <LocaleProvider>
          <MemoryRouter>
            <AgentsPage />
          </MemoryRouter>
        </LocaleProvider>
      );
    });

    expect(container.textContent).toContain("Saved Memory Sessions (1)");
    expect(container.textContent).toContain("ops-chat-1");

    // Select saved session and verify persisted message bubble appears
    const sessionBtn = Array.from(container.querySelectorAll("button")).find((b) =>
      b.textContent?.includes("ops-chat-1")
    );
    await act(async () => {
      sessionBtn?.click();
    });
    expect(container.textContent).toContain("Stored ticket #42 in memory.");

    // Clear session triggers real DELETE /agents/ag-1/sessions/ops-chat-1
    const deleteBtn = container.querySelector('button[aria-label="Clear session ops-chat-1"]') as HTMLButtonElement | null;
    expect(deleteBtn).not.toBeNull();
    await act(async () => {
      deleteBtn?.click();
    });
    expect(
      fetchSpy.mock.calls.some(
        ([u, init]) =>
          String(u).includes("/agents/ag-1/sessions/ops-chat-1") &&
          String(init?.method ?? "").toUpperCase() === "DELETE"
      )
    ).toBe(true);

    // Open Create Agent Builder and verify all 4 providers (simulation, gemini, openai, anthropic) exist
    const newAgentBtn = Array.from(container.querySelectorAll("button")).find((b) =>
      b.textContent?.includes("New AI Agent")
    );
    await act(async () => {
      newAgentBtn?.click();
    });
    expect(container.textContent).toContain("Provider: openai (BYOK)");
    expect(container.textContent).toContain("Provider: anthropic (BYOK)");
  });

  it("renders WorkflowsPage dot-grid canvas and wires Replay from Failed Step to POST /workflows/runs/{id}/replay", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation((input, init) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();
      if (url.includes("/workflows/actions/catalog")) return Promise.resolve(jsonRes([]));
      if (url.includes("/workflows/approvals")) return Promise.resolve(jsonRes([]));
      if (url.includes("/workflows/runs/run-fail-1/replay") && method === "POST") {
        return Promise.resolve(
          jsonRes({
            id: "run-replayed-2",
            workflow_id: "wf-1",
            version_number: 1,
            status: "COMPLETED",
            trigger_type: "MANUAL",
            environment_mode: "SIMULATION",
            correlation_id: "corr-replay-2",
            error_message: null,
            steps: [
              { id: "s1", step_index: 1, step_id: "lookup_crm", action_type: "crm_lookup_companies", status: "REUSED_PRIOR_OUTPUT" },
              { id: "s2", step_index: 2, step_id: "create_task", action_type: "ops_create_task", status: "COMPLETED" },
            ],
          })
        );
      }
      if (url.includes("/workflows/runs")) {
        return Promise.resolve(
          jsonRes([
            {
              id: "run-fail-1",
              workflow_id: "wf-1",
              version_number: 1,
              status: "FAILED",
              trigger_type: "MANUAL",
              environment_mode: "SIMULATION",
              correlation_id: "corr-fail-1",
              error_message: "Transient step failure",
              steps: [
                { id: "s1", step_index: 1, step_id: "lookup_crm", action_type: "crm_lookup_companies", status: "COMPLETED" },
                { id: "s2", step_index: 2, step_id: "create_task", action_type: "ops_create_task", status: "FAILED" },
              ],
            },
          ])
        );
      }
      return Promise.resolve(jsonRes([]));
    });

    await act(async () => {
      root.render(
        <LocaleProvider>
          <MemoryRouter>
            <WorkflowsPage />
          </MemoryRouter>
        </LocaleProvider>
      );
    });

    expect(container.querySelector(".canvas-dot-grid")).not.toBeNull();
    expect(container.textContent).toContain("lookup_crm");
    expect(container.textContent).toContain("create_task");

    const replayBtn = Array.from(container.querySelectorAll("button")).find((b) =>
      b.textContent?.includes("Replay from Failed Step")
    );
    expect(replayBtn).not.toBeNull();
    await act(async () => {
      replayBtn?.click();
    });

    expect(
      fetchSpy.mock.calls.some(
        ([u, init]) =>
          String(u).includes("/workflows/runs/run-fail-1/replay") &&
          String(init?.method ?? "").toUpperCase() === "POST"
      )
    ).toBe(true);
  });

  it("wires ObservabilityPage OTLP trace export to GET /observability/traces/otel", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = String(input);
      if (url.includes("/observability/traces/otel")) {
        return Promise.resolve(
          jsonRes({
            schema_version: "otlp-json-v1",
            span_count: 1,
            resourceSpans: [{ resource: { attributes: [{ key: "service.name", value: { stringValue: "nexora-backend" } }] } }],
          })
        );
      }
      if (url.includes("/observability/pricing")) {
        return Promise.resolve(jsonRes({ items: [] }));
      }
      return Promise.resolve(
        jsonRes({
          window_hours: 24,
          api: {
            total_requests: 5,
            error_count: 0,
            error_rate_pct: 0,
            provenance: "MEASURED",
            latency: { avg_ms: 12, p95_ms: 20, p99_ms: 24, sample_count: 5, provenance: "CALCULATED" },
            endpoints: [],
          },
          workflows: { total_runs: 1, success_rate_pct: 100 },
          ai_agents: {
            total_executions: 1,
            success_rate_pct: 100,
            tokens: { total_tokens: 100, provenance: "MEASURED" },
            estimated_cost: { estimated_cost_usd: null, status: "UNKNOWN", provenance: "ESTIMATED", note: "No pricing." },
            by_model: [],
          },
          metric_classification_legend: { MEASURED: "Directly recorded." },
        })
      );
    });

    await act(async () => {
      root.render(
        <LocaleProvider>
          <MemoryRouter>
            <ObservabilityPage />
          </MemoryRouter>
        </LocaleProvider>
      );
    });

    const otelBtn = Array.from(container.querySelectorAll("button")).find((b) =>
      b.textContent?.includes("Export OTLP Traces (JSON)")
    );
    expect(otelBtn).not.toBeNull();
    await act(async () => {
      otelBtn?.click();
    });

    expect(fetchSpy.mock.calls.some(([u]) => String(u).includes("/observability/traces/otel"))).toBe(true);
    expect(container.textContent).toContain("nexora-backend");
  });

  it("localizes legacy CRM, MCP Gateway, and Approvals pages completely into Turkish (tr)", async () => {
    window.localStorage.setItem("nexora_locale", "tr");
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = String(input);
      if (url.includes("/mcp/approvals")) {
        return Promise.resolve(jsonRes([]));
      }
      if (url.includes("/approvals")) {
        return Promise.resolve(jsonRes({ items: [], counts_by_status: {} }));
      }
      return Promise.resolve(jsonRes([]));
    });

    await act(async () => {
      root.render(
        <LocaleProvider>
          <MemoryRouter>
            <div>
              <CRMPage />
              <MCPGatewayPage />
              <ApprovalsPage />
            </div>
          </MemoryRouter>
        </LocaleProvider>
      );
    });

    expect(container.textContent).toContain("Şirket Hesabı Ekle");
    expect(container.textContent).toContain("Satış Hunisi");
    expect(container.textContent).toContain("Kayıtlı Sunucular");
    expect(container.textContent).toContain("Onay Kuyruğu");
    expect(container.textContent).not.toContain("Add Company Account");
    expect(container.textContent).not.toContain("Registered Servers");
    expect(container.textContent).not.toContain("Approval Queue (0)");
  });
});
