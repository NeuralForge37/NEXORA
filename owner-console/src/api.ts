/**
 * Dedicated Platform Owner Console API client.
 *
 * Security invariants:
 * - Refresh token lives strictly in HttpOnly cookie (`credentials: "include"`).
 * - Access token lives strictly in module memory (NEVER written to localStorage/sessionStorage).
 * - Every Owner endpoint is enforced server-side via `require_platform_owner()` (403 for non-owners).
 */

export type Locale = "en" | "tr";

export interface OwnerSessionInfo {
  user_id: string;
  email: string;
  full_name: string;
  role: string;
  account_tier: string;
  organization_id: string;
  organization_name: string;
  is_platform_owner: boolean;
  permissions: string[];
}

export interface BetaLimitsConfig {
  beta_signups_enabled: boolean;
  max_beta_users: number;
  max_beta_organizations: number;
  user_daily_agent_runs: number;
  org_daily_agent_runs: number;
  user_daily_workflow_runs: number;
  org_daily_workflow_runs: number;
  user_daily_ai_requests: number;
  max_concurrent_executions: number;
  max_execution_seconds: number;
  max_upload_bytes: number;
  max_workflow_steps: number;
  updated_by: string | null;
  updated_at: string;
}

export interface OwnerAnalytics {
  generated_at: string;
  privacy_guarantee: string;
  users_and_orgs: {
    total_users: number;
    total_organizations: number;
    beta_users: number;
    owner_users: number;
    daily_active_users: number;
    monthly_active_users: number;
  };
  executions: {
    agent_total: number;
    agent_succeeded: number;
    agent_failed: number;
    workflow_total: number;
    workflow_succeeded: number;
    workflow_failed: number;
    overall_error_rate_pct: number;
  };
  ai_usage: {
    total_input_tokens: number;
    total_output_tokens: number;
    total_tokens: number;
    estimated_live_api_cost_usd: number;
    cost_basis: string;
  };
  integrations_by_provider: Record<string, number>;
  support_summary: {
    open_reports: number;
  };
  beta_capacity: {
    beta_signups_enabled: boolean;
    beta_users_current: number;
    max_beta_users: number;
    utilization_pct: number;
    limits: BetaLimitsConfig;
  };
  system_health: {
    os: string;
    python_version: string;
    cpu_count: number | null;
    ram_total_mb: number | null;
    ram_available_mb: number | null;
    ram_used_percent: number | null;
    disk_total_gb: number;
    disk_free_gb: number;
    disk_used_percent: number;
    database_backend: string;
    database_healthy: boolean;
    rate_limiter_backend: string;
    rate_limiter_healthy: boolean;
  };
}

export interface SupportReport {
  id: string;
  organization_id: string;
  reporter_email: string;
  category: string;
  severity: string;
  title: string;
  description: string;
  status: string;
  admin_notes: string;
  created_at: string;
}

export class OwnerApiError extends Error {
  status: number;
  correlationId?: string;

  constructor(message: string, status: number, correlationId?: string) {
    super(message);
    this.name = "OwnerApiError";
    this.status = status;
    this.correlationId = correlationId;
  }
}

const API_BASE = "/api/v1";
const SESSION_HINT_KEY = "nexora_owner_console_hint";

let inMemoryAccessToken: string | null = null;
let inMemoryOrgId: string | null = null;

export function clearOwnerMemorySession(): void {
  inMemoryAccessToken = null;
  inMemoryOrgId = null;
  try {
    sessionStorage.removeItem(SESSION_HINT_KEY);
  } catch {
    // Ignore storage restriction
  }
}

export function setOwnerSessionHint(active: boolean): void {
  try {
    if (active) {
      sessionStorage.setItem(SESSION_HINT_KEY, "1");
    } else {
      sessionStorage.removeItem(SESSION_HINT_KEY);
    }
  } catch {
    // Ignore storage restriction
  }
}

export function hasOwnerSessionHint(): boolean {
  try {
    return sessionStorage.getItem(SESSION_HINT_KEY) === "1";
  } catch {
    return false;
  }
}

export function setOwnerAccessToken(accessToken: string, orgId?: string | null): void {
  inMemoryAccessToken = accessToken;
  if (orgId) inMemoryOrgId = orgId;
}

async function parseError(res: Response): Promise<OwnerApiError> {
  try {
    const raw = (await res.json()) as {
      detail?: string;
      title?: string;
      correlation_id?: string;
    };
    return new OwnerApiError(
      raw.detail || raw.title || `HTTP ${res.status}`,
      res.status,
      raw.correlation_id
    );
  } catch {
    return new OwnerApiError(`HTTP ${res.status}`, res.status);
  }
}

export async function refreshOwnerAccessToken(): Promise<boolean> {
  const res = await fetch(`${API_BASE}/auth/refresh`, {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({}),
  });
  if (!res.ok) {
    clearOwnerMemorySession();
    return false;
  }
  const envelope = (await res.json()) as { data?: { access_token?: string } };
  const token = envelope.data?.access_token;
  if (!token) {
    clearOwnerMemorySession();
    return false;
  }
  inMemoryAccessToken = token;
  return true;
}

export async function ownerApiRequest<T>(
  path: string,
  options: RequestInit & { skipAuth?: boolean; retryOn401?: boolean } = {}
): Promise<T> {
  const { skipAuth = false, retryOn401 = true, headers: customHeaders, ...rest } = options;
  const headers = new Headers(customHeaders ?? {});
  if (rest.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (typeof document !== "undefined" && document.documentElement.lang) {
    headers.set("Accept-Language", document.documentElement.lang);
  }
  if (!skipAuth && inMemoryAccessToken) {
    headers.set("Authorization", `Bearer ${inMemoryAccessToken}`);
  }
  if (!skipAuth && inMemoryOrgId) {
    headers.set("X-Organization-ID", inMemoryOrgId);
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...rest,
    headers,
    credentials: "include",
  });

  if (res.status === 401 && !skipAuth && retryOn401) {
    const refreshed = await refreshOwnerAccessToken();
    if (refreshed) {
      return ownerApiRequest<T>(path, { ...options, retryOn401: false });
    }
  }

  if (!res.ok) {
    throw await parseError(res);
  }
  const envelope = (await res.json()) as { data: T };
  return envelope.data;
}
