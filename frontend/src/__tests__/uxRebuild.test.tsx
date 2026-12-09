import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AppShell } from "../app/AppShell";
import { AgentsPage } from "../modules/agents/AgentsPage";
import { DashboardPage } from "../modules/dashboard/DashboardPage";
import { SettingsPage } from "../modules/settings/SettingsPage";
import { WorkflowsPage } from "../modules/workflows/WorkflowsPage";
import { ModeBadge } from "../shared/components/StatusWidgets";
import { LocaleProvider } from "../shared/i18n/LocaleContext";
import { NEXORA_THEMES, ThemeProvider } from "../shared/theme/ThemeContext";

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
    JSON.stringify({ data, meta: { request_id: "req-ux", execution_mode: "SIMULATION" } }),
    { status, headers: { "Content-Type": "application/json" } }
  );
}

describe("NEXORA Product Experience Reset & Premium UX Rebuild", () => {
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

  it("switches and persists all 5 complete themes instantly across SettingsPage and document root", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = String(input);
      if (url.includes("/health/live")) return Promise.resolve(jsonRes({ status: "alive", version: "0.12.0" }));
      if (url.includes("/health/ready")) return Promise.resolve(jsonRes({ status: "ready", database_backend: "sqlite" }));
      return Promise.resolve(jsonRes([]));
    });

    await act(async () => {
      root.render(
        <ThemeProvider>
          <LocaleProvider>
            <MemoryRouter initialEntries={["/settings"]}>
              <AppShell />
              <SettingsPage />
            </MemoryRouter>
          </LocaleProvider>
        </ThemeProvider>
      );
    });

    // Global SIMULATION spam removed from AppShell header
    expect(container.textContent).not.toContain("Platform Mode: SIMULATION");

    // Verify all 5 themes apply cleanly to document.documentElement and localStorage
    for (const themeMeta of NEXORA_THEMES) {
      const btn = Array.from(container.querySelectorAll("button.theme-card")).find((b) =>
        b.textContent?.includes(themeMeta.nameEn)
      ) as HTMLButtonElement | undefined;
      expect(btn).toBeDefined();
      await act(async () => {
        btn!.click();
      });
      expect(document.documentElement.getAttribute("data-theme")).toBe(themeMeta.id);
      expect(document.documentElement.style.colorScheme).toBe(themeMeta.colorScheme);
      expect(window.localStorage.getItem("nexora_theme")).toBe(themeMeta.id);
    }
  });

  it("renders all 6 honest status badges accurately without conflating modes", async () => {
    await act(async () => {
      root.render(
        <LocaleProvider>
          <div>
            <ModeBadge mode="LIVE" />
            <ModeBadge mode="TESTED" />
            <ModeBadge mode="SANDBOX" />
            <ModeBadge mode="SIMULATION" />
            <ModeBadge mode="NOT CONNECTED" />
            <ModeBadge mode="FAILED" />
          </div>
        </LocaleProvider>
      );
    });

    expect(container.querySelector('[data-status="LIVE"]')?.className).toContain("badge-live");
    expect(container.querySelector('[data-status="TESTED"]')?.className).toContain("badge-tested");
    expect(container.querySelector('[data-status="SANDBOX"]')?.className).toContain("badge-sandbox");
    expect(container.querySelector('[data-status="SIMULATION"]')?.className).toContain("badge-sim");
    expect(container.querySelector('[data-status="NOT CONNECTED"]')?.className).toContain("badge-not-connected");
    expect(container.querySelector('[data-status="FAILED"]')?.className).toContain("badge-failed");
  });

  it("renders SMB Dashboard business use cases in Turkish with honest statuses", async () => {
    window.localStorage.setItem("nexora_locale", "tr");
    vi.spyOn(globalThis, "fetch").mockImplementation(() =>
      Promise.resolve(
        jsonRes({
          scope: { organization_id: "org-1", workspace_id: null, date_from: null, date_to: null },
          crm: {
            total_companies: 2,
            active_companies: 2,
            total_contacts: 3,
            total_leads: 1,
            new_leads: 1,
            open_opportunities: 1,
            won_opportunities: 0,
            lost_opportunities: 0,
            pipeline_value: "12000",
            won_value: "0",
            win_rate_pct: null,
          },
          operations: {
            open_tasks: 2,
            completed_tasks: 1,
            overdue_tasks: 0,
            unassigned_tasks: 0,
            workload_by_assignee: [],
          },
          recent_activities: [],
          period_comparison: { available: false, reason: "Select dates" },
          metric_definitions: {},
        })
      )
    );

    await act(async () => {
      root.render(
        <ThemeProvider>
          <LocaleProvider>
            <MemoryRouter>
              <DashboardPage />
            </MemoryRouter>
          </LocaleProvider>
        </ThemeProvider>
      );
    });

    expect(container.textContent).toContain("Bugün Hangi İşinizi Otomatikleştirebilirsiniz?");
    expect(container.textContent).toContain("WhatsApp Müşteri Sorularını Yanıtlama");
    expect(container.textContent).toContain("Gelen E-postaları Sınıflandırma ve Taslak Cevap (Gmail)");
    expect(container.textContent).toContain("Telegram Üzerinden Operasyon Bildirimleri");
    expect(container.textContent).toContain("BAĞLI DEĞİL");
    expect(container.textContent).toContain("SİMÜLASYON");
    expect(container.textContent).toContain("TEST EDİLDİ");
  });

  it("shows explicit no-tools-called clarity and connection guidance in AgentsPage", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = String(input);
      if (url.includes("/agents/tools/catalog")) return Promise.resolve(jsonRes([]));
      if (url.includes("/agents/multi-runs")) return Promise.resolve(jsonRes([]));
      if (url.includes("/agents/ag-1/sessions")) return Promise.resolve(jsonRes([]));
      if (url.includes("/agents/executions")) {
        return Promise.resolve(
          jsonRes([
            {
              id: "exec-direct-1",
              organization_id: "org-1",
              workspace_id: "ws-1",
              agent_id: "ag-1",
              provider: "simulation",
              model_name: "nexora-sim-deterministic-v1",
              execution_mode: "SIMULATION",
              status: "COMPLETED",
              input_text: "Explain our SLA policy",
              output_text: "Direct simulated answer without tools.",
              structured_output_json: null,
              error_message: null,
              rounds_used: 1,
              tool_calls_used: 0,
              input_tokens: 15,
              output_tokens: 20,
              duration_ms: 12,
              created_at: new Date().toISOString(),
              completed_at: new Date().toISOString(),
              steps: [],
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
            name: "Ops Assistant",
            role_type: "GENERAL",
            description: "Helper",
            provider: "simulation",
            model_name: "nexora-sim-deterministic-v1",
            prompt_template_id: null,
            system_instructions: "Help",
            allowed_tools: [],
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
        <ThemeProvider>
          <LocaleProvider>
            <MemoryRouter>
              <AgentsPage />
            </MemoryRouter>
          </LocaleProvider>
        </ThemeProvider>
      );
    });

    expect(container.textContent).toContain("Direct simulated answer without tools.");
    expect(container.textContent).toContain("No tools called (direct model reply)");
    expect(container.textContent).toContain("Task Completed");
  });

  it("allows adding step nodes and draws SVG connector curves in WorkflowsPage Visual Studio", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(() => Promise.resolve(jsonRes([])));

    await act(async () => {
      root.render(
        <ThemeProvider>
          <LocaleProvider>
            <MemoryRouter>
              <WorkflowsPage />
            </MemoryRouter>
          </LocaleProvider>
        </ThemeProvider>
      );
    });

    const initialNodes = container.querySelectorAll(".wf-node").length;
    const initialPaths = container.querySelectorAll(".canvas-svg-edges path").length;
    expect(initialNodes).toBeGreaterThanOrEqual(5); // Trigger + 4 initial steps
    expect(initialPaths).toBeGreaterThanOrEqual(4); // Trigger->1, 1->2, 2->true, 2->false

    // Add a new AI Agent Step from the palette
    const addAiBtn = Array.from(container.querySelectorAll("button")).find((b) =>
      b.textContent?.includes("AI Agent Step")
    ) as HTMLButtonElement | undefined;
    expect(addAiBtn).toBeDefined();
    await act(async () => {
      addAiBtn!.click();
    });

    expect(container.querySelectorAll(".wf-node").length).toBe(initialNodes + 1);
    expect(container.textContent).toContain("NOT CONNECTED");
  });
});
