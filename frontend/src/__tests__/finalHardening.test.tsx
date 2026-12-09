import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider, useAuth } from "../app/AuthContext";
import { apiRequest } from "../shared/api/client";

(globalThis as Record<string, unknown>).IS_REACT_ACT_ENVIRONMENT = true;

function createMemoryStorage(): Storage {
  const store = new Map<string, string>();
  return {
    get length() {
      return store.size;
    },
    clear() {
      store.clear();
    },
    getItem(key: string) {
      return store.has(key) ? (store.get(key) as string) : null;
    },
    key(index: number) {
      return Array.from(store.keys())[index] ?? null;
    },
    removeItem(key: string) {
      store.delete(key);
    },
    setItem(key: string, value: string) {
      store.set(key, String(value));
    },
  };
}

function AuthProbe() {
  const { isAuthenticated, isLoading, user, login, logout } = useAuth();
  return (
    <div>
      <span data-testid="auth-status">
        {isLoading ? "loading" : isAuthenticated ? `authed:${user?.email}` : "anon"}
      </span>
      <button
        type="button"
        data-testid="btn-login"
        onClick={() => void login("owner@nexora.test", "StrongPass!2026")}
      >
        Login
      </button>
      <button type="button" data-testid="btn-logout" onClick={() => void logout()}>
        Logout
      </button>
    </div>
  );
}

describe("Final Hardening — HttpOnly Cookie-Only Auth & Accept-Language Header", () => {
  let container: HTMLDivElement;
  let root: Root;
  let sessionMem: Storage;
  let localMem: Storage;

  beforeEach(() => {
    container = document.createElement("div");
    document.body.appendChild(container);
    root = createRoot(container);
    sessionMem = createMemoryStorage();
    localMem = createMemoryStorage();
    vi.stubGlobal("sessionStorage", sessionMem);
    vi.stubGlobal("localStorage", localMem);
  });

  afterEach(async () => {
    await act(async () => {
      root.unmount();
    });
    container.remove();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("purges legacy sessionStorage keys, never writes tokens to storage, and hydrates via HttpOnly cookie refresh", async () => {
    // Seed legacy JS-readable sessionStorage key that MUST be purged on boot
    sessionMem.setItem(
      "nexora_stage2_session",
      JSON.stringify({ access_token: "leaked-old", refresh_token: "leaked-refresh" })
    );
    sessionMem.setItem(
      "nexora_session_meta",
      JSON.stringify({ has_session: true, organization_id: "org-1", workspace_id: "ws-1" })
    );

    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/api/v1/auth/refresh")) {
        expect(init?.credentials).toBe("include");
        expect(String(init?.body ?? "{}")).not.toContain("refresh_token");
        return new Response(
          JSON.stringify({
            meta: { request_id: "r1", execution_mode: "LOCAL", timestamp: "2026-12-09T00:00:00Z" },
            data: {
              access_token: "fresh-memory-only-jwt",
              token_type: "bearer",
              expires_in: 900,
              organization_id: "org-1",
            },
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.endsWith("/api/v1/auth/me")) {
        return new Response(
          JSON.stringify({
            meta: { request_id: "r2", execution_mode: "LOCAL", timestamp: "2026-12-09T00:00:00Z" },
            data: {
              user_id: "u1",
              email: "owner@nexora.test",
              full_name: "Owner",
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
              permissions: ["system:read"],
            },
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.endsWith("/api/v1/workspaces")) {
        return new Response(
          JSON.stringify({
            meta: { request_id: "r3", execution_mode: "LOCAL", timestamp: "2026-12-09T00:00:00Z" },
            data: [{ id: "ws-1", name: "General", slug: "general" }],
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.endsWith("/api/v1/auth/logout")) {
        expect(init?.credentials).toBe("include");
        return new Response(
          JSON.stringify({
            meta: { request_id: "r4", execution_mode: "LOCAL", timestamp: "2026-12-09T00:00:00Z" },
            data: { logged_out: true },
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      return new Response("{}", { status: 404 });
    });

    vi.stubGlobal("fetch", fetchMock);

    await act(async () => {
      root.render(
        <AuthProvider>
          <AuthProbe />
        </AuthProvider>
      );
    });

    // Legacy key MUST be purged
    expect(sessionMem.getItem("nexora_stage2_session")).toBeNull();
    // Status MUST be authenticated via cookie refresh
    const status = container.querySelector('[data-testid="auth-status"]');
    expect(status?.textContent).toBe("authed:owner@nexora.test");

    // Verify ZERO tokens anywhere in sessionStorage or localStorage
    const dumpStorage = (s: Storage) => {
      const out: string[] = [];
      for (let i = 0; i < s.length; i += 1) {
        const k = s.key(i);
        if (k) out.push(`${k}=${s.getItem(k) ?? ""}`);
      }
      return out.join(" ");
    };
    expect(dumpStorage(sessionMem)).not.toContain("fresh-memory-only-jwt");
    expect(dumpStorage(sessionMem)).not.toContain("refresh_token");
    expect(dumpStorage(localMem)).not.toContain("fresh-memory-only-jwt");
    expect(dumpStorage(localMem)).not.toContain("refresh_token");

    // Logout clears session state cleanly
    const logoutBtn = container.querySelector('[data-testid="btn-logout"]') as HTMLButtonElement;
    await act(async () => {
      logoutBtn.click();
    });
    expect(status?.textContent).toBe("anon");
    expect(sessionMem.getItem("nexora_session_meta")).toBeNull();
  });

  it("propagates Accept-Language header matching active document locale", async () => {
    document.documentElement.lang = "tr";
    const capturedHeaders: Record<string, string>[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => {
        capturedHeaders.push(Object.fromEntries(new Headers(init?.headers).entries()));
        return new Response(
          JSON.stringify({
            meta: { request_id: "r-i18n", execution_mode: "LOCAL", timestamp: "2026-12-09T00:00:00Z" },
            data: { ok: true },
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      })
    );

    await apiRequest<{ ok: boolean }>("/capabilities?lang=tr", { skipAuth: true });
    expect(capturedHeaders[0]["accept-language"]).toBe("tr");

    document.documentElement.lang = "en";
    await apiRequest<{ ok: boolean }>("/capabilities?lang=en", { skipAuth: true });
    expect(capturedHeaders[1]["accept-language"]).toBe("en");
  });
});
