import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { LoginPage } from "../modules/auth/LoginPage";
import { MarketplacePage } from "../modules/marketplace/MarketplacePage";
import { OwnerConsolePage } from "../modules/owner_admin/OwnerConsolePage";
import { SettingsPage } from "../modules/settings/SettingsPage";
import { SupportPage } from "../modules/support/SupportPage";
import { LocaleProvider } from "../shared/i18n/LocaleContext";

(globalThis as Record<string, unknown>).IS_REACT_ACT_ENVIRONMENT = true;

const mockApiRequest = vi.fn();
const mockAuthState = {
  user: {
    user_id: "u-owner",
    email: "owner@nexora.test",
    full_name: "Platform Owner",
    status: "ACTIVE",
    account_tier: "OWNER",
    auth_provider: "password",
    email_verified: true,
    is_platform_owner: true,
    is_beta_user: false,
    active_organization: {
      id: "org-1",
      name: "Owner HQ",
      slug: "owner-hq",
      role: "SUPER_ADMIN",
      status: "ACTIVE",
    },
    organizations: [],
    permissions: [
      "users:read",
      "users:manage",
      "system:read",
      "system:admin",
      "byok:read",
      "byok:manage",
      "support:read",
      "support:write",
      "owner:admin",
      "marketplace:read",
      "integrations:register",
      "integrations:approve",
      "integrations:disable",
      "providers:manage",
    ],
  },
  activeWorkspace: { id: "ws-1", name: "General" },
  hasPermission: (perm: string) => mockAuthState.user.permissions.includes(perm),
  login: vi.fn(),
  establishSession: vi.fn(),
};

vi.mock("../app/AuthContext", () => ({
  useAuth: () => mockAuthState,
}));

vi.mock("../shared/api/client", () => ({
  apiRequest: (...args: unknown[]) => mockApiRequest(...args),
  ApiError: class ApiError extends Error {
    status: number;
    constructor(message: string, status = 400) {
      super(message);
      this.status = status;
    }
  },
}));

async function flushUi() {
  await act(async () => {
    await Promise.resolve();
    await new Promise((r) => setTimeout(r, 15));
  });
}

describe("Free Beta Readiness & Owner Full Access UI", () => {
  let container: HTMLDivElement;
  let root: Root;

  beforeEach(() => {
    mockApiRequest.mockReset();
    mockAuthState.user.is_platform_owner = true;
    mockAuthState.user.is_beta_user = false;
    const store: Record<string, string> = {};
    Object.defineProperty(window, "localStorage", {
      configurable: true,
      value: {
        getItem: (k: string) => (k in store ? store[k] : null),
        setItem: (k: string, v: string) => {
          store[k] = String(v);
        },
        removeItem: (k: string) => {
          delete store[k];
        },
        clear: () => {
          Object.keys(store).forEach((k) => delete store[k]);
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
  });

  it("renders Google PKCE sign-in alongside password sign-in on LoginPage", async () => {
    mockApiRequest.mockResolvedValueOnce({
      data: {
        provider: "google",
        configured: false,
        beta_mode_enabled: false,
        redirect_uri: "http://localhost:5173/auth/google/callback",
        pkce_required: true,
        state_and_nonce_enforced: true,
        verification_status: "NOT_CONFIGURED",
      },
      meta: { execution_mode: "SIMULATION", request_id: "r1", timestamp: "" },
    });

    await act(async () => {
      root.render(
        <MemoryRouter>
          <LocaleProvider>
            <LoginPage />
          </LocaleProvider>
        </MemoryRouter>
      );
    });
    await flushUi();

    expect(container.textContent).toContain("Continue with Google (PKCE)");
    expect(container.textContent).toContain("Work Email");
    expect(container.textContent).toContain("Google OAuth is not configured on this local server");
  });

  it("renders BYOK AI Provider Keys and Usage Quotas in SettingsPage and tests key explicitly", async () => {
    mockApiRequest.mockImplementation(async (path: string, opts?: { method?: string }) => {
      if (path === "/health/live") return { data: { status: "alive", version: "0.12.0" }, meta: {} };
      if (path === "/health/ready") return { data: { status: "ready", database_backend: "sqlite_dev_fallback" }, meta: {} };
      if (path === "/organizations/members") return { data: [], meta: {} };
      if (path === "/system/environment") {
        return {
          data: {
            app_name: "NEXORA",
            app_version: "0.12.0",
            app_env: "development",
            execution_mode: "SIMULATION",
            database_backend: "sqlite_dev_fallback",
            database_connected: true,
            vault_algorithm: "AES-256-GCM",
            vault_key_version: "v1",
            rate_limiter_mode: "in_memory_single_process",
            cors_origins_count: 1,
          },
          meta: {},
        };
      }
      if (path === "/system/feature-flags") return { data: { items: [] }, meta: {} };
      if (path === "/byok/providers") {
        return {
          data: [
            { provider: "gemini", display_name: "Google Gemini", support_status: "SUPPORTED", supported_models: ["gemini-2.5-flash"], default_model: "gemini-2.5-flash", requires_api_key: true, notes: "" },
            { provider: "openai", display_name: "OpenAI", support_status: "NOT_SUPPORTED_YET", supported_models: [], default_model: null, requires_api_key: true, notes: "" },
          ],
          meta: {},
        };
      }
      if (path === "/byok/credentials" && (!opts || opts.method !== "POST")) {
        return {
          data: [
            {
              id: "cred-1",
              organization_id: "org-1",
              workspace_id: null,
              provider: "gemini",
              label: "Primary Gemini",
              model_name: "gemini-2.5-flash",
              masked_preview: "AIza***1234",
              status: "ACTIVE",
              is_default: true,
              last_tested_at: null,
              last_test_status: "NOT_TESTED",
              last_test_message: null,
              created_at: "",
              updated_at: "",
            },
          ],
          meta: {},
        };
      }
      if (path === "/byok/credentials/cred-1/test") {
        return { data: { ok: true, test_status: "VERIFIED", message: "Verified Gemini key." }, meta: {} };
      }
      if (path === "/usage/me") {
        return {
          data: {
            usage_date: "2026-12-08",
            account_tier: "OWNER",
            is_platform_owner: true,
            beta_quotas_enforced: false,
            active_concurrent_executions: 0,
            max_concurrent_executions: null,
            physical_safety_limits: { max_execution_seconds: 60 },
            metrics: [
              { metric_key: "agent_runs", user_used_today: 3, user_daily_limit: null, org_used_today: 3, org_daily_limit: null, exempt: true },
            ],
            byok_notice: "BYOK costs belong to your own provider account.",
          },
          meta: {},
        };
      }
      return { data: {}, meta: {} };
    });

    await act(async () => {
      root.render(
        <MemoryRouter>
          <LocaleProvider>
            <SettingsPage />
          </LocaleProvider>
        </MemoryRouter>
      );
    });
    await flushUi();

    expect(container.textContent).toContain("OWNER FULL ACCESS");
    expect(container.textContent).toContain("AIza***1234");
    expect(container.textContent).toContain("OpenAI: NOT_SUPPORTED_YET");

    const testBtn = Array.from(container.querySelectorAll("button")).find((b) =>
      b.textContent?.includes("Test Connection")
    );
    expect(testBtn).toBeTruthy();
    await act(async () => {
      testBtn!.click();
    });
    await flushUi();
    expect(mockApiRequest).toHaveBeenCalledWith(
      "/byok/credentials/cred-1/test",
      expect.objectContaining({ method: "POST" })
    );
  });

  it("blocks non-owners on OwnerConsolePage and displays real aggregates for Platform Owner", async () => {
    mockAuthState.user.is_platform_owner = false;
    await act(async () => {
      root.render(
        <MemoryRouter>
          <LocaleProvider>
            <OwnerConsolePage />
          </LocaleProvider>
        </MemoryRouter>
      );
    });
    await flushUi();
    expect(container.textContent).toContain("strictly restricted to server-authorized Platform Owner");

    mockAuthState.user.is_platform_owner = true;
    mockApiRequest.mockImplementation(async (path: string) => {
      if (path.startsWith("/owner/analytics")) {
        return {
          data: {
            generated_at: "2026-12-08T20:00:00Z",
            privacy_guarantee: "Aggregate platform counts only.",
            users_and_orgs: {
              total_users: 5,
              total_organizations: 4,
              beta_users: 3,
              owner_users: 1,
              daily_active_users: 4,
              monthly_active_users: 5,
              registrations_over_time: [],
            },
            executions: {
              agent_total: 12,
              agent_succeeded: 11,
              agent_failed: 1,
              workflow_total: 4,
              workflow_succeeded: 4,
              workflow_failed: 0,
              overall_error_rate_pct: 6.25,
            },
            ai_usage: {
              total_input_tokens: 1000,
              total_output_tokens: 500,
              total_tokens: 1500,
              estimated_live_api_cost_usd: 0.0012,
              cost_basis: "LIVE only",
            },
            integrations_by_provider: { "byok:gemini": 2 },
            support_summary: { open_reports: 1 },
            beta_capacity: {
              beta_signups_enabled: true,
              beta_users_current: 3,
              max_beta_users: 100,
              utilization_pct: 3.0,
              limits: {
                beta_signups_enabled: true,
                max_beta_users: 100,
                max_beta_organizations: 100,
                user_daily_agent_runs: 25,
                org_daily_agent_runs: 60,
                user_daily_workflow_runs: 20,
                org_daily_workflow_runs: 50,
                user_daily_ai_requests: 40,
                max_concurrent_executions: 2,
                max_execution_seconds: 60,
                max_upload_bytes: 524288,
                max_workflow_steps: 25,
                updated_by: null,
                updated_at: "",
              },
            },
            system_health: {
              os: "Windows",
              python_version: "3.12.16",
              cpu_count: 8,
              cpu_load_avg: null,
              ram_total_mb: 7840,
              ram_available_mb: 2048,
              ram_used_percent: 74,
              disk_total_gb: 256,
              disk_free_gb: 80,
              disk_used_percent: 68.7,
              worker_pid: 1234,
              worker_uptime_seconds: 120,
              database_backend: "sqlite_dev_fallback",
              database_healthy: true,
              rate_limiter_backend: "memory",
              rate_limiter_healthy: true,
            },
          },
          meta: {},
        };
      }
      if (path === "/owner/support/reports") return { data: [], meta: {} };
      return { data: {}, meta: {} };
    });

    await act(async () => {
      root.render(
        <MemoryRouter>
          <LocaleProvider>
            <OwnerConsolePage />
          </LocaleProvider>
        </MemoryRouter>
      );
    });
    await flushUi();
    expect(container.textContent).toContain("Aggregate platform counts only");
    expect(container.textContent).toContain("byok:gemini");
  });

  it("displays system status on SupportPage and disconnect action on MarketplacePage", async () => {
    mockApiRequest.mockImplementation(async (path: string) => {
      if (path.startsWith("/support/status")) {
        return {
          data: {
            overall_status: "OPERATIONAL",
            components: [{ name: "API Core", status: "OPERATIONAL" }],
            troubleshooting: [{ code: "BYOK", title: "Add Gemini BYOK key", guidance: "Go to Settings." }],
          },
          meta: {},
        };
      }
      if (path === "/support/reports") return { data: [], meta: {} };
      if (path.startsWith("/marketplace/catalog")) return { data: [], meta: {} };
      if (path === "/marketplace/providers") {
        return {
          data: [
            {
              id: "prov-1",
              organization_id: "org-1",
              workspace_id: null,
              provider_key: "n8n",
              name: "Demo n8n",
              slug: "demo-n8n",
              environment_mode: "SIMULATION",
              approval_status: "APPROVED",
              status: "APPROVED",
              config: {},
              vault_secret_id: null,
              last_health_status: "SIMULATION",
              last_error_summary: null,
              approved_by: null,
              created_at: "",
              updated_at: "",
            },
          ],
          meta: {},
        };
      }
      return { data: { disconnected: true }, meta: {} };
    });

    await act(async () => {
      root.render(
        <MemoryRouter>
          <LocaleProvider>
            <SupportPage />
          </LocaleProvider>
        </MemoryRouter>
      );
    });
    await flushUi();
    expect(container.textContent).toContain("OPERATIONAL");
    expect(container.textContent).toContain("Add Gemini BYOK key");

    await act(async () => {
      root.render(
        <MemoryRouter>
          <LocaleProvider>
            <MarketplacePage />
          </LocaleProvider>
        </MemoryRouter>
      );
    });
    await flushUi();
    const discBtn = Array.from(container.querySelectorAll("button")).find((b) =>
      b.textContent?.includes("Disconnect & Revoke")
    );
    expect(discBtn).toBeTruthy();
    await act(async () => {
      discBtn!.click();
    });
    await flushUi();
    expect(mockApiRequest).toHaveBeenCalledWith(
      "/marketplace/providers/prov-1?revoke_secret=true",
      expect.objectContaining({ method: "DELETE" })
    );
  });
});
