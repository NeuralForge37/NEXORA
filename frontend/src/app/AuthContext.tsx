import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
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
  register: (payload: {
    email: string;
    password: string;
    full_name: string;
    organization_name: string;
  }) => Promise<void>;
  logout: () => Promise<void>;
  switchOrganization: (orgId: string) => Promise<void>;
  selectWorkspace: (workspaceId: string) => void;
  refreshWorkspaces: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

const STORAGE_KEY = "nexora_stage2_session";

interface StoredTokens {
  access_token: string;
  refresh_token: string;
  organization_id: string | null;
  workspace_id: string | null;
}

function loadStored(): StoredTokens | null {
  try {
    const raw = sessionStorage.getItem(STORAGE_KEY);
    return raw ? (JSON.parse(raw) as StoredTokens) : null;
  } catch {
    return null;
  }
}

function saveStored(data: StoredTokens | null): void {
  try {
    if (!data) {
      sessionStorage.removeItem(STORAGE_KEY);
    } else {
      sessionStorage.setItem(STORAGE_KEY, JSON.stringify(data));
    }
  } catch {
    // Ignore storage unavailability
  }
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [stored, setStored] = useState<StoredTokens | null>(() => loadStored());
  const [user, setUser] = useState<AuthMe | null>(null);
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [activeWorkspaceId, setActiveWorkspaceId] = useState<string | null>(
    () => loadStored()?.workspace_id ?? null
  );
  const [executionMode, setExecutionMode] = useState<ExecutionMode>("SIMULATION");
  const [isLoading, setIsLoading] = useState<boolean>(Boolean(loadStored()?.access_token));

  const clearSession = useCallback(() => {
    setStored(null);
    setUser(null);
    setWorkspaces([]);
    setActiveWorkspaceId(null);
    saveStored(null);
  }, []);

  const updateTokens = useCallback(
    (tokens: TokenPair, orgIdOverride?: string | null) => {
      setStored((prev) => {
        const next: StoredTokens = {
          access_token: tokens.access_token,
          refresh_token: tokens.refresh_token,
          organization_id: orgIdOverride ?? prev?.organization_id ?? null,
          workspace_id: prev?.workspace_id ?? null,
        };
        saveStored(next);
        return next;
      });
    },
    []
  );

  useEffect(() => {
    configureApiTokenStore({
      getAccessToken: () => stored?.access_token ?? null,
      getRefreshToken: () => stored?.refresh_token ?? null,
      getOrganizationId: () => stored?.organization_id ?? null,
      setTokens: (tokens) => updateTokens(tokens),
      clearSession,
    });
  }, [stored, updateTokens, clearSession]);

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
      const meRes = await apiRequest<AuthMe>("/auth/me");
      setUser(meRes.data);
      setExecutionMode(meRes.meta.execution_mode);
      await refreshWorkspaces();
    } catch {
      clearSession();
    } finally {
      setIsLoading(false);
    }
  }, [clearSession, refreshWorkspaces]);

  useEffect(() => {
    if (stored?.access_token && !user) {
      void hydrateProfile();
    } else {
      setIsLoading(false);
    }
  }, [stored?.access_token, user, hydrateProfile]);

  const login = useCallback(
    async (email: string, password: string) => {
      const res = await apiRequest<AuthSession>("/auth/login", {
        method: "POST",
        skipAuth: true,
        body: JSON.stringify({ email, password }),
      });
      const orgId = res.data.user.active_organization.id;
      const next: StoredTokens = {
        access_token: res.data.tokens.access_token,
        refresh_token: res.data.tokens.refresh_token,
        organization_id: orgId,
        workspace_id: null,
      };
      saveStored(next);
      setStored(next);
      setUser(res.data.user);
      setExecutionMode(res.meta.execution_mode);
      configureApiTokenStore({
        getAccessToken: () => next.access_token,
        getRefreshToken: () => next.refresh_token,
        getOrganizationId: () => next.organization_id,
        setTokens: (tokens) => updateTokens(tokens),
        clearSession,
      });
      await refreshWorkspaces();
    },
    [clearSession, refreshWorkspaces, updateTokens]
  );

  const register = useCallback(
    async (payload: {
      email: string;
      password: string;
      full_name: string;
      organization_name: string;
    }) => {
      const res = await apiRequest<AuthSession>("/auth/register", {
        method: "POST",
        skipAuth: true,
        body: JSON.stringify(payload),
      });
      const orgId = res.data.user.active_organization.id;
      const next: StoredTokens = {
        access_token: res.data.tokens.access_token,
        refresh_token: res.data.tokens.refresh_token,
        organization_id: orgId,
        workspace_id: null,
      };
      saveStored(next);
      setStored(next);
      setUser(res.data.user);
      setExecutionMode(res.meta.execution_mode);
      configureApiTokenStore({
        getAccessToken: () => next.access_token,
        getRefreshToken: () => next.refresh_token,
        getOrganizationId: () => next.organization_id,
        setTokens: (tokens) => updateTokens(tokens),
        clearSession,
      });
      await refreshWorkspaces();
    },
    [clearSession, refreshWorkspaces, updateTokens]
  );

  const logout = useCallback(async () => {
    try {
      await apiRequest("/auth/logout", {
        method: "POST",
        body: JSON.stringify({ refresh_token: stored?.refresh_token ?? null }),
      });
    } catch {
      // Clear local session regardless
    } finally {
      clearSession();
    }
  }, [clearSession, stored?.refresh_token]);

  const switchOrganization = useCallback(
    async (orgId: string) => {
      if (!stored) return;
      const next: StoredTokens = { ...stored, organization_id: orgId, workspace_id: null };
      saveStored(next);
      setStored(next);
      await hydrateProfile();
    },
    [hydrateProfile, stored]
  );

  const selectWorkspace = useCallback((workspaceId: string) => {
    setActiveWorkspaceId(workspaceId);
    setStored((prev) => {
      if (!prev) return prev;
      const next = { ...prev, workspace_id: workspaceId };
      saveStored(next);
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

  const value: AuthContextValue = {
    user,
    workspaces,
    activeWorkspace,
    executionMode,
    isLoading,
    isAuthenticated: Boolean(user),
    hasPermission,
    login,
    register,
    logout,
    switchOrganization,
    selectWorkspace,
    refreshWorkspaces,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}
