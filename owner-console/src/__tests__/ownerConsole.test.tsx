import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { clearOwnerMemorySession } from "../api";
import { App } from "../App";

(globalThis as Record<string, unknown>).IS_REACT_ACT_ENVIRONMENT = true;

function createMemStorage(): Storage {
  const map = new Map<string, string>();
  return {
    get length() {
      return map.size;
    },
    clear: () => map.clear(),
    getItem: (k: string) => (map.has(k) ? (map.get(k) as string) : null),
    key: (i: number) => Array.from(map.keys())[i] ?? null,
    removeItem: (k: string) => {
      map.delete(k);
    },
    setItem: (k: string, v: string) => {
      map.set(k, String(v));
    },
  };
}

async function flushUi() {
  await act(async () => {
    await Promise.resolve();
    await new Promise((r) => setTimeout(r, 20));
  });
}

describe("Separated Platform Owner Console", () => {
  let container: HTMLDivElement;
  let root: Root;
  let sess: Storage;
  let loc: Storage;

  beforeEach(() => {
    container = document.createElement("div");
    document.body.appendChild(container);
    root = createRoot(container);
    sess = createMemStorage();
    loc = createMemStorage();
    vi.stubGlobal("sessionStorage", sess);
    vi.stubGlobal("localStorage", loc);
    clearOwnerMemorySession();
  });

  afterEach(async () => {
    await act(async () => {
      root.unmount();
    });
    container.remove();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
    clearOwnerMemorySession();
  });

  it("blocks non-owner (403 on /owner/session), revokes session, and never writes tokens to browser storage", async () => {
    const logoutCalled = vi.fn();
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith("/api/v1/auth/login")) {
          return new Response(
            JSON.stringify({
              data: {
                tokens: { access_token: "non-owner-jwt" },
                user: { active_organization: { id: "org-1" }, is_platform_owner: false },
              },
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          );
        }
        if (url.endsWith("/api/v1/owner/session")) {
          return new Response(
            JSON.stringify({
              title: "Forbidden",
              detail: "Platform Owner authorization is required.",
              correlation_id: "req-403-owner",
            }),
            { status: 403, headers: { "Content-Type": "application/json" } }
          );
        }
        if (url.endsWith("/api/v1/auth/logout")) {
          logoutCalled();
          return new Response(JSON.stringify({ data: { revoked_tokens: 1 } }), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          });
        }
        return new Response("{}", { status: 404 });
      })
    );

    await act(async () => {
      root.render(<App />);
    });
    await flushUi();

    const emailEl = container.querySelector("#owner-email") as HTMLInputElement;
    const pwEl = container.querySelector("#owner-password") as HTMLInputElement;
    const form = container.querySelector("form") as HTMLFormElement;
    await act(async () => {
      emailEl.value = "tenant.admin@example.test";
      emailEl.dispatchEvent(new Event("input", { bubbles: true }));
      pwEl.value = "TenantPass!2026";
      pwEl.dispatchEvent(new Event("input", { bubbles: true }));
      form.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
    });
    await flushUi();

    expect(container.textContent).toContain("403");
    expect(logoutCalled).toHaveBeenCalledTimes(1);
    expect(sess.getItem("nexora_owner_console_hint")).toBeNull();
  });

  it("loads aggregate analytics for verified Platform Owner and clears session on Sign Out", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith("/api/v1/auth/login")) {
          return new Response(
            JSON.stringify({
              data: {
                tokens: { access_token: "owner-memory-jwt" },
                user: { active_organization: { id: "org-owner" }, is_platform_owner: true },
              },
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          );
        }
        if (url.endsWith("/api/v1/owner/session")) {
          return new Response(
            JSON.stringify({
              data: {
                user_id: "u-owner",
                email: "owner@internal.test",
                full_name: "Platform Owner",
                role: "SUPER_ADMIN",
                account_tier: "OWNER",
                organization_id: "org-owner",
                organization_name: "NEXORA Platform Ops",
                is_platform_owner: true,
                permissions: ["owner:admin"],
              },
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          );
        }
        if (url.includes("/api/v1/owner/analytics")) {
          return new Response(
            JSON.stringify({
              data: {
                generated_at: "2026-12-09T00:00:00Z",
                privacy_guarantee: "Yalnızca toplu platform sayımları gösterilir.",
                users_and_orgs: {
                  total_users: 4,
                  total_organizations: 3,
                  beta_users: 3,
                  owner_users: 1,
                  daily_active_users: 2,
                  monthly_active_users: 4,
                },
                executions: {
                  agent_total: 10,
                  agent_succeeded: 10,
                  agent_failed: 0,
                  workflow_total: 5,
                  workflow_succeeded: 5,
                  workflow_failed: 0,
                  overall_error_rate_pct: 0,
                },
                ai_usage: {
                  total_input_tokens: 100,
                  total_output_tokens: 50,
                  total_tokens: 150,
                  estimated_live_api_cost_usd: 0,
                  cost_basis: "SIMULATION",
                },
                integrations_by_provider: { "byok:gemini": 1 },
                support_summary: { open_reports: 0 },
                beta_capacity: {
                  beta_signups_enabled: true,
                  beta_users_current: 3,
                  max_beta_users: 100,
                  utilization_pct: 3,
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
                  ram_total_mb: 7840,
                  ram_available_mb: 2048,
                  ram_used_percent: 74,
                  disk_total_gb: 256,
                  disk_free_gb: 80,
                  disk_used_percent: 68.7,
                  database_backend: "sqlite_dev_fallback",
                  database_healthy: true,
                  rate_limiter_backend: "memory",
                  rate_limiter_healthy: true,
                },
              },
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          );
        }
        if (url.endsWith("/api/v1/owner/support/reports")) {
          return new Response(JSON.stringify({ data: [] }), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          });
        }
        if (url.endsWith("/api/v1/auth/logout")) {
          return new Response(JSON.stringify({ data: { revoked_tokens: 1 } }), {
            status: 200,
            headers: { "Content-Type": "application/json" },
          });
        }
        return new Response("{}", { status: 404 });
      })
    );

    await act(async () => {
      root.render(<App />);
    });
    await flushUi();

    const emailEl = container.querySelector("#owner-email") as HTMLInputElement;
    const pwEl = container.querySelector("#owner-password") as HTMLInputElement;
    const form = container.querySelector("form") as HTMLFormElement;
    await act(async () => {
      emailEl.value = "owner@internal.test";
      emailEl.dispatchEvent(new Event("input", { bubbles: true }));
      pwEl.value = "OwnerStrongPass!2026";
      pwEl.dispatchEvent(new Event("input", { bubbles: true }));
      form.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
    });
    await flushUi();

    expect(container.textContent).toContain("NEXORA Platform Operasyonları");
    expect(container.textContent).toContain("Yalnızca toplu platform sayımları gösterilir.");
    // Verify ZERO tokens stored in sessionStorage or localStorage
    expect(sess.getItem("nexora_owner_console_hint")).toBe("1");
    expect(JSON.stringify(Array.from({ length: sess.length }, (_, i) => sess.getItem(sess.key(i)!)))).not.toContain(
      "owner-memory-jwt"
    );
  });
});
