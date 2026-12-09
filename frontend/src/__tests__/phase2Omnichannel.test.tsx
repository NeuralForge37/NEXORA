// @vitest-environment jsdom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { InboxPage } from "../modules/inbox/InboxPage";
import { SettingsPage } from "../modules/settings/SettingsPage";
import { WorkflowsPage } from "../modules/workflows/WorkflowsPage";
import { LocaleProvider } from "../shared/i18n/LocaleContext";
import { ThemeProvider } from "../shared/theme/ThemeContext";

const mockAuthState = {
  user: {
    user_id: "owner-1",
    email: "owner@nexora.test",
    full_name: "Owner Admin",
    organization_id: "org-1",
    organization_name: "NEXORA Demo Co",
    active_organization: {
      id: "org-1",
      name: "NEXORA Demo Co",
      slug: "nexora-demo",
      role: "SUPER_ADMIN",
      status: "ACTIVE",
    },
    organizations: [],
    role: "SUPER_ADMIN",
    account_tier: "OWNER",
    is_platform_owner: true,
    permissions: [
      "notifications:read",
      "notifications:write",
      "agents:read",
      "agents:run",
      "byok:read",
      "byok:manage",
      "system:read",
      "users:read",
      "workflows:read",
      "workflows:write",
      "workflows:publish",
      "workflows:execute",
    ],
    memberships: [],
  },
  workspaces: [{ id: "ws-1", name: "Operations", slug: "ops", organization_id: "org-1" }],
  activeWorkspace: { id: "ws-1", name: "Operations", slug: "ops", organization_id: "org-1" },
  isAuthenticated: true,
  hasPermission: (perm: string) => mockAuthState.user.permissions.includes(perm),
  switchOrganization: vi.fn(),
  selectWorkspace: vi.fn(),
  logout: vi.fn(),
};

vi.mock("../app/AuthContext", () => ({
  useAuth: () => mockAuthState,
}));

async function flush() {
  await act(async () => {
    await new Promise((r) => setTimeout(r, 30));
  });
}

describe("Phase 2 Omnichannel Inbox, NVIDIA NIM BYOK & 10 Business Workflow Templates", () => {
  let container: HTMLDivElement;
  let root: Root;

  beforeEach(() => {
    const store = new Map<string, string>();
    Object.defineProperty(window, "localStorage", {
      configurable: true,
      value: {
        getItem: (k: string) => store.get(k) ?? null,
        setItem: (k: string, v: string) => store.set(k, v),
        removeItem: (k: string) => store.delete(k),
        clear: () => store.clear(),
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

  it("Unified Inbox honestly shows disconnected channel guidance with zero fake conversations", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/inbox/channels")) {
        return new Response(
          JSON.stringify({
            channels: [
              {
                channel: "WHATSAPP",
                display_name: "WhatsApp Business Cloud API",
                setup_route: "/whatsapp",
                connected: false,
                status: "NOT_CONNECTED",
                count: 0,
                mode: "NOT_CONNECTED",
              },
              {
                channel: "TELEGRAM",
                display_name: "Telegram Bot",
                setup_route: "/integrations",
                connected: false,
                status: "NOT_CONNECTED",
                count: 0,
                mode: "NOT_CONNECTED",
              },
              {
                channel: "GMAIL",
                display_name: "Gmail / Google Workspace",
                setup_route: "/integrations",
                connected: false,
                status: "NOT_CONNECTED",
                count: 0,
                mode: "NOT_CONNECTED",
              },
              {
                channel: "WEB_CHAT",
                display_name: "NEXORA Web Chat",
                setup_route: "/inbox",
                connected: true,
                status: "READY",
                count: 0,
                mode: "LOCAL",
              },
            ],
          }),
          { status: 200 }
        );
      }
      if (url.includes("/inbox/conversations")) {
        return new Response(JSON.stringify([]), { status: 200 });
      }
      return new Response(JSON.stringify({ data: [] }), { status: 200 });
    });

    await act(async () => {
      root.render(
        <ThemeProvider>
          <LocaleProvider>
            <MemoryRouter>
              <InboxPage />
            </MemoryRouter>
          </LocaleProvider>
        </ThemeProvider>
      );
    });
    await flush();

    expect(container.textContent).toMatch(/Unified Omnichannel Inbox|Birleşik Çok Kanallı Gelen Kutusu/i);
    expect(container.textContent).toMatch(/Connect Channel|Kanalı Bağla/i);
    expect(container.textContent).toMatch(/No customer conversations yet|Henüz müşteri konuşması bulunmuyor/i);
  });

  it("Settings BYOK displays NVIDIA NIM capability metadata and Base URL input when selected", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/health/live")) {
        return new Response(JSON.stringify({ data: { status: "alive", version: "0.12.0" } }), { status: 200 });
      }
      if (url.includes("/health/ready")) {
        return new Response(JSON.stringify({ data: { status: "ready", database_backend: "sqlite" } }), { status: 200 });
      }
      if (url.includes("/byok/providers")) {
        return new Response(
          JSON.stringify({
            data: [
              {
                provider: "nvidia_nim",
                display_name: "NVIDIA NIM (OpenAI-Compatible)",
                support_status: "BYOK_READY",
                supported_models: ["meta/llama-3.3-70b-instruct"],
                default_model: "meta/llama-3.3-70b-instruct",
                requires_api_key: true,
                default_base_url: "https://integrate.api.nvidia.com/v1",
                supports_tool_calling: true,
                supports_structured_output: true,
                supports_streaming: false,
                context_window_hint: "128k tokens",
                notes: "NVIDIA NIM",
              },
            ],
          }),
          { status: 200 }
        );
      }
      if (url.includes("/byok/credentials") || url.includes("/organizations/members")) {
        return new Response(JSON.stringify({ data: [] }), { status: 200 });
      }
      return new Response(JSON.stringify({ data: { items: [], metrics: [] } }), { status: 200 });
    });

    await act(async () => {
      root.render(
        <ThemeProvider>
          <LocaleProvider>
            <MemoryRouter>
              <SettingsPage />
            </MemoryRouter>
          </LocaleProvider>
        </ThemeProvider>
      );
    });
    await flush();

    expect(container.textContent).toContain("NVIDIA NIM (OpenAI-Compatible): BYOK_READY");
    expect(container.textContent).toContain("128k tokens");

    const select = container.querySelector('select[aria-label="BYOK Provider"]') as HTMLSelectElement;
    expect(select).not.toBeNull();
    await act(async () => {
      const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "value")?.set;
      setter?.call(select, "nvidia_nim");
      select.dispatchEvent(new Event("change", { bubbles: true }));
    });

    const baseUrlInput = container.querySelector('input[aria-label="BYOK Base URL"]') as HTMLInputElement;
    expect(baseUrlInput).not.toBeNull();
    expect(baseUrlInput.value).toBe("https://integrate.api.nvidia.com/v1");
  });

  it("WorkflowsPage renders Ready-to-Use Business Templates and loads template nodes into builder", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/workflows/templates")) {
        return new Response(
          JSON.stringify({
            data: [
              {
                id: "tpl-whatsapp-ai-support",
                slug: "whatsapp-ai-customer-support",
                category: "Customer Support",
                trigger_type: "WEBHOOK",
                required_channels: ["WHATSAPP"],
                missing_channels: ["WHATSAPP"],
                setup_status: "NEEDS_CHANNEL_SETUP",
                setup_wizard_steps: [{ channel: "WHATSAPP", route: "/whatsapp", connected: false }],
                title_en: "WhatsApp AI Customer Q&A (Approval-Gated)",
                title_tr: "WhatsApp Müşteri Sorularını AI ile Yanıtlama",
                description_en: "Search RAG knowledge and pause for approval.",
                description_tr: "Bilgi tabanında arar ve insan onayı bekler.",
                steps: [
                  { step_id: "search_kb", action_type: "rag_retrieve_knowledge", config: {} },
                  { step_id: "approve_reply", action_type: "human_approval_gate", config: {} },
                ],
              },
            ],
          }),
          { status: 200 }
        );
      }
      return new Response(JSON.stringify({ data: [] }), { status: 200 });
    });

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
    await flush();

    expect(container.textContent).toMatch(/WhatsApp AI Customer Q&A|WhatsApp Müşteri Sorularını AI ile Yanıtlama/i);
    expect(container.textContent).toMatch(/Setup WHATSAPP|WHATSAPP Kur/i);

    const loadBtn = Array.from(container.querySelectorAll("button")).find((b) =>
      /Load into Builder|Editöre Yükle/i.test(b.textContent ?? "")
    );
    expect(loadBtn).toBeDefined();
    await act(async () => {
      loadBtn?.click();
    });
    expect(container.textContent).toMatch(/Loaded business template|işletme şablonu/i);
  });
});
