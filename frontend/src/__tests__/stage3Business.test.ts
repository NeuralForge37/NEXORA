import { describe, expect, it } from "vitest";
import { parseProblemDetails } from "../shared/api/client";
import type { CapabilityItem, DashboardSummary } from "../shared/types/api";

describe("Stage 3 business contracts & error handling", () => {
  it("parses RFC 7807 validation field errors for business forms", () => {
    const err = parseProblemDetails(
      {
        type: "https://nexora.local/errors/request-validation",
        title: "Request Validation Failed",
        status: 422,
        detail: "One or more request fields failed validation.",
        correlation_id: "req_stage3_422",
        errors: [{ field: "body.amount", message: "Input should be >= 0", type: "greater_than_equal" }],
      },
      422
    );
    expect(err.status).toBe(422);
    expect(err.fieldErrors?.length).toBe(1);
    expect(err.fieldErrors?.[0].field).toBe("body.amount");
  });

  it("distinguishes LIVE Stage 3 capabilities from SIMULATION upcoming capabilities", () => {
    const sample: CapabilityItem[] = [
      {
        key: "crm-management",
        title: "CRM Management",
        category: "Revenue Operations",
        business_problem: "Scattered accounts",
        stage_target: "Stage 3 (Operational)",
        status: "ACTIVE",
        availability_state: "LIVE",
        supported_modes: ["LIVE"],
        active_mode: "LIVE",
        route_path: "/crm",
        required_permissions: ["crm:read"],
        required_integrations: ["Built-in NEXORA Database"],
        prerequisites: [{ label: "Active workspace created", met: true }],
        technical_details: { modules: ["Module 2"] },
      },
      {
        key: "ai-customer-support",
        title: "AI Customer Support Assistant",
        category: "Customer Experience",
        business_problem: "Recurring tickets",
        stage_target: "Stage 4 & Stage 7 (Planned)",
        status: "PLANNED_FOUNDATION_READY",
        availability_state: "SIMULATION",
        supported_modes: ["SIMULATION", "SANDBOX", "LIVE"],
        active_mode: "SIMULATION",
        route_path: null,
        required_permissions: ["capabilities:read"],
        required_integrations: ["AI Provider"],
        prerequisites: [{ label: "Active workspace created", met: true }],
        technical_details: { modules: ["Module 5"] },
      },
    ];
    const liveCaps = sample.filter((c) => c.availability_state === "LIVE");
    const simCaps = sample.filter((c) => c.availability_state === "SIMULATION");
    expect(liveCaps.map((c) => c.key)).toEqual(["crm-management"]);
    expect(simCaps.map((c) => c.key)).toEqual(["ai-customer-support"]);
  });

  it("handles null win_rate_pct and unavailable period_comparison honestly", () => {
    const emptyDashboard: Pick<DashboardSummary, "crm" | "period_comparison"> = {
      crm: {
        total_companies: 0,
        active_companies: 0,
        total_contacts: 0,
        total_leads: 0,
        new_leads: 0,
        qualified_leads: 0,
        converted_leads: 0,
        open_opportunities: 0,
        pipeline_value: "0.00",
        won_opportunities: 0,
        won_value: "0.00",
        lost_opportunities: 0,
        lost_value: "0.00",
        win_rate_pct: null,
      },
      period_comparison: { available: false, reason: "No prior records." },
    };
    expect(emptyDashboard.crm.win_rate_pct).toBeNull();
    expect(emptyDashboard.period_comparison.available).toBe(false);
  });
});
