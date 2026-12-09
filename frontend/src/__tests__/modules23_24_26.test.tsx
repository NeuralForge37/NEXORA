import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { DocsOnboardingPage } from "../modules/docs_onboarding/DocsOnboardingPage";
import { SettingsPage } from "../modules/settings/SettingsPage";
import { TrainingAcademyPage } from "../modules/training/TrainingAcademyPage";
import { LocaleProvider } from "../shared/i18n/LocaleContext";

(globalThis as Record<string, unknown>).IS_REACT_ACT_ENVIRONMENT = true;

const MOCK_USER = {
  user_id: "u-admin",
  email: "admin@nexora.test",
  full_name: "Gap Closure Admin",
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
    JSON.stringify({ data, meta: { request_id: "req-m232426", execution_mode: "LIVE" } }),
    { status, headers: { "Content-Type": "application/json" } }
  );
}

describe("Modules 23, 24 & 26 UI Verification (Feature Flags, Docs/Onboarding & AI Academy)", () => {
  let container: HTMLDivElement;
  let root: Root;

  beforeEach(() => {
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
    vi.restoreAllMocks();
  });

  it("renders Module 23 Feature Flags in SettingsPage and handles admin toggle", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation((input, init) => {
      const url = String(input);
      if (url.includes("/system/feature-flags/ai_live_gemini_enabled") && init?.method === "PUT") {
        return Promise.resolve(
          mockJson({
            id: "ff-1",
            flag_key: "ai_live_gemini_enabled",
            label: "Live Gemini Execution Opt-In",
            description: "Opt-in flag",
            is_enabled: true,
            environment_scope: "ALL",
            updated_by: "u-admin",
            updated_at: new Date().toISOString(),
          })
        );
      }
      if (url.includes("/system/feature-flags")) {
        return Promise.resolve(
          mockJson({
            items: [
              {
                id: "ff-1",
                flag_key: "ai_live_gemini_enabled",
                label: "Live Gemini Execution Opt-In",
                description: "Opt-in flag",
                is_enabled: false,
                environment_scope: "ALL",
                updated_by: null,
                updated_at: new Date().toISOString(),
              },
            ],
          })
        );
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
            vault_algorithm: "AES-256-GCM",
            vault_key_version: "v1",
            rate_limiter_mode: "in_memory_single_process",
            cors_origins_count: 1,
          })
        );
      }
      if (url.includes("/health/live")) return Promise.resolve(mockJson({ status: "alive" }));
      if (url.includes("/health/ready")) return Promise.resolve(mockJson({ status: "ready" }));
      return Promise.resolve(mockJson([]));
    });

    await act(async () => {
      root.render(
        <LocaleProvider>
          <MemoryRouter>
            <SettingsPage />
          </MemoryRouter>
        </LocaleProvider>
      );
    });

    expect(container.textContent).toContain("Environment Feature Flags (Module 23)");
    expect(container.textContent).toContain("Live Gemini Execution Opt-In");

    const enableBtn = Array.from(container.querySelectorAll("button")).find(
      (b) => b.textContent === "Enable"
    );
    expect(enableBtn).toBeDefined();
    await act(async () => {
      enableBtn!.click();
    });
    expect(fetchSpy).toHaveBeenCalledWith(
      expect.stringContaining("/system/feature-flags/ai_live_gemini_enabled"),
      expect.objectContaining({ method: "PUT" })
    );
  });

  it("renders Module 24 Docs & Onboarding checklist and curated guides", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = String(input);
      if (url.includes("/onboarding/checklist")) {
        return Promise.resolve(
          mockJson({
            total_steps: 6,
            completed_steps: 2,
            completion_pct: 33.3,
            items: [
              {
                id: "st-1",
                step_key: "create_workspace",
                title: "Verify or Create Operational Workspace",
                category: "Foundation",
                description: "Create an operational workspace.",
                route_path: "/workspaces",
                is_completed: true,
                completed_by: "u-admin",
                completed_at: new Date().toISOString(),
                notes: "",
                sort_order: 1,
              },
            ],
          })
        );
      }
      return Promise.resolve(
        mockJson({
          total: 1,
          items: [
            {
              slug: "security-and-hitl-governance",
              title: "Secrets Vault, HITL Approvals & Hash-Chained Audit Trail",
              category: "Security",
              audience: "ADMIN",
              summary: "Security governance guide",
              doc_ref: "SECURITY_STANDARDS.md",
              body_markdown: "AES-256-GCM Vault details.",
            },
          ],
        })
      );
    });

    await act(async () => {
      root.render(
        <LocaleProvider>
          <MemoryRouter>
            <DocsOnboardingPage />
          </MemoryRouter>
        </LocaleProvider>
      );
    });

    expect(container.textContent).toContain("Documentation Hub & Onboarding Checklist");
    expect(container.textContent).toContain("2 / 6 (33.3%)");
    expect(container.textContent).toContain("Secrets Vault, HITL Approvals");
  });

  it("renders Module 26 AI Adoption & Training Academy metrics and modules", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = String(input);
      if (url.includes("/training/adoption-summary")) {
        return Promise.resolve(
          mockJson({
            organization_id: "org-1",
            active_members: 4,
            total_modules: 4,
            mandatory_modules: 3,
            user_completed_modules: 2,
            user_completion_pct: 50.0,
            user_mandatory_completed: 2,
            org_adoption_pct: 37.5,
            departments: [
              {
                department: "Engineering",
                active_learners: 2,
                completed_modules: 4,
                adoption_pct: 50.0,
              },
            ],
          })
        );
      }
      return Promise.resolve(
        mockJson({
          total: 1,
          items: [
            {
              id: "tm-1",
              slug: "ai-governance-and-pii-safety",
              title: "AI Governance, PII Protection & Secrets Hygiene",
              category: "Security & Privacy",
              difficulty: "FOUNDATION",
              estimated_minutes: 15,
              summary: "Learn tenant isolation and PII boundaries.",
              content_markdown: "Never send PII to free tier.",
              key_takeaways: ["Zero customer PII on Gemini Free Tier"],
              is_mandatory: true,
              is_builtin: true,
              user_status: "COMPLETED",
              user_score_pct: 100,
              user_department: "Engineering",
              user_completed_at: new Date().toISOString(),
            },
          ],
        })
      );
    });

    await act(async () => {
      root.render(
        <LocaleProvider>
          <MemoryRouter>
            <TrainingAcademyPage />
          </MemoryRouter>
        </LocaleProvider>
      );
    });

    expect(container.textContent).toContain("AI Adoption & Governance Academy");
    expect(container.textContent).toContain("37.5%");
    expect(container.textContent).toContain("AI Governance, PII Protection & Secrets Hygiene");
    expect(container.textContent).toContain("Engineering");
  });
});
