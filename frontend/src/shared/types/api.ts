export type ExecutionMode = "SIMULATION" | "LOCAL" | "SANDBOX" | "LIVE";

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
  account_tier?: string;
  auth_provider?: string;
  email_verified?: boolean;
  is_platform_owner?: boolean;
  is_beta_user?: boolean;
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
  works_offline?: boolean;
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
  build_id?: string;
  app_env: string;
  execution_mode: ExecutionMode;
  database_backend: string;
  database_connected?: boolean;
  backend_health?: "HEALTHY" | "DEGRADED" | "UNREACHABLE" | string;
  backend_host?: string;
  backend_port?: number;
  api_base_url?: string;
  local_frontend_url?: string;
  vault_algorithm: string;
  vault_key_version: string;
  rate_limiter_mode: string;
  cors_origins_count: number;
  llm_provider?: string;
  active_ai_provider?: string;
  active_ai_model?: string;
  gemini_configured?: boolean;
  gemini_mode?: string;
  vector_store_backend?: string;
}

export interface FeatureFlagItem {
  id: string;
  flag_key: string;
  label: string;
  description: string;
  is_enabled: boolean;
  environment_scope: string;
  updated_by: string | null;
  updated_at: string;
}

export interface DocArticleItem {
  slug: string;
  title: string;
  category: string;
  audience: string;
  summary: string;
  doc_ref: string;
  body_markdown: string;
}

export interface OnboardingStepItem {
  id: string;
  step_key: string;
  title: string;
  category: string;
  description: string;
  route_path: string;
  is_completed: boolean;
  completed_by: string | null;
  completed_at: string | null;
  notes: string;
  sort_order: number;
}

export interface OnboardingChecklistSummary {
  total_steps: number;
  completed_steps: number;
  completion_pct: number;
  items: OnboardingStepItem[];
}

export interface TrainingModuleItem {
  id: string;
  slug: string;
  title: string;
  category: string;
  difficulty: string;
  estimated_minutes: number;
  summary: string;
  content_markdown: string;
  key_takeaways: string[];
  is_mandatory: boolean;
  is_builtin: boolean;
  user_status: "NOT_STARTED" | "IN_PROGRESS" | "COMPLETED" | string;
  user_score_pct: number;
  user_department: string | null;
  user_completed_at: string | null;
}

export interface AdoptionSummaryData {
  organization_id: string;
  active_members: number;
  total_modules: number;
  mandatory_modules: number;
  user_completed_modules: number;
  user_completion_pct: number;
  user_mandatory_completed: number;
  org_adoption_pct: number;
  departments: Array<{
    department: string;
    active_learners: number;
    completed_modules: number;
    adoption_pct: number;
  }>;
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
  reliability_and_ai?: {
    window_hours: number;
    workflow_total_runs: number;
    workflow_success_rate_pct: number | null;
    ai_total_executions: number;
    ai_success_rate_pct: number | null;
    ai_total_tokens: number;
    estimated_ai_cost_usd: number | null;
    ai_cost_status: string;
    api_request_count: number;
    api_error_rate_pct: number | null;
    api_avg_latency_ms: number | null;
    api_p95_latency_ms: number | null;
    open_dlq_jobs: number;
    open_circuit_breakers: number;
    error_events_24h: number;
    automation_failures_24h: number;
    metric_provenance: Record<string, string>;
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

// ---- Stage 4: AI Core, Agent Engine, RAG, Prompt Studio, Evaluations ----

export interface AgentToolMeta {
  name: string;
  description: string;
  required_permission: string;
  requires_human_approval: boolean;
  timeout_seconds: number;
  args_schema: Record<string, unknown>;
}

export interface AIAgent {
  id: string;
  organization_id: string;
  workspace_id: string | null;
  name: string;
  role_type: "GENERAL" | "COORDINATOR" | "SPECIALIST";
  description: string;
  provider: "simulation" | "gemini";
  model_name: string;
  prompt_template_id: string | null;
  system_instructions: string;
  allowed_tools: string[];
  max_rounds: number;
  max_tool_calls: number;
  timeout_seconds: number;
  output_schema_name: string | null;
  status: string;
  created_at: string;
  updated_at: string;
}

export interface AgentExecutionStep {
  id: string;
  step_index: number;
  step_type: string;
  tool_name: string | null;
  status: string;
  input_summary_json: Record<string, unknown>;
  output_summary_json: Record<string, unknown>;
  error_message: string | null;
  created_at: string;
}

export interface AgentExecution {
  id: string;
  organization_id: string;
  workspace_id: string | null;
  agent_id: string;
  provider: string;
  model_name: string;
  execution_mode: string;
  status: string;
  input_text: string;
  output_text: string;
  structured_output_json: Record<string, unknown> | null;
  error_message: string | null;
  rounds_used: number;
  tool_calls_used: number;
  input_tokens: number | null;
  output_tokens: number | null;
  duration_ms: number;
  created_at: string;
  completed_at: string | null;
  steps: AgentExecutionStep[];
}

export interface MultiAgentRun {
  id: string;
  organization_id: string;
  workspace_id: string | null;
  coordinator_agent_id: string;
  specialist_agent_ids: string[];
  task_input: string;
  status: string;
  delegations_used: number;
  max_delegations: number;
  execution_mode: string;
  final_result_json: {
    result?: string;
    evidence?: string[];
    limitations?: string[];
    blocked_actions?: string[];
    specialist_executions?: Array<{
      specialist_agent_id: string;
      specialist_name: string;
      execution_id: string;
      status: string;
      summary: string;
      evidence_refs: string[];
      error_message: string | null;
    }>;
  };
  created_at: string;
  completed_at: string | null;
}

export interface RAGDocument {
  id: string;
  organization_id: string;
  workspace_id: string | null;
  title: string;
  source_type: string;
  content_sha256: string;
  metadata: Record<string, unknown>;
  status: string;
  chunk_count: number;
  embedding_provider: string;
  embedding_dimensions: number;
  created_at: string;
  updated_at: string;
}

export interface RAGRetrievedChunk {
  chunk_id: string;
  document_id: string;
  document_title: string;
  source_type: string;
  workspace_id: string | null;
  chunk_index: number;
  score: number;
  content: string;
  metadata: Record<string, unknown>;
  prompt_injection_detected: boolean;
}

export interface RAGQueryResult {
  query: string;
  vector_store_backend: string;
  embedding_provider: string;
  total_matches: number;
  prompt_injection_signals_found: boolean;
  matches: RAGRetrievedChunk[];
}

export interface RAGCitation {
  document_id: string;
  document_title: string;
  chunk_id: string;
  chunk_index: number;
  score: number;
  excerpt: string;
}

export interface RAGAnswerResult {
  status: "ANSWERED" | "NO_RELEVANT_RESULTS";
  question: string;
  answer: string;
  provider: string;
  model_name: string;
  execution_mode: string;
  citations: RAGCitation[];
  prompt_injection_boundary_triggered: boolean;
  limitations: string[];
}

export interface PromptVersion {
  id: string;
  template_id: string;
  version_number: number;
  status: "DRAFT" | "PUBLISHED" | "ARCHIVED";
  template_text: string;
  variables_schema: Record<string, unknown>;
  detected_variables: string[];
  changelog: string;
  published_at: string | null;
  created_at: string;
}

export interface PromptTemplate {
  id: string;
  organization_id: string;
  workspace_id: string | null;
  name: string;
  slug: string;
  description: string;
  category: string;
  tags: string[];
  latest_version: number;
  published_version: number | null;
  created_at: string;
  updated_at: string;
  versions: PromptVersion[];
}

export interface PromptDiffResult {
  template_id: string;
  from_version: number;
  to_version: number;
  unified_diff: string[];
  added_variables: string[];
  removed_variables: string[];
}

export interface PromptTestResult {
  template_id: string;
  version_number: number;
  provider: string;
  model_name: string;
  execution_mode: string;
  rendered_prompt: string;
  output_text: string;
  structured_output: Record<string, unknown> | null;
  input_tokens: number | null;
  output_tokens: number | null;
}

export interface EvalCase {
  id: string;
  dataset_id: string;
  name: string;
  input_text: string;
  variables: Record<string, string>;
  expected_keywords: string[];
  expected_tool_name: string | null;
  require_structured_output: boolean;
  require_citations: boolean;
  is_injection_test: boolean;
  created_at: string;
}

export interface EvalDataset {
  id: string;
  organization_id: string;
  workspace_id: string | null;
  name: string;
  description: string;
  case_count: number;
  cases: EvalCase[];
  created_at: string;
  updated_at: string;
}

export interface EvalCaseResult {
  id: string;
  case_id: string;
  case_name: string;
  passed: boolean;
  score: number;
  checks: Record<string, boolean>;
  output_preview: string;
  error_message: string | null;
}

export interface EvalRun {
  id: string;
  organization_id: string;
  dataset_id: string;
  agent_id: string | null;
  prompt_template_id: string | null;
  prompt_version_number: number | null;
  provider: string;
  evaluation_category: "SIMULATION_BASED" | "REAL_PROVIDER";
  disclaimer: string;
  total_cases: number;
  passed_cases: number;
  failed_cases: number;
  pass_rate: number;
  summary_metrics: Record<string, unknown>;
  created_at: string;
  completed_at: string | null;
  results: EvalCaseResult[];
}

export interface EvalCompareResult {
  baseline_run_id: string;
  candidate_run_id: string;
  baseline_category: string;
  candidate_category: string;
  baseline_pass_rate: number;
  candidate_pass_rate: number;
  pass_rate_delta: number;
  regressions_count: number;
  improvements_count: number;
  case_deltas: Array<{
    case_id: string;
    case_name: string;
    baseline_passed: boolean;
    candidate_passed: boolean;
    status: "REGRESSED" | "IMPROVED" | "UNCHANGED";
  }>;
}

// ---- Stage 5: MCP Gateway, Tool Governance & Exposure ----

export type MCPTransportType = "STREAMABLE_HTTP" | "STDIO" | "LOCAL_IN_MEMORY_TEST";
export type ToolRiskClass =
  | "READ_ONLY"
  | "LOW_RISK_WRITE"
  | "SENSITIVE_WRITE"
  | "DESTRUCTIVE"
  | "EXTERNAL_COMMUNICATION"
  | "FINANCIAL_OR_HIGH_IMPACT";

export interface MCPServerRegistration {
  id: string;
  organization_id: string;
  workspace_id: string | null;
  name: string;
  slug: string;
  description: string;
  transport_type: MCPTransportType;
  environment_mode: ExecutionMode;
  connection_config: Record<string, unknown>;
  vault_secret_id: string | null;
  status: string;
  approval_status: string;
  trust_classification: string;
  health_status: string;
  timeout_seconds: number;
  discovered_resources: Array<Record<string, unknown>>;
  discovered_prompts: Array<Record<string, unknown>>;
  last_connected_at: string | null;
  last_error_summary: string | null;
  approved_by: string | null;
  approved_at: string | null;
  created_by: string | null;
  created_at: string;
  updated_at: string;
}

export interface MCPDiscoveredTool {
  id: string;
  organization_id: string;
  workspace_id: string | null;
  server_id: string;
  namespaced_name: string;
  raw_tool_name: string;
  description: string;
  description_has_injection_signal: boolean;
  input_schema: Record<string, unknown>;
  output_metadata: Record<string, unknown>;
  schema_fingerprint: string;
  approved_schema_fingerprint: string | null;
  revalidation_required: boolean;
  risk_class: ToolRiskClass;
  required_permission: string;
  requires_approval: boolean;
  is_enabled: boolean;
  last_discovered_at: string;
  created_at: string;
  updated_at: string;
}

export interface MCPApprovalRequest {
  id: string;
  organization_id: string;
  workspace_id: string | null;
  server_id: string;
  tool_id: string;
  requested_by: string;
  action_summary: string;
  arguments_sha256: string;
  schema_fingerprint: string;
  arguments_preview: Record<string, unknown>;
  status: string;
  decided_by: string | null;
  decision_reason: string | null;
  decided_at: string | null;
  expires_at: string;
  consumed_at: string | null;
  created_at: string;
}

export interface MCPExecutionRecord {
  id: string;
  organization_id: string;
  workspace_id: string | null;
  server_id: string;
  tool_id: string | null;
  namespaced_tool_name: string;
  caller_user_id: string | null;
  agent_id: string | null;
  approval_request_id: string | null;
  request_id: string;
  environment_mode: string;
  policy_decision: "ALLOW" | "DENY" | "REQUIRE_APPROVAL";
  status: string;
  duration_ms: number;
  arguments_summary: Record<string, unknown>;
  result_summary: Record<string, unknown>;
  error_message: string | null;
  created_at: string;
  completed_at: string | null;
}

export interface MCPExposurePolicy {
  capability_key: string;
  exposed_tool_name: string;
  description: string;
  risk_class: string;
  required_permission: string;
  is_enabled: boolean;
  exposure_mode: string;
  workspace_id: string | null;
  availability_note: string;
}

// ---- Stage 6: Workflow Automation, API/Webhook Hub & Integration Marketplace ----

export interface WorkflowActionMeta {
  action_type: string;
  description: string;
  risk_class: string;
  required_permission: string;
  is_idempotent: boolean;
  timeout_seconds: number;
  default_requires_approval: boolean;
}

export interface WorkflowVersion {
  id: string;
  workflow_id: string;
  version_number: number;
  status: string;
  trigger_config: Record<string, unknown>;
  steps: Array<Record<string, unknown>>;
  changelog: string;
  published_at: string | null;
  created_at: string;
}

export interface AutomationWorkflow {
  id: string;
  organization_id: string;
  workspace_id: string | null;
  name: string;
  slug: string;
  description: string;
  environment_mode: ExecutionMode;
  status: string;
  latest_version: number;
  published_version: number | null;
  max_steps: number;
  timeout_seconds: number;
  owner_user_id: string | null;
  created_at: string;
  updated_at: string;
  versions: WorkflowVersion[];
}

export interface WorkflowStepRun {
  id: string;
  step_index: number;
  step_id: string;
  action_type: string;
  risk_class: string;
  status: string;
  retry_count: number;
  input_summary: Record<string, unknown>;
  output_summary: Record<string, unknown>;
  error_message: string | null;
  duration_ms: number;
  approval_id: string | null;
  created_at: string;
}

export interface WorkflowRun {
  id: string;
  organization_id: string;
  workspace_id: string | null;
  workflow_id: string;
  version_number: number;
  trigger_type: string;
  environment_mode: string;
  correlation_id: string;
  status: string;
  input_payload: Record<string, unknown>;
  output_payload: Record<string, unknown>;
  error_message: string | null;
  retry_count: number;
  nesting_depth: number;
  actor_user_id: string | null;
  started_at: string;
  completed_at: string | null;
  steps: WorkflowStepRun[];
}

export interface WorkflowApproval {
  id: string;
  workflow_id: string;
  version_number: number;
  run_id: string;
  step_id: string;
  action_type: string;
  arguments_sha256: string;
  arguments_preview: Record<string, unknown>;
  status: string;
  expires_at: string;
  created_at: string;
}

export interface APIConnector {
  id: string;
  organization_id: string;
  workspace_id: string | null;
  name: string;
  slug: string;
  description: string;
  base_url: string;
  auth_type: "NONE" | "API_KEY_VAULT" | "BEARER_VAULT";
  auth_header_name: string;
  vault_secret_id: string | null;
  allowed_methods: string[];
  allowed_endpoint_patterns: string[];
  environment_mode: ExecutionMode;
  trusted_local_infra: boolean;
  timeout_seconds: number;
  max_response_bytes: number;
  rate_limit_per_minute: number;
  status: string;
  health_status: string;
  last_tested_at: string | null;
  last_error_summary: string | null;
  created_at: string;
  updated_at: string;
}

export interface WebhookEndpoint {
  id: string;
  organization_id: string;
  workspace_id: string | null;
  direction: "INBOUND" | "OUTBOUND";
  name: string;
  slug: string;
  target_url: string | null;
  trusted_local_infra: boolean;
  vault_secret_id: string;
  signature_configured: boolean;
  allowed_events: string[];
  target_workflow_id: string | null;
  environment_mode: ExecutionMode;
  timeout_seconds: number;
  max_retries: number;
  is_enabled: boolean;
  inbound_path: string | null;
  created_at: string;
  updated_at: string;
}

export interface WebhookDelivery {
  id: string;
  webhook_id: string;
  direction: string;
  event_type: string;
  idempotency_key: string | null;
  payload_sha256: string;
  signature_valid: boolean;
  status: string;
  attempt_count: number;
  http_status: number | null;
  response_summary: Record<string, unknown>;
  error_message: string | null;
  workflow_run_id: string | null;
  created_at: string;
}

export interface MarketplaceEntry {
  key: string;
  name: string;
  category: string;
  integration_kind: string;
  business_problem: string;
  supported_capabilities: string[];
  required_configuration: string[];
  auth_method: string;
  required_permissions: string[];
  risk_class: string;
  supported_environments: string[];
  connection_status: string;
  setup_status: string;
  provider_limitations: string[];
  pricing_caveats: string[];
  documentation_path: string;
}

export interface ProviderConnection {
  id: string;
  provider_key: "n8n" | "make" | "zapier";
  name: string;
  slug: string;
  environment_mode: ExecutionMode;
  approval_status: string;
  status: string;
  config: Record<string, unknown>;
  vault_secret_id: string | null;
  last_health_status: string;
  last_error_summary: string | null;
  created_at: string;
}

// Stage 7: WhatsApp Business Hub, Voice AI, Omnichannel Notification Center
export interface WhatsAppAccount {
  id: string;
  organization_id: string;
  workspace_id: string | null;
  name: string;
  phone_number_id: string;
  waba_id: string;
  display_phone_number: string;
  environment_mode: ExecutionMode;
  api_version: string;
  has_access_token_secret: boolean;
  has_app_secret: boolean;
  has_verify_token_secret: boolean;
  default_agent_id: string | null;
  auto_reply_enabled: boolean;
  require_approval_for_outbound: boolean;
  status: string;
  created_at: string;
  updated_at: string;
}

export interface WhatsAppTemplate {
  id: string;
  account_id: string;
  name: string;
  language_code: string;
  category: "UTILITY" | "MARKETING" | "AUTHENTICATION";
  body_template: string;
  placeholder_count: number;
  approval_status: "APPROVED" | "PENDING" | "REJECTED";
  created_at: string;
}

export interface WhatsAppConsent {
  id: string;
  phone_masked: string;
  crm_contact_id: string | null;
  service_opt_in: boolean;
  marketing_opt_in: boolean;
  opted_out: boolean;
  consent_source: string;
  recorded_at: string;
  updated_at: string;
}

export interface WhatsAppConversation {
  id: string;
  account_id: string;
  wa_id_masked: string;
  customer_display_name: string;
  crm_contact_id: string | null;
  status: string;
  last_inbound_at: string | null;
  window_expires_at: string | null;
  window_active: boolean;
  assigned_user_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface WhatsAppMessage {
  id: string;
  conversation_id: string;
  account_id: string;
  external_message_id: string | null;
  direction: "INBOUND" | "OUTBOUND";
  message_type: string;
  body_text: string;
  template_name: string | null;
  status: string;
  execution_mode: ExecutionMode;
  requires_approval: boolean;
  approved_by: string | null;
  approved_at: string | null;
  rejection_reason: string | null;
  retry_count: number;
  error_message: string | null;
  ai_execution_id: string | null;
  created_at: string;
}

export interface VoiceTranscriptSegment {
  id: string;
  session_id: string;
  sequence_number: number;
  speaker: "CALLER" | "AGENT" | "SYSTEM";
  raw_text_redacted: string;
  audio_filename: string | null;
  audio_content_type: string | null;
  audio_bytes_size: number;
  confidence_score: number;
  stt_provider: string;
  created_at: string;
}

export interface VoiceSession {
  id: string;
  session_ref: string;
  direction: string;
  channel_mode: ExecutionMode;
  provider_name: string;
  caller_masked: string;
  crm_contact_id: string | null;
  agent_id: string | null;
  status: string;
  consent_recorded: boolean;
  consent_timestamp: string | null;
  pii_redacted: boolean;
  detected_intent: string | null;
  summary_text: string;
  ai_response_draft: string;
  crm_activity_id: string | null;
  crm_activity_approved: boolean;
  handoff_reason: string | null;
  handoff_assigned_user_id: string | null;
  error_message: string | null;
  created_at: string;
  segments: VoiceTranscriptSegment[];
}

export interface NotificationDelivery {
  id: string;
  notification_id: string;
  channel: "IN_APP" | "WEBHOOK" | "EMAIL" | "WHATSAPP" | "VOICE_ALERT";
  target_address: string;
  execution_mode: ExecutionMode;
  status: string;
  attempt_count: number;
  max_attempts: number;
  last_error: string | null;
  provider_message_id: string | null;
  delivered_at: string | null;
  created_at: string;
}

export interface NotificationItem {
  id: string;
  recipient_user_id: string;
  category: string;
  severity: "INFO" | "WARNING" | "HIGH" | "CRITICAL";
  title: string;
  body: string;
  source_module: string;
  source_entity_type: string | null;
  source_entity_id: string | null;
  is_read: boolean;
  read_at: string | null;
  created_at: string;
  deliveries: NotificationDelivery[];
}

export interface NotificationPreference {
  id: string;
  user_id: string;
  in_app_enabled: boolean;
  webhook_enabled: boolean;
  email_enabled: boolean;
  whatsapp_enabled: boolean;
  voice_alerts_enabled: boolean;
  webhook_endpoint_id: string | null;
  email_address: string | null;
  whatsapp_phone_masked: string | null;
  muted_categories: string[];
  updated_at: string;
}

// Stage 8: Unified Human Approval Center, Security Testing Center & AI Reliability Lab (RL-1)
export interface UnifiedApprovalEvent {
  id: string;
  approval_id: string;
  event_type: string;
  actor_user_id: string | null;
  note: string;
  metadata_json: Record<string, unknown>;
  created_at: string;
}

export interface UnifiedApprovalItem {
  id: string;
  source_module: "mcp_gateway" | "workflows" | "whatsapp" | "voice" | "manual_high_risk";
  source_entity_type: string;
  source_entity_id: string;
  action_type: string;
  title: string;
  description: string;
  risk_level: "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";
  payload_sha256: string;
  payload_preview_json: Record<string, unknown>;
  status: "PENDING" | "APPROVED" | "REJECTED" | "EXPIRED" | "CANCELLED" | "CONSUMED";
  requested_by: string | null;
  assigned_approver_id: string | null;
  prevent_self_approval: boolean;
  decided_by: string | null;
  decision_reason: string | null;
  decided_at: string | null;
  expires_at: string;
  is_expired: boolean;
  escalated_at: string | null;
  escalated_to_user_id: string | null;
  escalation_count: number;
  consumed_at: string | null;
  execution_status: "NONE" | "EXECUTED" | "FAILED";
  execution_error: string | null;
  retry_count: number;
  created_at: string;
  events: UnifiedApprovalEvent[];
}

export interface SecurityTestResultItem {
  id: string;
  category: string;
  check_key: string;
  title: string;
  status: "PASS" | "FAIL" | "WARNING" | "NOT_TESTED";
  severity: "INFO" | "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";
  executed: boolean;
  evidence_json: Record<string, unknown>;
  remediation: string;
  duration_ms: number;
  executed_at: string;
}

export interface SecurityTestRunItem {
  id: string;
  suite_name: string;
  execution_mode: ExecutionMode;
  status: string;
  total_checks: number;
  passed_count: number;
  failed_count: number;
  warning_count: number;
  not_tested_count: number;
  overall_risk_level: string;
  summary_json: Record<string, unknown>;
  started_at: string;
  completed_at: string;
  results: SecurityTestResultItem[];
}

export interface ReliabilitySuiteItem {
  id: string;
  slug: string;
  name: string;
  description: string;
  target_type: string;
  is_builtin: boolean;
  case_count: number;
  cases: Record<string, unknown>[];
  thresholds: Record<string, unknown>;
  created_at: string;
}

export interface ReliabilityCaseResultItem {
  id: string;
  case_key: string;
  category: string;
  title: string;
  status: "PASS" | "FAIL" | "WARNING";
  severity: string;
  score: number;
  evidence_json: Record<string, unknown>;
  remediation: string;
  latency_ms: number;
  executed_at: string;
}

export interface ReliabilityRunItem {
  id: string;
  suite_slug: string;
  suite_name: string;
  target_ref: string;
  execution_mode: ExecutionMode;
  provider_label: string;
  disclaimer: string;
  dataset_sha256: string;
  status: string;
  total_cases: number;
  passed_cases: number;
  failed_cases: number;
  warning_cases: number;
  overall_score: number;
  pass_rate: number;
  release_gate_passed: boolean;
  severity_counts_json: Record<string, number>;
  metrics_json?: {
    avg_latency_ms?: number | null;
    p95_latency_ms?: number | null;
    total_tokens?: number | null;
    estimated_cost_usd?: number | null;
    cost_status?: string;
    chaos_probes_executed?: number;
    chaos_probes_passed?: number;
    release_recommendation?: "PROMOTE" | "HOLD_REVIEW" | "BLOCK_RELEASE" | string;
  };
  started_at: string;
  completed_at: string;
  cases: ReliabilityCaseResultItem[];
}

export interface ReliabilityReportItem {
  id: string;
  run_id: string;
  report_format: string;
  report_sha256: string;
  summary_json: Record<string, unknown>;
  markdown_body: string;
  created_at: string;
}

export interface ReliabilityCompareResult {
  baseline_run_id: string;
  candidate_run_id: string;
  score_delta: number;
  pass_rate_delta: number;
  latency_p95_delta_ms?: number | null;
  token_delta?: number | null;
  cost_delta_usd?: number | null;
  regression_count: number;
  improvement_count: number;
  has_regression: boolean;
  case_deltas: Array<{
    case_key: string;
    baseline_status: string;
    candidate_status: string;
    baseline_score: number;
    candidate_score: number;
    delta: number;
    change: "IMPROVED" | "REGRESSED" | "UNCHANGED";
  }>;
}

// Stage 9: Reliability Center (Module 17), Observability (Module 21) & AI Reliability Lab RL-2
export interface ReliabilityTrendPoint {
  run_id: string;
  suite_slug: string;
  target_ref: string;
  started_at: string;
  overall_score: number;
  pass_rate: number;
  release_gate_passed: boolean;
  release_recommendation: string;
  p95_latency_ms: number | null;
  estimated_cost_usd: number | null;
}

export interface ReliabilityTrendsData {
  suite_slug: string | null;
  point_count: number;
  latest_recommendation: string;
  points: ReliabilityTrendPoint[];
}

export interface ReliabilityReleaseGateSuiteStatus {
  suite_slug: string;
  suite_name?: string;
  status: string;
  executed: boolean;
  run_id: string | null;
  report_sha256: string | null;
  overall_score: number | null;
  pass_rate: number | null;
  not_tested_cases?: number;
  release_recommendation: string;
  execution_mode?: string;
  provider_label?: string;
  app_version?: string | null;
  completed_at?: string | null;
}

export interface ReliabilityLiveGateSummary {
  execution_mode: "LIVE";
  provider_configured: boolean;
  configured_model: string | null;
  decision: string;
  suites: ReliabilityReleaseGateSuiteStatus[];
}

export interface ReliabilityReleaseGateSummary {
  organization_id: string;
  app_version?: string;
  execution_mode: string;
  decision: string;
  total_required_suites: number;
  executed_suites: number;
  not_tested_suites: number;
  suites: ReliabilityReleaseGateSuiteStatus[];
  live_provider_gate?: ReliabilityLiveGateSummary;
}

export interface ReliabilityOverview {
  dlq_by_status: Record<string, number>;
  circuit_breakers_by_state: Record<string, number>;
  errors_by_category: Record<string, number>;
}

export interface ReliabilityErrorEvent {
  id: string;
  correlation_id: string;
  source_module: string;
  operation_name: string;
  dependency_key: string;
  error_category: string;
  severity: string;
  retryable: boolean;
  attempt_number: number;
  max_attempts: number;
  duration_ms: number;
  message_redacted: string;
  metadata_json: Record<string, unknown>;
  created_at: string;
}

export interface DeadLetterJob {
  id: string;
  correlation_id: string;
  source_module: string;
  operation_name: string;
  dependency_key: string;
  idempotency_key: string;
  is_idempotent: boolean;
  payload_sha256: string;
  payload_redacted_json: Record<string, unknown>;
  error_category: string;
  last_error: string;
  status: "OPEN" | "RETRYING" | "RESOLVED" | "DISCARDED" | string;
  retry_count: number;
  max_retries: number;
  escalated: boolean;
  last_retried_at: string | null;
  resolved_at: string | null;
  resolved_by: string | null;
  created_at: string;
  updated_at: string;
}

export interface CircuitBreakerItem {
  id: string;
  dependency_key: string;
  state: "CLOSED" | "OPEN" | "HALF_OPEN" | string;
  failure_count: number;
  success_count: number;
  failure_threshold: number;
  recovery_timeout_seconds: number;
  last_failure_at: string | null;
  last_success_at: string | null;
  opened_at: string | null;
  last_error: string | null;
  updated_at: string;
}

export interface ReliabilitySimulatePolicyResult {
  succeeded: boolean;
  attempts_made: number;
  circuit_state: string;
  error_category: string | null;
  dlq_job_id: string | null;
  backoff_ms_schedule: number[];
  correlation_id: string;
  detail: string;
}

export interface LatencyStats {
  sample_count: number;
  avg_ms: number | null;
  min_ms: number | null;
  max_ms: number | null;
  p50_ms: number | null;
  p95_ms: number | null;
  p99_ms: number | null;
  provenance: string;
  note?: string;
}

export interface EndpointMetricItem {
  method: string;
  route: string;
  request_count: number;
  error_count: number;
  error_rate_pct: number;
  health_status: "HEALTHY" | "DEGRADED" | "UNHEALTHY" | string;
  latency: LatencyStats;
}

export interface ObservabilityEndpointsData {
  window_hours: number;
  total_requests: number;
  error_count: number;
  error_rate_pct: number | null;
  provenance: string;
  latency: LatencyStats;
  endpoints: EndpointMetricItem[];
}

export interface ModelPricingItem {
  id: string;
  provider_key: string;
  model_name: string;
  pricing_version: string;
  input_cost_per_1k_usd: number;
  output_cost_per_1k_usd: number;
  currency: string;
  source_note: string;
  is_active: boolean;
  updated_at: string;
}

export interface AIUsageModelBreakdown {
  provider_key: string;
  model_name: string;
  executions: number;
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
  cost_status: string;
  estimated_cost_usd: number | null;
  pricing_version: string | null;
}

export interface AIUsageData {
  window_hours: number;
  total_executions: number;
  completed_executions: number;
  failed_or_blocked_executions: number;
  success_rate_pct: number | null;
  success_rate_provenance: string;
  latency: LatencyStats;
  tokens: {
    input_tokens: number;
    output_tokens: number;
    total_tokens: number;
    provenance: string;
  };
  estimated_cost: {
    status: string;
    provenance: string;
    estimated_cost_usd: number | null;
    note: string;
  };
  by_model: AIUsageModelBreakdown[];
}

export interface ObservabilitySummaryData {
  window_hours: number;
  api: ObservabilityEndpointsData;
  workflows: {
    total_runs: number;
    succeeded: number;
    failed: number;
    by_status: Record<string, number>;
    success_rate_pct: number | null;
    provenance: string;
  };
  ai_agents: AIUsageData;
  mcp_tools: {
    total_executions: number;
    by_status: Record<string, number>;
    provenance: string;
  };
  integrations: {
    connectors_by_health: Record<string, number>;
    webhook_deliveries_by_status: Record<string, number>;
    providers_by_health: Record<string, number>;
    provenance: string;
  };
  reliability: {
    dlq_by_status: Record<string, number>;
    circuit_breakers_by_state: Record<string, number>;
    error_events_in_window: number;
    provenance: string;
  };
  notifications: {
    deliveries_by_status: Record<string, number>;
    provenance: string;
  };
  metric_classification_legend: Record<string, string>;
}

export interface GoogleOAuthStatus {
  provider: string;
  configured: boolean;
  beta_mode_enabled: boolean;
  redirect_uri: string;
  pkce_required: boolean;
  state_and_nonce_enforced: boolean;
  verification_status: string;
}

export interface BYOKProviderDescriptor {
  provider: string;
  display_name: string;
  support_status: string;
  supported_models: string[];
  default_model: string | null;
  requires_api_key: boolean;
  default_base_url?: string | null;
  supports_custom_base_url?: boolean;
  supports_custom_model_id?: boolean;
  supports_tool_calling?: boolean;
  supports_structured_output?: boolean;
  supports_streaming?: boolean;
  supports_multimodal?: boolean;
  context_window_hint?: string;
  notes: string;
}

export interface BYOKCredentialItem {
  id: string;
  organization_id: string;
  workspace_id: string | null;
  provider: string;
  label: string;
  model_name: string;
  base_url?: string | null;
  masked_preview: string;
  status: string;
  is_default: boolean;
  last_tested_at: string | null;
  last_test_status: string | null;
  last_test_message: string | null;
  created_at: string;
  updated_at: string;
}

export interface BYOKTestResult {
  credential_id: string;
  provider: string;
  model_name: string;
  ok: boolean;
  test_status: string;
  message: string;
  tested_at: string;
}

export interface QuotaMetricStatus {
  metric_key: string;
  user_used_today: number;
  user_daily_limit: number | null;
  org_used_today: number;
  org_daily_limit: number | null;
  exempt: boolean;
}

export interface UserUsageSummary {
  usage_date: string;
  account_tier: string;
  is_platform_owner: boolean;
  beta_quotas_enforced: boolean;
  active_concurrent_executions: number;
  max_concurrent_executions: number | null;
  physical_safety_limits: Record<string, number>;
  metrics: QuotaMetricStatus[];
  byok_notice: string;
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

export interface OwnerAnalyticsData {
  generated_at: string;
  privacy_guarantee: string;
  users_and_orgs: {
    total_users: number;
    total_organizations: number;
    beta_users: number;
    owner_users: number;
    daily_active_users: number;
    monthly_active_users: number;
    registrations_over_time: Array<{ date: string; count: number }>;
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
  support_summary: { open_reports: number };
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
    cpu_load_avg: number[] | null;
    ram_total_mb: number | null;
    ram_available_mb: number | null;
    ram_used_percent: number | null;
    disk_total_gb: number;
    disk_free_gb: number;
    disk_used_percent: number;
    worker_pid: number;
    worker_uptime_seconds: number;
    database_backend: string;
    database_healthy: boolean;
    rate_limiter_backend: string;
    rate_limiter_healthy: boolean;
  };
}

export interface SupportReportItem {
  id: string;
  organization_id: string;
  workspace_id: string | null;
  reporter_user_id: string;
  reporter_email: string;
  category: string;
  severity: string;
  title: string;
  description: string;
  execution_reference_id: string | null;
  safe_diagnostics: Record<string, unknown>;
  status: string;
  admin_notes: string | null;
  resolved_by: string | null;
  resolved_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface SupportSystemStatus {
  overall_status: string;
  components: Array<{ name: string; status: string; version?: string }>;
  troubleshooting: Array<{ code: string; title: string; guidance: string }>;
}

// Phase 2: Omnichannel Connectors (Telegram, Gmail), Unified Inbox & Business Templates
export interface TelegramBotConnectionItem {
  id: string;
  organization_id: string;
  workspace_id: string | null;
  name: string;
  bot_username: string | null;
  masked_token_preview: string;
  webhook_path: string;
  webhook_secret_token?: string | null;
  default_agent_id: string | null;
  auto_reply_enabled: boolean;
  environment_mode: string;
  connection_status: string;
  last_tested_at: string | null;
  last_error: string | null;
  created_at: string;
}

export interface GmailConnectionItem {
  id: string;
  organization_id: string;
  workspace_id: string | null;
  account_email: string;
  scopes: string;
  require_approval_to_send: boolean;
  default_agent_id: string | null;
  environment_mode: string;
  connection_status: string;
  last_tested_at: string | null;
  last_error: string | null;
  created_at: string;
}

export interface InboxChannelStatusItem {
  channel: "WHATSAPP" | "TELEGRAM" | "GMAIL" | "WEB_CHAT";
  display_name: string;
  setup_route: string;
  connected: boolean;
  status: string;
  count: number;
  mode: string;
}

export interface InboxMessageItem {
  id: string;
  conversation_id: string;
  direction: string;
  sender_type: string;
  content_redacted: string;
  external_message_id: string | null;
  approval_status: string;
  delivery_status: string;
  execution_mode: string;
  agent_execution_id: string | null;
  metadata_json: Record<string, unknown>;
  created_at: string;
}

export interface InboxConversationItem {
  id: string;
  organization_id: string;
  workspace_id: string | null;
  channel: "WHATSAPP" | "TELEGRAM" | "GMAIL" | "WEB_CHAT";
  channel_connection_id: string | null;
  external_thread_id: string;
  customer_name: string;
  customer_handle_masked: string;
  subject: string | null;
  status: string;
  priority: string;
  assigned_user_id: string | null;
  crm_contact_id: string | null;
  labels: string[];
  ai_summary: string | null;
  ai_suggested_reply: string | null;
  auto_reply_enabled: boolean;
  environment_mode: string;
  last_message_at: string;
  messages: InboxMessageItem[];
}

export interface BusinessWorkflowTemplateItem {
  id: string;
  slug: string;
  category: string;
  trigger_type: string;
  required_channels: string[];
  missing_channels: string[];
  setup_status: "READY" | "NEEDS_CHANNEL_SETUP";
  setup_wizard_steps: Array<{ channel: string; route: string; connected: boolean }>;
  title_en: string;
  title_tr: string;
  description_en: string;
  description_tr: string;
  steps: Array<Record<string, unknown>>;
}
