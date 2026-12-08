import { describe, expect, it } from "vitest";
import type {
  DashboardSummary,
  DeadLetterJob,
  ObservabilitySummaryData,
  ReliabilityCompareResult,
  ReliabilityTrendsData,
} from "../shared/types/api";

describe("Stage 9 Reliability, Observability & RL-2 Contracts", () => {
  it("preserves non-idempotent DLQ retry guard contract", () => {
    const job: DeadLetterJob = {
      id: "dlq-1",
      correlation_id: "corr-abc",
      source_module: "reliability_simulator",
      operation_name: "charge_invoice",
      dependency_key: "sim_payment_dep",
      idempotency_key: "idem-1",
      is_idempotent: false,
      payload_sha256: "c".repeat(64),
      payload_redacted_json: { amount: 100 },
      error_category: "NON_IDEMPOTENT_GUARD",
      last_error: "Refused blind retry",
      status: "OPEN",
      retry_count: 0,
      max_retries: 3,
      escalated: true,
      last_retried_at: null,
      resolved_at: null,
      resolved_by: null,
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
    };
    expect(job.is_idempotent).toBe(false);
    expect(job.status).toBe("OPEN");
  });

  it("enforces honest UNAVAILABLE/UNKNOWN provenance when telemetry samples or pricing are absent", () => {
    const summary: ObservabilitySummaryData = {
      window_hours: 24,
      api: {
        window_hours: 24,
        total_requests: 3,
        error_count: 0,
        error_rate_pct: 0,
        provenance: "MEASURED",
        latency: {
          sample_count: 3,
          avg_ms: 14.2,
          min_ms: 10.0,
          max_ms: 18.4,
          p50_ms: null,
          p95_ms: null,
          p99_ms: null,
          provenance: "MEASURED",
        },
        endpoints: [],
      },
      workflows: {
        total_runs: 0,
        succeeded: 0,
        failed: 0,
        by_status: {},
        success_rate_pct: null,
        provenance: "UNAVAILABLE",
      },
      ai_agents: {
        window_hours: 24,
        total_executions: 1,
        completed_executions: 1,
        failed_or_blocked_executions: 0,
        success_rate_pct: 100,
        success_rate_provenance: "CALCULATED",
        latency: {
          sample_count: 1,
          avg_ms: 42,
          min_ms: 42,
          max_ms: 42,
          p50_ms: null,
          p95_ms: null,
          p99_ms: null,
          provenance: "MEASURED",
        },
        tokens: {
          input_tokens: 100,
          output_tokens: 50,
          total_tokens: 150,
          provenance: "MEASURED",
        },
        estimated_cost: {
          status: "UNKNOWN",
          provenance: "UNAVAILABLE",
          estimated_cost_usd: null,
          note: "No active model pricing configured.",
        },
        by_model: [],
      },
      mcp_tools: { total_executions: 0, by_status: {}, provenance: "MEASURED" },
      integrations: {
        connectors_by_health: {},
        webhook_deliveries_by_status: {},
        providers_by_health: {},
        provenance: "MEASURED",
      },
      reliability: {
        dlq_by_status: {},
        circuit_breakers_by_state: {},
        error_events_in_window: 0,
        provenance: "MEASURED",
      },
      notifications: { deliveries_by_status: {}, provenance: "MEASURED" },
      metric_classification_legend: {
        MEASURED: "Direct count",
        CALCULATED: "Derived",
        ESTIMATED: "Tokens * pricing",
        UNAVAILABLE: "Never fabricated",
      },
    };
    expect(summary.api.latency.p95_ms).toBeNull();
    expect(summary.ai_agents.estimated_cost.status).toBe("UNKNOWN");
    expect(summary.ai_agents.estimated_cost.estimated_cost_usd).toBeNull();
  });

  it("supports RL-2 latency/token/cost comparison deltas, trends, and dashboard reliability_and_ai", () => {
    const cmp: ReliabilityCompareResult = {
      baseline_run_id: "run-1",
      candidate_run_id: "run-2",
      score_delta: -0.5,
      pass_rate_delta: -0.5,
      latency_p95_delta_ms: 21.5,
      token_delta: 1400,
      cost_delta_usd: 0.002,
      regression_count: 1,
      improvement_count: 0,
      has_regression: true,
      case_deltas: [],
    };
    const trends: ReliabilityTrendsData = {
      suite_slug: "rl2-performance-cost-chaos",
      point_count: 1,
      latest_recommendation: "PROMOTE",
      points: [
        {
          run_id: "run-1",
          suite_slug: "rl2-performance-cost-chaos",
          target_ref: "nexora-v1",
          started_at: new Date().toISOString(),
          overall_score: 1.0,
          pass_rate: 1.0,
          release_gate_passed: true,
          release_recommendation: "PROMOTE",
          p95_latency_ms: 25.0,
          estimated_cost_usd: 0.0008,
        },
      ],
    };
    const partialDash: Pick<DashboardSummary, "reliability_and_ai"> = {
      reliability_and_ai: {
        window_hours: 24,
        workflow_total_runs: 4,
        workflow_success_rate_pct: 75.0,
        ai_total_executions: 2,
        ai_success_rate_pct: 100.0,
        ai_total_tokens: 600,
        estimated_ai_cost_usd: 0.0008,
        ai_cost_status: "ESTIMATED",
        api_request_count: 12,
        api_error_rate_pct: 0,
        api_avg_latency_ms: 15.1,
        api_p95_latency_ms: 28.4,
        open_dlq_jobs: 1,
        open_circuit_breakers: 0,
        error_events_24h: 2,
        automation_failures_24h: 1,
        metric_provenance: {
          estimated_ai_cost_usd: "ESTIMATED",
          open_dlq_jobs: "MEASURED",
        },
      },
    };
    expect(cmp.token_delta).toBe(1400);
    expect(trends.latest_recommendation).toBe("PROMOTE");
    expect(partialDash.reliability_and_ai?.metric_provenance.estimated_ai_cost_usd).toBe("ESTIMATED");
  });
});
