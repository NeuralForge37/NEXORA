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
  expected_outcome?: string;
  stage_target: string;
  status: string;
  availability_state?: ExecutionMode;
  supported_modes: ExecutionMode[];
  active_mode: ExecutionMode;
  route_path?: string | null;
  required_permissions: string[];
  required_integrations: string[];
  configuration_requirements?: string[];
  limitations?: string[];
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

// ---- Stage 3 Business Management Types ----

export interface CRMCompany {
  id: string;
  organization_id: string;
  workspace_id: string | null;
  name: string;
  domain: string | null;
  industry: string | null;
  website: string | null;
  size: string | null;
  status: string;
  owner_user_id: string | null;
  notes: string;
  created_at: string;
  updated_at: string;
}

export interface CRMContact {
  id: string;
  organization_id: string;
  workspace_id: string | null;
  company_id: string | null;
  first_name: string;
  last_name: string;
  email: string | null;
  phone: string | null;
  title: string | null;
  status: string;
  owner_user_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface CRMLead {
  id: string;
  organization_id: string;
  workspace_id: string | null;
  full_name: string;
  email: string | null;
  phone: string | null;
  company_name: string | null;
  source: string;
  status: string;
  score: number;
  owner_user_id: string | null;
  converted_company_id: string | null;
  converted_contact_id: string | null;
  converted_opportunity_id: string | null;
  notes: string;
  created_at: string;
  updated_at: string;
}

export interface CRMOpportunity {
  id: string;
  organization_id: string;
  workspace_id: string | null;
  title: string;
  company_id: string | null;
  contact_id: string | null;
  stage: string;
  status: string;
  amount: string;
  currency: string;
  probability: number;
  expected_close_date: string | null;
  closed_at: string | null;
  owner_user_id: string | null;
  loss_reason: string | null;
  created_at: string;
  updated_at: string;
}

export interface PipelineStageSummary {
  stage: string;
  count: number;
  total_value: string;
  allowed_next_stages: string[];
}

export interface CRMActivity {
  id: string;
  entity_type: string;
  entity_id: string;
  activity_type: string;
  subject: string;
  body: string;
  due_at: string | null;
  created_at: string;
}

export interface OpsProject {
  id: string;
  name: string;
  description: string;
  status: string;
  created_at: string;
}

export interface OpsTask {
  id: string;
  organization_id: string;
  workspace_id: string | null;
  project_id: string | null;
  parent_task_id: string | null;
  title: string;
  description: string;
  status: string;
  priority: string;
  assignee_user_id: string | null;
  due_at: string | null;
  completed_at: string | null;
  is_overdue: boolean;
  allowed_next_statuses: string[];
  created_at: string;
  updated_at: string;
}

export interface OpsTaskDetail extends OpsTask {
  subtasks: OpsTask[];
  comments: Array<{ id: string; body: string; author_user_id: string | null; created_at: string }>;
  activities: Array<{ id: string; action: string; summary: string; created_at: string }>;
}

export interface ImportPreview {
  entity_type: string;
  filename: string;
  detected_headers: string[];
  applied_mapping: Record<string, string>;
  total_rows: number;
  valid_rows: number;
  duplicate_rows: number;
  error_rows: number;
  sample_rows: Array<Record<string, unknown>>;
  errors: Array<{ row_number: number; field: string; message: string }>;
}

export interface ImportJob {
  id: string;
  entity_type: string;
  filename: string;
  duplicate_strategy: string;
  status: string;
  total_rows: number;
  valid_rows: number;
  imported_rows: number;
  skipped_rows: number;
  error_rows: number;
  errors_json: Array<{ row_number: number; field: string; message: string }>;
  created_at: string;
}

export interface ExportJob {
  id: string;
  entity_type: string;
  row_count: number;
  status: string;
  created_at: string;
}

export interface DashboardSummary {
  scope: {
    organization_id: string;
    workspace_id: string | null;
    date_from: string | null;
    date_to: string | null;
  };
  crm: {
    total_companies: number;
    active_companies: number;
    total_contacts: number;
    total_leads: number;
    new_leads: number;
    qualified_leads: number;
    converted_leads: number;
    open_opportunities: number;
    pipeline_value: string;
    won_opportunities: number;
    won_value: string;
    lost_opportunities: number;
    lost_value: string;
    win_rate_pct: number | null;
  };
  operations: {
    total_tasks: number;
    open_tasks: number;
    completed_tasks: number;
    overdue_tasks: number;
    unassigned_tasks: number;
    workload_by_assignee: Array<{
      assignee_user_id: string | null;
      assignee_name: string;
      open_tasks: number;
    }>;
  };
  recent_activities: Array<{
    source: string;
    id: string;
    action: string;
    summary: string;
    entity_type: string;
    entity_id: string;
    created_at: string;
  }>;
  period_comparison: {
    available: boolean;
    reason?: string;
    prior_period_start?: string;
    prior_period_end?: string;
    leads_delta?: number;
    tasks_delta?: number;
  };
  metric_definitions: Record<string, string>;
}

export interface BusinessReport {
  report_key: string;
  filters: Record<string, string | null>;
  summary: Record<string, unknown>;
  rows: Array<Record<string, unknown>>;
  metric_definitions: Record<string, string>;
  unavailable_metrics: string[];
}
