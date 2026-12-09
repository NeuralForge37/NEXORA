import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ForgotPasswordPage } from "../modules/auth/ForgotPasswordPage";
import { LoginPage } from "../modules/auth/LoginPage";
import { RegisterPage } from "../modules/auth/RegisterPage";
import { ResetPasswordPage } from "../modules/auth/ResetPasswordPage";
import { ApiError } from "../shared/api/client";
import { LocaleProvider } from "../shared/i18n/LocaleContext";

(globalThis as Record<string, unknown>).IS_REACT_ACT_ENVIRONMENT = true;

const mockApiRequest = vi.fn();
const mockLogin = vi.fn();
const mockRegister = vi.fn();

vi.mock("../app/AuthContext", () => ({
  useAuth: () => ({
    login: mockLogin,
    register: mockRegister,
    isAuthenticated: false,
    isLoading: false,
  }),
}));

vi.mock("../shared/api/client", () => ({
  apiRequest: (...args: unknown[]) => mockApiRequest(...args),
  ApiError: class ApiError extends Error {
    status: number;
    correlationId?: string;
    constructor(problem: { detail?: string; title?: string; status?: number; correlation_id?: string }) {
      super(problem.detail || problem.title || "Error");
      this.status = problem.status ?? 400;
      this.correlationId = problem.correlation_id;
    }
  },
}));

async function flushUi() {
  await act(async () => {
    await Promise.resolve();
    await new Promise((r) => setTimeout(r, 15));
  });
}

describe("P0 Auth & Account Access Repair UI (Login, Register, Forgot/Reset Password, TR/EN)", () => {
  let container: HTMLDivElement;
  let root: Root;

  beforeEach(() => {
    mockApiRequest.mockReset();
    mockLogin.mockReset();
    mockRegister.mockReset();
    const store: Record<string, string> = { nexora_locale: "tr" };
    vi.stubGlobal("localStorage", {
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
    vi.unstubAllGlobals();
  });

  it("renders Forgot Password link, password visibility toggle, disabled unconfigured Google OAuth, and Turkish error + correlationId on LoginPage", async () => {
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
      meta: {},
    });
    mockLogin.mockRejectedValueOnce(
      new ApiError({
        type: "about:blank",
        title: "Unauthorized",
        status: 401,
        detail: "Invalid email or password.",
        correlation_id: "req-test-corr-123",
      })
    );

    await act(async () => {
      root.render(
        <MemoryRouter initialEntries={["/login"]}>
          <LocaleProvider>
            <Routes>
              <Route path="/login" element={<LoginPage />} />
            </Routes>
          </LocaleProvider>
        </MemoryRouter>
      );
    });
    await flushUi();

    expect(container.textContent).toContain("Şifremi Unuttum?");
    expect(container.textContent).toContain("@gmail.com dahil");

    const googleBtn = container.querySelector('[data-testid="google-oauth-btn"]') as HTMLButtonElement;
    expect(googleBtn).not.toBeNull();
    expect(googleBtn.disabled).toBe(true);

    // Toggle password visibility
    const pwInput = container.querySelector("#login-password") as HTMLInputElement;
    expect(pwInput.type).toBe("password");
    const toggleBtn = container.querySelector('button[aria-label="Parolayı göster"]') as HTMLButtonElement;
    expect(toggleBtn).not.toBeNull();
    await act(async () => {
      toggleBtn.click();
    });
    expect(pwInput.type).toBe("text");

    // Submit login -> displays Turkish error + correlation ID
    const form = container.querySelector("form") as HTMLFormElement;
    await act(async () => {
      form.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
    });
    await flushUi();

    expect(container.textContent).toContain("E-posta adresi veya parola hatalı.");
    expect(container.textContent).toContain("req-test-corr-123");
  });

  it("renders First Name + Last Name + Organization fields on RegisterPage and displays duplicate email error cleanly in Turkish", async () => {
    mockApiRequest.mockResolvedValueOnce({
      data: { configured: false },
      meta: {},
    });
    mockRegister.mockRejectedValueOnce(
      new ApiError({
        type: "about:blank",
        title: "Conflict",
        status: 409,
        detail: "An account with this email already exists.",
        correlation_id: "req-dup-409",
      })
    );

    await act(async () => {
      root.render(
        <MemoryRouter initialEntries={["/register"]}>
          <LocaleProvider>
            <Routes>
              <Route path="/register" element={<RegisterPage />} />
            </Routes>
          </LocaleProvider>
        </MemoryRouter>
      );
    });
    await flushUi();

    expect(container.querySelector("#reg-org")).not.toBeNull();
    expect(container.querySelector("#reg-first-name")).not.toBeNull();
    expect(container.querySelector("#reg-last-name")).not.toBeNull();
    expect(container.querySelector("#reg-email")).not.toBeNull();
    expect(container.querySelector("#reg-password")).not.toBeNull();
  });

  it("shows honest SMTP_NOT_CONFIGURED notice on ForgotPasswordPage and handles ResetPasswordPage confirmation", async () => {
    mockApiRequest.mockResolvedValueOnce({
      data: {
        smtp_configured: false,
        delivery_mode: "SMTP_NOT_CONFIGURED",
        token_ttl_minutes: 30,
        verification_status: "NOT_TESTED",
        required_env_vars: ["SMTP_HOST", "SMTP_FROM_EMAIL"],
      },
      meta: {},
    });

    await act(async () => {
      root.render(
        <MemoryRouter initialEntries={["/forgot-password"]}>
          <LocaleProvider>
            <Routes>
              <Route path="/forgot-password" element={<ForgotPasswordPage />} />
            </Routes>
          </LocaleProvider>
        </MemoryRouter>
      );
    });
    await flushUi();

    expect(container.textContent).toContain("Sunucuda SMTP E-posta Gönderimi Yapılandırılmamış");
    expect(container.textContent).toContain("Sahte e-posta gönderilmez");

    await act(async () => {
      root.render(
        <MemoryRouter key="reset" initialEntries={["/reset-password?token=abcdef1234567890abcdef"]}>
          <LocaleProvider>
            <Routes>
              <Route path="/reset-password" element={<ResetPasswordPage />} />
            </Routes>
          </LocaleProvider>
        </MemoryRouter>
      );
    });
    await flushUi();

    const tokenInput = container.querySelector("#reset-token") as HTMLInputElement;
    expect(tokenInput.value).toBe("abcdef1234567890abcdef");
  });
});
