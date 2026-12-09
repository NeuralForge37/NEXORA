import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AppShell } from "../app/AppShell";
import { AgentsPage } from "../modules/agents/AgentsPage";
import { LoginPage } from "../modules/auth/LoginPage";
import { DashboardPage } from "../modules/dashboard/DashboardPage";
import { ObservabilityPage } from "../modules/observability/ObservabilityPage";
import { ReliabilityCenterPage } from "../modules/reliability/ReliabilityCenterPage";
import { ReliabilityLabPage } from "../modules/reliability_lab/ReliabilityLabPage";
import { ReportsPage } from "../modules/reports/ReportsPage";

// Enable React 19 act environment for jsdom
(globalThis as Record<string, unknown>).IS_REACT_ACT_ENVIRONMENT = true;

let mockRole = "TENANT_ADMIN";
const MOCK_WORKSPACE = { id: "ws-1", name: "Main Ops", status: "ACTIVE" };
const MOCK_WORKSPACES = [MOCK_WORKSPACE];
let mockPermissions = new Set<string>([
  "dashboard:read",
  "crm:read",
  "ops:read",
  "reports:read",
  "reports:export",
  "agents:read",
  "agents:manage",
  "agents:run",
  "workflows:read",
  "approvals:read",
  "security:read",
  "reliability:read",
  "reliability:manage",
  "observability:read",
  "observability:manage",
  "reliability_lab:read",
  "reliability_lab:run",
  "vault:read_meta",
  "audit:read",
]);

vi.mock("../app/AuthContext", () => ({
  useAuth: () => ({
    user: {
      user_id: "u-1",
      email: "admin@nexora.test",
      full_name: "Stage 10 Admin",
      active_organization: { id: "org-1", name: "Acme", role: mockRole },
      organizations: [{ id: "org-1", name: "Acme", role: mockRole }],
    },
    workspaces: MOCK_WORKSPACES,
    activeWorkspace: MOCK_WORKSPACE,
    executionMode: "SIMULATION",
    loading: false,
    hasPermission: (perm: string) => mockPermissions.has(perm),
    login: vi.fn().mockRejectedValue(new Error("Invalid credentials")),
    logout: vi.fn(),
    switchOrganization: vi.fn(),
    selectWorkspace: vi.fn(),
  }),
}));

function mockJsonResponse(data: unknown, status = 200): Response {
  return new Response(
    JSON.stringify({ data, meta: { request_id: "req-test", execution_mode: "SIMULATION" } }),
    { status, headers: { "Content-Type": "application/json" } }
  );
}

describe("Stage 10 Frontend Critical User Journeys (DOM & RBAC)", () => {
  let container: HTMLDivElement;
  let root: Root;

  beforeEach(() => {
    container = document.createElement("div");
    document.body.appendChild(container);
    root = createRoot(container);
    mockRole = "TENANT_ADMIN";
    mockPermissions = new Set([
      "dashboard:read",
      "crm:read",
      "ops:read",
      "reports:read",
      "reports:export",
      "agents:read",
      "agents:manage",
      "agents:run",
      "workflows:read",
      "approvals:read",
      "security:read",
      "reliability:read",
      "reliability:manage",
      "observability:read",
      "observability:manage",
      "reliability_lab:read",
      "reliability_lab:run",
      "vault:read_meta",
      "audit:read",
    ]);
  });

  afterEach(async () => {
    await act(async () => {
      root.unmount();
    });
    container.remove();
    vi.restoreAllMocks();
  });

  it("renders role-based navigation cleanly for TENANT_ADMIN vs VIEWER", async () => {
    await act(async () => {
      root.render(
        <MemoryRouter initialEntries={["/dashboard"]}>
          <AppShell />
        </MemoryRouter>
      );
    });
    expect(container.textContent).toContain("Reliability & DLQ");
    expect(container.textContent).toContain("Observability");
    expect(container.textContent).toContain("Secrets Vault");

    mockRole = "VIEWER";
    mockPermissions = new Set(["dashboard:read", "observability:read", "reliability_lab:read"]);
    await act(async () => {
      root.render(
        <MemoryRouter initialEntries={["/dashboard"]}>
          <AppShell />
        </MemoryRouter>
      );
    });
    expect(container.textContent).toContain("Dashboard");
    expect(container.textContent).toContain("Observability");
    expect(container.textContent).not.toContain("Reliability & DLQ");
    expect(container.textContent).not.toContain("Secrets Vault");
  });

  it("renders LoginPage form and displays accessible sign-in controls", async () => {
    await act(async () => {
      root.render(
        <MemoryRouter initialEntries={["/login"]}>
          <LoginPage />
        </MemoryRouter>
      );
    });
    expect(container.textContent).toContain("NEXORA");
    expect(container.querySelector("form")).not.toBeNull();
    expect(container.querySelector('input[type="email"]')).not.toBeNull();
    expect(container.querySelector('input[type="password"]')).not.toBeNull();
  });

  it("renders DashboardPage with live CRM + reliability_and_ai telemetry and provenance", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(() =>
      Promise.resolve(
        mockJsonResponse({
        scope: { organization_id: "org-1", workspace_id: null, date_from: null, date_to: null },
        crm: {
          total_companies: 3,
          active_companies: 3,
          total_contacts: 5,
          total_leads: 2,
          new_leads: 1,
          qualified_leads: 1,
          converted_leads: 0,
          open_opportunities: 1,
          pipeline_value: "12000.00",
          won_opportunities: 1,
          won_value: "5000.00",
          lost_opportunities: 0,
          lost_value: "0.00",
          win_rate_pct: 100,
        },
        operations: {
          total_tasks: 4,
          open_tasks: 2,
          completed_tasks: 2,
          overdue_tasks: 0,
          unassigned_tasks: 1,
          workload_by_assignee: [],
        },
        reliability_and_ai: {
          window_hours: 24,
          workflow_total_runs: 6,
          workflow_success_rate_pct: 83.33,
          ai_total_executions: 3,
          ai_success_rate_pct: 100,
          ai_total_tokens: 450,
          estimated_ai_cost_usd: 0.00075,
          ai_cost_status: "ESTIMATED",
          api_request_count: 14,
          api_error_rate_pct: 0,
          api_avg_latency_ms: 12.5,
          api_p95_latency_ms: 24.0,
          open_dlq_jobs: 1,
          open_circuit_breakers: 0,
          error_events_24h: 2,
          automation_failures_24h: 1,
          metric_provenance: {
            workflow_success_rate_pct: "CALCULATED",
            estimated_ai_cost_usd: "ESTIMATED",
            api_p95_latency_ms: "CALCULATED",
            open_dlq_jobs: "MEASURED",
          },
        },
        recent_activities: [],
        period_comparison: { available: false, reason: "Select date range." },
        metric_definitions: {},
      })
      )
    );

    await act(async () => {
      root.render(
        <MemoryRouter>
          <DashboardPage />
        </MemoryRouter>
      );
    });
    expect(container.textContent).toContain("Executive Dashboard");
    expect(container.textContent).toContain("Operational Reliability & AI Telemetry");
    expect(container.textContent).toContain("450 tok");
    expect(container.textContent).toContain("$0.000750");
  });

  it("renders ReliabilityCenterPage with disabled retry button for non-idempotent DLQ jobs", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = String(input);
      if (url.includes("/reliability/overview")) {
        return Promise.resolve(
          mockJsonResponse({ dlq_by_status: { OPEN: 1 }, circuit_breakers_by_state: { OPEN: 1 }, errors_by_category: { TRANSIENT_TIMEOUT: 2 } })
        );
      }
      if (url.includes("/reliability/circuit-breakers")) {
        return Promise.resolve(
          mockJsonResponse({
            items: [
              {
                id: "cb-1",
                dependency_key: "sim_erp",
                state: "OPEN",
                failure_count: 3,
                success_count: 0,
                failure_threshold: 3,
                recovery_timeout_seconds: 30,
                last_failure_at: null,
                last_success_at: null,
                opened_at: new Date().toISOString(),
                last_error: "Downstream timeout",
                updated_at: new Date().toISOString(),
              },
            ],
          })
        );
      }
      if (url.includes("/reliability/dlq")) {
        return Promise.resolve(
          mockJsonResponse({
            items: [
              {
                id: "dlq-ni-1",
                correlation_id: "corr-1",
                source_module: "reliability_simulator",
                operation_name: "charge_invoice",
                dependency_key: "sim_payment",
                idempotency_key: "idem-ni-1",
                is_idempotent: false,
                payload_sha256: "a".repeat(64),
                payload_redacted_json: {},
                error_category: "INTERNAL_ERROR",
                last_error: "Non-idempotent failure",
                status: "OPEN",
                retry_count: 0,
                max_retries: 3,
                escalated: true,
                last_retried_at: null,
                resolved_at: null,
                resolved_by: null,
                created_at: new Date().toISOString(),
                updated_at: new Date().toISOString(),
              },
            ],
          })
        );
      }
      return Promise.resolve(mockJsonResponse({ items: [] }));
    });

    await act(async () => {
      root.render(
        <MemoryRouter>
          <ReliabilityCenterPage />
        </MemoryRouter>
      );
    });
    expect(container.textContent).toContain("Reliability & Error Handling Center");
    expect(container.textContent).toContain("NO (Retry Guarded)");
    const safeRetryBtn = Array.from(container.querySelectorAll("button")).find(
      (b) => b.textContent === "Safe Retry"
    );
    expect(safeRetryBtn).toBeDefined();
    expect(safeRetryBtn?.disabled).toBe(true);
  });

  it("renders ObservabilityPage, ReliabilityLabPage & ReportsPage honestly for UNKNOWN cost and trends", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = String(input);
      if (url.includes("/observability/summary")) {
        return Promise.resolve(
          mockJsonResponse({
            window_hours: 24,
            api: {
              window_hours: 24,
              total_requests: 2,
              error_count: 0,
              error_rate_pct: 0,
              provenance: "MEASURED",
              latency: { sample_count: 2, avg_ms: 11, min_ms: 10, max_ms: 12, p50_ms: 11, p95_ms: null, p99_ms: null, provenance: "CALCULATED" },
              endpoints: [],
            },
            workflows: { total_runs: 0, succeeded: 0, failed: 0, by_status: {}, success_rate_pct: null, provenance: "UNAVAILABLE" },
            ai_agents: {
              window_hours: 24,
              total_executions: 1,
              completed_executions: 1,
              failed_or_blocked_executions: 0,
              success_rate_pct: 100,
              success_rate_provenance: "CALCULATED",
              latency: { sample_count: 1, avg_ms: 20, min_ms: 20, max_ms: 20, p50_ms: 20, p95_ms: null, p99_ms: null, provenance: "CALCULATED" },
              tokens: { input_tokens: 100, output_tokens: 50, total_tokens: 150, provenance: "MEASURED" },
              estimated_cost: { status: "UNKNOWN", provenance: "UNAVAILABLE", estimated_cost_usd: null, note: "No pricing configured." },
              by_model: [],
            },
            mcp_tools: { total_executions: 0, by_status: {}, provenance: "MEASURED" },
            integrations: { connectors_by_health: {}, webhook_deliveries_by_status: {}, providers_by_health: {}, provenance: "MEASURED" },
            reliability: { dlq_by_status: {}, circuit_breakers_by_state: {}, error_events_in_window: 0, provenance: "MEASURED" },
            notifications: { deliveries_by_status: {}, provenance: "MEASURED" },
            metric_classification_legend: { UNAVAILABLE: "Never fabricated" },
          })
        );
      }
      if (url.includes("/reliability-lab/trends")) {
        return Promise.resolve(
          mockJsonResponse({
            suite_slug: null,
            point_count: 1,
            latest_recommendation: "PROMOTE",
            points: [
              {
                run_id: "r-1",
                suite_slug: "rl3-e2e-security-and-release-gate",
                target_ref: "nexora-s10",
                started_at: new Date().toISOString(),
                overall_score: 1.0,
                pass_rate: 1.0,
                release_gate_passed: true,
                release_recommendation: "PROMOTE",
                p95_latency_ms: 14.2,
                estimated_cost_usd: null,
              },
            ],
          })
        );
      }
      if (url.includes("/reports/")) {
        return Promise.resolve(
          mockJsonResponse({
            report_key: "reliability-and-ai",
            filters: {},
            summary: {},
            rows: [{ metric: "ai_total_tokens", value: 150, provenance: "MEASURED" }],
            metric_definitions: { ai_total_tokens: "Measured tokens" },
            unavailable_metrics: ["Financial ROI is UNAVAILABLE without verified revenue attribution."],
          })
        );
      }
      return Promise.resolve(mockJsonResponse({ items: [] }));
    });

    await act(async () => {
      root.render(<MemoryRouter><ObservabilityPage /></MemoryRouter>);
    });
    expect(container.textContent).toContain("Monitoring & Observability");
    expect(container.textContent).toContain("UNKNOWN");
    expect(container.textContent).toContain("p95/p99 require ≥5 samples");

    await act(async () => {
      root.render(<MemoryRouter><ReliabilityLabPage /></MemoryRouter>);
    });
    expect(container.textContent).toContain("Release-Gate Historical Trends (Latest: PROMOTE)");
    expect(container.textContent).toContain("rl3-e2e-security-and-release-gate");

    await act(async () => {
      root.render(<MemoryRouter><ReportsPage /></MemoryRouter>);
    });
    expect(container.textContent).toContain("Reliability & AI Telemetry Report");
    expect(container.textContent).toContain("Financial ROI is UNAVAILABLE");
  });

  it("renders AgentsPage Live Execution & Tool-Call Inspector with planned calls and PASS/BLOCKED status", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = String(input);
      if (url.includes("/agents/tools/catalog")) {
        return Promise.resolve(
          mockJsonResponse([
            {
              name: "crm_search_companies",
              description: "Search CRM",
              required_permission: "crm:read",
              requires_human_approval: false,
              timeout_seconds: 5,
              args_schema: {},
            },
          ])
        );
      }
      if (url.includes("/agents/executions")) {
        return Promise.resolve(
          mockJsonResponse([
            {
              id: "exec-live-1",
              organization_id: "org-1",
              workspace_id: "ws-1",
              agent_id: "ag-1",
              provider: "gemini",
              model_name: "gemini-3.5-flash-lite",
              execution_mode: "LIVE",
              status: "COMPLETED",
              input_text: "Find Solstice Aerospace",
              output_text: "Found Solstice Aerospace.",
              structured_output_json: null,
              error_message: null,
              rounds_used: 2,
              tool_calls_used: 1,
              input_tokens: 120,
              output_tokens: 35,
              duration_ms: 820,
              created_at: new Date().toISOString(),
              completed_at: new Date().toISOString(),
              steps: [
                {
                  id: "st-1",
                  step_index: 1,
                  step_type: "LLM_CALL",
                  tool_name: null,
                  status: "COMPLETED",
                  input_summary_json: { round: 1, provider: "gemini", model: "gemini-3.5-flash-lite" },
                  output_summary_json: {
                    planned_tools: ["crm_search_companies"],
                    planned_calls: [{ tool_name: "crm_search_companies", arguments: { search: "Solstice" } }],
                  },
                  error_message: null,
                  created_at: new Date().toISOString(),
                },
                {
                  id: "st-2",
                  step_index: 2,
                  step_type: "TOOL_CALL",
                  tool_name: "crm_search_companies",
                  status: "COMPLETED",
                  input_summary_json: { arguments: { search: "Solstice" } },
                  output_summary_json: { count: 1, keys: ["items"] },
                  error_message: null,
                  created_at: new Date().toISOString(),
                },
              ],
            },
          ])
        );
      }
      if (url.includes("/agents/multi-runs")) {
        return Promise.resolve(mockJsonResponse([]));
      }
      return Promise.resolve(
        mockJsonResponse([
          {
            id: "ag-1",
            organization_id: "org-1",
            workspace_id: "ws-1",
            name: "Gemini Live Agent",
            role_type: "GENERAL",
            description: "Live test",
            provider: "gemini",
            model_name: "gemini-3.5-flash-lite",
            prompt_template_id: null,
            system_instructions: "Use tools",
            allowed_tools: ["crm_search_companies"],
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
        <MemoryRouter>
          <AgentsPage />
        </MemoryRouter>
      );
    });
    expect(container.textContent).toContain("Live Execution & Tool-Call Inspector");
    expect(container.textContent).toContain("PASS (COMPLETED)");
    expect(container.textContent).toContain("gemini-3.5-flash-lite");
    expect(container.textContent).toContain("crm_search_companies");
    expect(container.textContent).toContain("exec-live-1");
  });
});
