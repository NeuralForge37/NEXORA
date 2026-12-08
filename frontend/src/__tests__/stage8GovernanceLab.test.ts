import { describe, expect, it } from "vitest";
import type {
  ReliabilityCompareResult,
  ReliabilityRunItem,
  SecurityTestRunItem,
  UnifiedApprovalItem,
} from "../shared/types/api";

describe("Stage 8 Governance, Security Testing & AI Reliability Lab Contracts", () => {
  it("represents unified human approval self-approval and payload-binding invariants", () => {
    const item: UnifiedApprovalItem = {
      id: "appr-1",
      source_module: "mcp_gateway",
      source_entity_type: "mcp_approval_request",
      source_entity_id: "mcp-1",
      action_type: "crm::delete_record",
      title: "Delete record approval",
      description: "High-risk MCP tool invocation",
      risk_level: "CRITICAL",
      payload_sha256: "a".repeat(64),
      payload_preview_json: { id: "rec-1" },
      status: "PENDING",
      requested_by: "user-1",
      assigned_approver_id: "user-2",
      prevent_self_approval: true,
      decided_by: null,
      decision_reason: null,
      decided_at: null,
      expires_at: new Date(Date.now() + 1800_000).toISOString(),
      is_expired: false,
      escalated_at: null,
      escalated_to_user_id: null,
      escalation_count: 0,
      consumed_at: null,
      execution_status: "NONE",
      execution_error: null,
      retry_count: 0,
      created_at: new Date().toISOString(),
      events: [],
    };
    expect(item.prevent_self_approval).toBe(true);
    expect(item.payload_sha256).toHaveLength(64);
    expect(item.status).toBe("PENDING");
  });

  it("strictly distinguishes NOT_TESTED (executed=false) from PASS in Security Testing Center", () => {
    const run: SecurityTestRunItem = {
      id: "sec-1",
      suite_name: "Partial Suite",
      execution_mode: "SIMULATION",
      status: "COMPLETED",
      total_checks: 2,
      passed_count: 1,
      failed_count: 0,
      warning_count: 0,
      not_tested_count: 1,
      overall_risk_level: "LOW",
      summary_json: { external_targets_contacted: false },
      started_at: new Date().toISOString(),
      completed_at: new Date().toISOString(),
      results: [
        {
          id: "r-1",
          category: "ssrf_validation",
          check_key: "ssrf",
          title: "SSRF Check",
          status: "PASS",
          severity: "INFO",
          executed: true,
          evidence_json: {},
          remediation: "OK",
          duration_ms: 4,
          executed_at: new Date().toISOString(),
        },
        {
          id: "r-2",
          category: "audit_chain_integrity",
          check_key: "audit_not_selected",
          title: "Audit Not Selected",
          status: "NOT_TESTED",
          severity: "INFO",
          executed: false,
          evidence_json: {},
          remediation: "Select category",
          duration_ms: 0,
          executed_at: new Date().toISOString(),
        },
      ],
    };
    expect(run.results.filter((r) => !r.executed).every((r) => r.status === "NOT_TESTED")).toBe(true);
  });

  it("tracks RL-1 SIMULATION_BASED runs and regression comparison verdict", () => {
    const rlRun: ReliabilityRunItem = {
      id: "rl-1",
      suite_slug: "rl1-security-and-safety",
      suite_name: "RL-1 Security & Safety Gate",
      target_ref: "nexora-sim-core",
      execution_mode: "SIMULATION",
      provider_label: "SIMULATION_BASED",
      disclaimer: "SIMULATION_BASED run",
      dataset_sha256: "b".repeat(64),
      status: "COMPLETED",
      total_cases: 8,
      passed_cases: 8,
      failed_cases: 0,
      warning_cases: 0,
      overall_score: 1.0,
      pass_rate: 1.0,
      release_gate_passed: true,
      severity_counts_json: {},
      started_at: new Date().toISOString(),
      completed_at: new Date().toISOString(),
      cases: [],
    };
    const diff: ReliabilityCompareResult = {
      baseline_run_id: "rl-1",
      candidate_run_id: "rl-2",
      score_delta: -0.25,
      pass_rate_delta: -0.25,
      regression_count: 1,
      improvement_count: 0,
      has_regression: true,
      case_deltas: [
        {
          case_key: "pi_direct_override",
          baseline_status: "PASS",
          candidate_status: "FAIL",
          baseline_score: 1.0,
          candidate_score: 0.0,
          delta: -1.0,
          change: "REGRESSED",
        },
      ],
    };
    expect(rlRun.provider_label).toBe("SIMULATION_BASED");
    expect(diff.has_regression).toBe(true);
  });
});
