import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AppShell } from "../app/AppShell";
import { ReliabilityLabPage } from "../modules/reliability_lab/ReliabilityLabPage";
import { SettingsPage } from "../modules/settings/SettingsPage";
import { EmptyState, ErrorBanner } from "../shared/components/StatusWidgets";
import { LocaleProvider } from "../shared/i18n/LocaleContext";

(globalThis as Record<string, unknown>).IS_REACT_ACT_ENVIRONMENT = true;

const MOCK_USER = {
  user_id: "u-admin",
  email: "admin@nexora.test",
  full_name: "Product Admin",
  active_organization: { id: "org-1", name: "Acme Corp", role: "TENANT_ADMIN" },
  organizations: [{ id: "org-1", name: "Acme Corp", role: "TENANT_ADMIN" }],
};
const MOCK_WORKSPACES = [{ id: "ws-1", name: "Core Ops", status: "ACTIVE" }];
const MOCK_ALLOW_ALL = () => true;
const MOCK_NOOP = vi.fn();

vi.mock("../app/AuthContext", () => ({
  useAuth: () => ({
    user: MOCK_USER,
    workspaces: MOCK_WORKSPACES,
    activeWorkspace: MOCK_WORKSPACES[0],
    executionMode: "SIMULATION",
    loading: false,
    hasPermission: MOCK_ALLOW_ALL,
    logout: MOCK_NOOP,
    switchOrganization: MOCK_NOOP,
    selectWorkspace: MOCK_NOOP,
  }),
}));

function mockJson(data: unknown, status = 200): Response {
  return new Response(
    JSON.stringify({ data, meta: { request_id: "req-pr", execution_mode: "SIMULATION" } }),
    { status, headers: { "Content-Type": "application/json" } }
  );
}

describe("Product Readiness: TR/EN Localization, System Info & Reliability Lab Release Gate", () => {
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
    if (root) {
      await act(async () => {
        root.unmount();
      });
    }
    container?.remove();
    vi.restoreAllMocks();
  });

  it("persists TR/EN language switch and displays live System Information in SettingsPage", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = String(input);
      if (url.includes("/health/live")) {
        return Promise.resolve(mockJson({ status: "alive", version: "0.12.0-stage12" }));
      }
      if (url.includes("/health/ready")) {
        return Promise.resolve(mockJson({ status: "ready", database_backend: "sqlite_dev_fallback" }));
      }
      if (url.includes("/system/environment")) {
        return Promise.resolve(
          mockJson({
            app_name: "NEXORA",
            app_version: "0.12.0-stage12",
            build_id: "0.12.0-local",
            app_env: "development",
            execution_mode: "SIMULATION",
            database_backend: "sqlite_dev_fallback",
            database_connected: true,
            backend_health: "HEALTHY",
            backend_host: "127.0.0.1",
            backend_port: 8000,
            api_base_url: "http://127.0.0.1:8000/api/v1",
            local_frontend_url: "http://localhost:5173",
            vault_algorithm: "AES-256-GCM",
            vault_key_version: "v1",
            rate_limiter_mode: "in_memory_single_process",
            cors_origins_count: 1,
            active_ai_provider: "gemini",
            active_ai_model: "gemini-3.5-flash-lite",
            gemini_configured: true,
            vector_store_backend: "sqlite_vector_store",
          })
        );
      }
      return Promise.resolve(mockJson([]));
    });

    await act(async () => {
      root.render(
        <LocaleProvider>
          <MemoryRouter initialEntries={["/settings"]}>
            <AppShell />
            <SettingsPage />
          </MemoryRouter>
        </LocaleProvider>
      );
    });

    expect(container.textContent).toContain("System Information & Local Runtime");
    expect(container.textContent).toContain("0.12.0-stage12");
    expect(container.textContent).toContain("0.12.0-local");
    expect(container.textContent).toContain("http://127.0.0.1:8000/api/v1");
    expect(container.textContent).toContain("http://localhost:5173");
    expect(container.textContent).toContain("gemini-3.5-flash-lite");

    // Click Turkish button -> persists in localStorage and translates sidebar + headings
    const trBtn = Array.from(container.querySelectorAll("button")).find(
      (b) => b.textContent?.includes("Türkçe (TR)")
    );
    expect(trBtn).toBeDefined();
    await act(async () => {
      trBtn!.click();
    });

    expect(window.localStorage.getItem("nexora_locale")).toBe("tr");
    expect(document.documentElement.lang).toBe("tr");
    expect(container.textContent).toContain("Yönetici Paneli");
    expect(container.textContent).toContain("Sistem Bilgisi ve Yerel Çalışma Ortamı");
    expect(container.textContent).toContain("Hesap, Ekip ve Sistem Ayarları");
  });

  it("renders Release Gate Summary separating SIMULATION and LIVE Gemini tracks", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = String(input);
      if (url.includes("/reliability-lab/release-gate")) {
        return Promise.resolve(
          mockJson({
            organization_id: "org-1",
            app_version: "0.12.0-stage12",
            execution_mode: "SIMULATION",
            decision: "PROMOTE",
            total_required_suites: 4,
            executed_suites: 4,
            not_tested_suites: 0,
            suites: [
              {
                suite_slug: "rl1-security-and-safety",
                status: "PASS",
                executed: true,
                run_id: "run-sim-1",
                report_sha256: "a".repeat(64),
                overall_score: 1.0,
                pass_rate: 1.0,
                release_recommendation: "PROMOTE",
              },
            ],
            live_provider_gate: {
              execution_mode: "LIVE",
              provider_configured: true,
              configured_model: "gemini-3.5-flash-lite",
              decision: "PROMOTE",
              suites: [
                {
                  suite_slug: "rl-gemini-live-acceptance",
                  status: "PASS",
                  executed: true,
                  run_id: "run-live-1",
                  report_sha256: "b".repeat(64),
                  overall_score: 1.0,
                  pass_rate: 1.0,
                  release_recommendation: "PROMOTE",
                },
              ],
            },
          })
        );
      }
      if (url.includes("/reliability-lab/trends")) {
        return Promise.resolve(mockJson({ suite_slug: null, point_count: 0, latest_recommendation: "PROMOTE", points: [] }));
      }
      return Promise.resolve(mockJson({ items: [] }));
    });

    await act(async () => {
      root.render(
        <LocaleProvider>
          <MemoryRouter>
            <ReliabilityLabPage />
          </MemoryRouter>
        </LocaleProvider>
      );
    });

    expect(container.textContent).toContain("Release Gate Summary");
    expect(container.textContent).toContain("Offline Simulation Release Gate");
    expect(container.textContent).toContain("Live Gemini Function Calling Gate");
    expect(container.textContent).toContain("SIMULATION: PROMOTE");
    expect(container.textContent).toContain("LIVE: PROMOTE");
    expect(container.textContent).toContain("rl-gemini-live-acceptance");
  });

  it("renders actionable guidance on ErrorBanner and EmptyState in Turkish", async () => {
    window.localStorage.setItem("nexora_locale", "tr");
    await act(async () => {
      root.render(
        <LocaleProvider>
          <ErrorBanner error="403 Forbidden: role lacks permission" />
          <EmptyState title="Kayıt bulunamadı" description="Henüz şirket eklenmedi." />
        </LocaleProvider>
      );
    });
    expect(container.textContent).toContain("Önerilen sonraki adım:");
    expect(container.textContent).toContain("Tenant Admin");
    expect(container.textContent).toContain("oluşturma formunu kullanın");
  });
});
