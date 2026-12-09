import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { apiRequest, configureApiTokenStore } from "../shared/api/client";
import type { AuthMe, AuthSession, ExecutionMode, TokenPair, Workspace } from "../shared/types/api";

interface AuthContextValue {
  user: AuthMe | null;
  workspaces: Workspace[];
  activeWorkspace: Workspace | null;
  executionMode: ExecutionMode;
  isLoading: boolean;
  isAuthenticated: boolean;
  hasPermission: (permission: string) => boolean;
  login: (email: string, password: string) => Promise<void>;
  establishSession: (session: AuthSession, mode?: ExecutionMode) => Promise<void>;
  register: (payload: {
    email: string;
    password: string;
    full_name?: string;
    first_name?: string;
    last_name?: string;
    organization_name: string;
  }) => Promise<void>;
  logout: () => Promise<void>;
  switchOrganization: (orgId: string) => Promise<void>;
  selectWorkspace: (workspaceId: string) => void;
  refreshWorkspaces: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

// Non-secret UI scope metadata ONLY. Refresh tokens live strictly in HttpOnly cookies;
// access tokens live strictly in memory (never written to sessionStorage or localStorage).
const SESSION_META_KEY = "nexora_session_meta";
const LEGACY_STORAGE_KEY = "nexora_stage2_session";

interface SessionScopeMeta {
  has_session: boolean;
  organization_id: string | null;
  workspace_id: string | null;
}

function loadSessionMeta(): SessionScopeMeta | null {
  try {
    // Safe one-way migration: purge any legacy JS-stored tokens immediately
    const legacyRaw = sessionStorage.getItem(LEGACY_STORAGE_KEY);
    if (legacyRaw) {
      sessionStorage.removeItem(LEGACY_STORAGE_KEY);
      try {
        const legacy = JSON.parse(legacyRaw) as {
          organization_id?: string | null;
          workspace_id?: string | null;
        };
        const migrated: SessionScopeMeta = {
          has_session: true,
          organization_id: legacy.organization_id ?? null,
          workspace_id: legacy.workspace_id ?? null,
        };
        sessionStorage.setItem(SESSION_META_KEY, JSON.stringify(migrated));
        return migrated;
      } catch {
        // Ignore malformed legacy entry
      }
    }
    const raw = sessionStorage.getItem(SESSION_META_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<SessionScopeMeta>;
    if (!parsed.has_session) return null;
    return {
      has_session: true,
      organization_id: parsed.organization_id ?? null,
      workspace_id: parsed.workspace_id ?? null,
    };
  } catch {
    return null;
  }
}

function saveSessionMeta(meta: SessionScopeMeta | null): void {
  try {
    sessionStorage.removeItem(LEGACY_STORAGE_KEY);
    if (!meta) {
      sessionStorage.removeItem(SESSION_META_KEY);
    } else {
      sessionStorage.setItem(SESSION_META_KEY, JSON.stringify(meta));
    }
  } catch {
    // Ignore storage unavailability
  }
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const initialMeta = useMemo(() => loadSessionMeta(), []);
  const accessTokenRef = useRef<string | null>(null);
  const orgIdRef = useRef<string | null>(initialMeta?.organization_id ?? null);

  const [sessionMeta, setSessionMeta] = useState<SessionScopeMeta | null>(initialMeta);
  const [user, setUser] = useState<AuthMe | null>(null);
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [activeWorkspaceId, setActiveWorkspaceId] = useState<string | null>(
    initialMeta?.workspace_id ?? null
  );
  const [executionMode, setExecutionMode] = useState<ExecutionMode>("SIMULATION");
  const [isLoading, setIsLoading] = useState<boolean>(Boolean(initialMeta?.has_session));

  const clearSession = useCallback(() => {
    accessTokenRef.current = null;
    orgIdRef.current = null;
    setSessionMeta(null);
    setUser(null);
    setWorkspaces([]);
    setActiveWorkspaceId(null);
    saveSessionMeta(null);
  }, []);

  const setAccessTokenInMemory = useCallback((tokens: TokenPair) => {
    accessTokenRef.current = tokens.access_token;
  }, []);

  useEffect(() => {
    configureApiTokenStore({
      getAccessToken: () => accessTokenRef.current,
      getOrganizationId: () => orgIdRef.current,
      setAccessToken: setAccessTokenInMemory,
      clearSession,
    });
  }, [setAccessTokenInMemory, clearSession]);

  const refreshWorkspaces = useCallback(async () => {
    const wsRes = await apiRequest<Workspace[]>("/workspaces");
    setWorkspaces(wsRes.data);
    setExecutionMode(wsRes.meta.execution_mode);
    setActiveWorkspaceId((prev) => {
      if (prev && wsRes.data.some((w) => w.id === prev)) return prev;
      return wsRes.data[0]?.id ?? null;
    });
  }, []);

  const hydrateProfile = useCallback(async () => {
    try {
      // On cold reload, obtain a fresh in-memory access token via the HttpOnly refresh cookie
      if (!accessTokenRef.current) {
        const refRes = await apiRequest<TokenPair>("/auth/refresh", {
          method: "POST",
          skipAuth: true,
          retryOn401: false,
          body: JSON.stringify({}),
        });
        accessTokenRef.current = refRes.data.access_token;
      }
      const meRes = await apiRequest<AuthMe>("/auth/me");
      setUser(meRes.data);
      setExecutionMode(meRes.meta.execution_mode);
      orgIdRef.current = meRes.data.active_organization.id;
      await refreshWorkspaces();
    } catch {
      clearSession();
    } finally {
      setIsLoading(false);
    }
  }, [clearSession, refreshWorkspaces]);

  useEffect(() => {
    if (sessionMeta?.has_session && !user) {
      void hydrateProfile();
    } else {
      setIsLoading(false);
    }
  }, [sessionMeta?.has_session, user, hydrateProfile]);

  const establishSession = useCallback(
    async (session: AuthSession, mode?: ExecutionMode) => {
      const orgId = session.user.active_organization.id;
      accessTokenRef.current = session.tokens.access_token;
      orgIdRef.current = orgId;
      const nextMeta: SessionScopeMeta = {
        has_session: true,
        organization_id: orgId,
        workspace_id: null,
      };
      saveSessionMeta(nextMeta);
      setSessionMeta(nextMeta);
      setUser(session.user);
      if (mode) {
        setExecutionMode(mode);
      }
      configureApiTokenStore({
        getAccessToken: () => accessTokenRef.current,
        getOrganizationId: () => orgIdRef.current,
        setAccessToken: setAccessTokenInMemory,
        clearSession,
      });
      await refreshWorkspaces();
    },
    [clearSession, refreshWorkspaces, setAccessTokenInMemory]
  );

  const login = useCallback(
    async (email: string, password: string) => {
      const res = await apiRequest<AuthSession>("/auth/login", {
        method: "POST",
        skipAuth: true,
        body: JSON.stringify({ email, password }),
      });
      await establishSession(res.data, res.meta.execution_mode);
    },
    [establishSession]
  );

  const register = useCallback(
    async (payload: {
      email: string;
      password: string;
      full_name?: string;
      first_name?: string;
      last_name?: string;
      organization_name: string;
    }) => {
      const res = await apiRequest<AuthSession>("/auth/register", {
        method: "POST",
        skipAuth: true,
        body: JSON.stringify(payload),
      });
      await establishSession(res.data, res.meta.execution_mode);
    },
    [establishSession]
  );

  const logout = useCallback(async () => {
    try {
      // Server revokes the HttpOnly refresh cookie directly; no refresh token sent from JS.
      await apiRequest("/auth/logout", {
        method: "POST",
        body: JSON.stringify({}),
      });
    } catch {
      // Clear local in-memory session regardless
    } finally {
      clearSession();
    }
  }, [clearSession]);

  const switchOrganization = useCallback(
    async (orgId: string) => {
      if (!sessionMeta) return;
      orgIdRef.current = orgId;
      const nextMeta: SessionScopeMeta = {
        has_session: true,
        organization_id: orgId,
        workspace_id: null,
      };
      saveSessionMeta(nextMeta);
      setSessionMeta(nextMeta);
      await hydrateProfile();
    },
    [hydrateProfile, sessionMeta]
  );

  const selectWorkspace = useCallback((workspaceId: string) => {
    setActiveWorkspaceId(workspaceId);
    setSessionMeta((prev) => {
      if (!prev) return prev;
      const next = { ...prev, workspace_id: workspaceId };
      saveSessionMeta(next);
      return next;
    });
  }, []);

  const hasPermission = useCallback(
    (permission: string) => {
      return Boolean(user?.permissions.includes(permission));
    },
    [user]
  );

  const activeWorkspace = useMemo(
    () => workspaces.find((w) => w.id === activeWorkspaceId) ?? workspaces[0] ?? null,
    [workspaces, activeWorkspaceId]
  );

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      workspaces,
      activeWorkspace,
      executionMode,
      isLoading,
      isAuthenticated: Boolean(user && accessTokenRef.current),
      hasPermission,
      login,
      establishSession,
      register,
      logout,
      switchOrganization,
      selectWorkspace,
      refreshWorkspaces,
    }),
    [
      user,
      workspaces,
      activeWorkspace,
      executionMode,
      isLoading,
      hasPermission,
      login,
      establishSession,
      register,
      logout,
      switchOrganization,
      selectWorkspace,
      refreshWorkspaces,
    ]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used within AuthProvider");
  }
  return ctx;
}
