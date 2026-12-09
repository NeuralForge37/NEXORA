import type { ApiEnvelope, ProblemDetails, TokenPair } from "../types/api";

export class ApiError extends Error {
  status: number;
  title: string;
  correlationId?: string;
  fieldErrors?: Array<{ field: string; message: string; type: string }>;

  constructor(problem: ProblemDetails) {
    super(problem.detail || problem.title);
    this.name = "ApiError";
    this.status = problem.status;
    this.title = problem.title;
    this.correlationId = problem.correlation_id;
    this.fieldErrors = problem.errors;
  }
}

export function parseProblemDetails(raw: unknown, fallbackStatus: number): ApiError {
  if (raw && typeof raw === "object" && "detail" in raw && "title" in raw) {
    const p = raw as ProblemDetails;
    return new ApiError({
      ...p,
      status: p.status ?? fallbackStatus,
    });
  }
  return new ApiError({
    type: "about:blank",
    title: "Request Failed",
    status: fallbackStatus,
    detail: `Server returned status ${fallbackStatus}.`,
  });
}

const API_BASE = "/api/v1";

interface TokenStore {
  getAccessToken: () => string | null;
  getOrganizationId: () => string | null;
  setAccessToken: (tokens: TokenPair) => void;
  clearSession: () => void;
}

let tokenStore: TokenStore | null = null;

export function configureApiTokenStore(store: TokenStore): void {
  tokenStore = store;
}

async function tryRefreshSession(): Promise<boolean> {
  if (!tokenStore) return false;

  // Refresh token is managed strictly via HttpOnly cookie — never read from JS storage.
  const resp = await fetch(`${API_BASE}/auth/refresh`, {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({}),
  });
  if (!resp.ok) {
    tokenStore.clearSession();
    return false;
  }
  const envelope = (await resp.json()) as ApiEnvelope<TokenPair>;
  tokenStore.setAccessToken(envelope.data);
  return true;
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit & { skipAuth?: boolean; retryOn401?: boolean } = {}
): Promise<ApiEnvelope<T>> {
  const { skipAuth = false, retryOn401 = true, headers, ...rest } = options;
  const resolvedHeaders = new Headers(headers);
  if (!resolvedHeaders.has("Content-Type") && rest.body && !(rest.body instanceof FormData)) {
    resolvedHeaders.set("Content-Type", "application/json");
  }
  if (typeof document !== "undefined" && document.documentElement?.lang && !resolvedHeaders.has("Accept-Language")) {
    resolvedHeaders.set("Accept-Language", document.documentElement.lang);
  }

  if (!skipAuth && tokenStore) {
    const access = tokenStore.getAccessToken();
    if (access) {
      resolvedHeaders.set("Authorization", `Bearer ${access}`);
    }
    const orgId = tokenStore.getOrganizationId();
    if (orgId) {
      resolvedHeaders.set("X-Organization-ID", orgId);
    }
  }

  const resp = await fetch(`${API_BASE}${path}`, {
    ...rest,
    credentials: "include",
    headers: resolvedHeaders,
  });

  if (resp.status === 401 && !skipAuth && retryOn401) {
    const refreshed = await tryRefreshSession();
    if (refreshed) {
      return apiRequest<T>(path, { ...options, retryOn401: false });
    }
  }

  const text = await resp.text();
  let parsed: unknown = null;
  try {
    parsed = text ? JSON.parse(text) : null;
  } catch {
    parsed = null;
  }

  if (!resp.ok) {
    throw parseProblemDetails(parsed, resp.status);
  }

  return parsed as ApiEnvelope<T>;
}

export async function apiDownloadCsv(path: string, fallbackFilename: string): Promise<void> {
  const headers = new Headers();
  if (tokenStore) {
    const access = tokenStore.getAccessToken();
    if (access) headers.set("Authorization", `Bearer ${access}`);
    const orgId = tokenStore.getOrganizationId();
    if (orgId) headers.set("X-Organization-ID", orgId);
  }
  const resp = await fetch(`${API_BASE}${path}`, { headers });
  if (!resp.ok) {
    let parsed: unknown = null;
    try {
      parsed = await resp.json();
    } catch {
      parsed = null;
    }
    throw parseProblemDetails(parsed, resp.status);
  }
  const blob = await resp.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = fallbackFilename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}
