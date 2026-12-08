export type ExecutionMode = "SIMULATION" | "SANDBOX" | "LIVE";

export interface ProblemDetails {
  type: string;
  title: string;
  status: number;
  detail: string;
  instance?: string;
  correlation_id?: string;
  errors?: Array<{ field: string; message: string; type: string }>;
}

export interface ApiMeta {
  request_id: string;
  execution_mode: ExecutionMode;
  timestamp: string;
  pagination?: {
    page: number;
    page_size: number;
    total_items: number;
    total_pages: number;
  };
}

export interface ApiEnvelope<T> {
  data: T;
  meta: ApiMeta;
}

export interface TokenPair {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in_seconds: number;
}

export interface OrganizationSummary {
  id: string;
  name: string;
  slug: string;
  role: string;
  status: string;
}

export interface AuthMe {
  user_id: string;
  email: string;
  full_name: string;
  status: string;
  active_organization: OrganizationSummary;
  organizations: OrganizationSummary[];
  permissions: string[];
}

export interface AuthSession {
  tokens: TokenPair;
  user: AuthMe;
}

export interface Workspace {
  id: string;
  organization_id: string;
  name: string;
  slug: string;
  description: string;
  status: "ACTIVE" | "ARCHIVED";
  settings_json: Record<string, unknown>;
  created_by: string | null;
  created_at: string;
  updated_at: string;
}

export interface WorkspaceActivity {
  id: string;
  workspace_id: string;
  actor_user_id: string | null;
  action: string;
  summary: string;
  metadata_json: Record<string, unknown>;
  created_at: string;
}

export interface VaultSecretMeta {
  id: string;
  organization_id: string;
  workspace_id: string | null;
  name: string;
  provider: string;
  description: string;
  masked_preview: string;
  algorithm: string;
  key_version: string;
  created_at: string;
  updated_at: string;
}

export interface AuditLogEntry {
  id: string;
  organization_id: string;
  workspace_id: string | null;
  sequence_number: number;
  actor_user_id: string | null;
  actor_email: string | null;
  action: string;
  resource_type: string;
  resource_id: string | null;
  outcome: string;
  request_id: string;
  execution_mode: ExecutionMode;
  metadata_json: Record<string, unknown>;
  prev_hash: string;
  record_hash: string;
  created_at: string;
}

export interface AuditVerifyResult {
  valid: boolean;
  checked_count: number;
  latest_sequence: number;
  broken_at_sequence: number | null;
  reason: string | null;
}

export interface OrgMember {
  user_id: string;
  email: string;
  full_name: string;
  user_status: string;
  role: string;
  membership_status: string;
  joined_at: string;
}

export interface CapabilityPrerequisite {
  label: string;
  met: boolean;
}

export interface CapabilityItem {
  key: string;
  title: string;
  category: string;
  business_problem: string;
  stage_target: string;
  status: string;
  supported_modes: ExecutionMode[];
  active_mode: ExecutionMode;
  required_permissions: string[];
  required_integrations: string[];
  prerequisites: CapabilityPrerequisite[];
  technical_details: Record<string, string[]>;
}

export interface EnvironmentInfo {
  app_name: string;
  app_version: string;
  app_env: string;
  execution_mode: ExecutionMode;
  database_backend: string;
  vault_algorithm: string;
  vault_key_version: string;
  rate_limiter_mode: string;
  cors_origins_count: number;
}
