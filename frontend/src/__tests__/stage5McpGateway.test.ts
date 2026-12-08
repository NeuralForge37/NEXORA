import { describe, expect, it } from "vitest";
import type {
  MCPDiscoveredTool,
  MCPExposurePolicy,
  MCPServerRegistration,
} from "../shared/types/api";

describe("Stage 5 MCP Gateway frontend contracts", () => {
  it("models untrusted newly registered MCP server lifecycle honestly", () => {
    const server: MCPServerRegistration = {
      id: "srv-1",
      organization_id: "org-1",
      workspace_id: "ws-1",
      name: "Local Governance MCP",
      slug: "local-governance-mcp",
      description: "Controlled local protocol test server",
      transport_type: "LOCAL_IN_MEMORY_TEST",
      environment_mode: "LOCAL",
      connection_config: { test_profile: "standard_governance_fixture" },
      vault_secret_id: null,
      status: "DRAFT",
      approval_status: "PENDING",
      trust_classification: "UNTRUSTED",
      health_status: "UNKNOWN",
      timeout_seconds: 15,
      discovered_resources: [],
      discovered_prompts: [],
      last_connected_at: null,
      last_error_summary: null,
      approved_by: null,
      approved_at: null,
      created_by: "user-1",
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
    };
    expect(server.status).toBe("DRAFT");
    expect(server.approval_status).toBe("PENDING");
    expect(server.trust_classification).toBe("UNTRUSTED");
  });

  it("models schema-drift revalidation and disabled-by-default discovered tools", () => {
    const tool: MCPDiscoveredTool = {
      id: "tool-1",
      organization_id: "org-1",
      workspace_id: "ws-1",
      server_id: "srv-1",
      namespaced_name: "local-governance-mcp::update_customer_tier",
      raw_tool_name: "update_customer_tier",
      description: "Update customer tier",
      description_has_injection_signal: false,
      input_schema: { type: "object", properties: {}, required: [] },
      output_metadata: {},
      schema_fingerprint: "abc123",
      approved_schema_fingerprint: null,
      revalidation_required: true,
      risk_class: "SENSITIVE_WRITE",
      required_permission: "mcp:tools:execute",
      requires_approval: true,
      is_enabled: false,
      last_discovered_at: new Date().toISOString(),
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
    };
    expect(tool.is_enabled).toBe(false);
    expect(tool.revalidation_required).toBe(true);
    expect(tool.requires_approval).toBe(true);
  });

  it("enforces LOCAL_ONLY read-only outbound MCP exposure metadata", () => {
    const exp: MCPExposurePolicy = {
      capability_key: "crm_search_companies",
      exposed_tool_name: "nexora_crm_search_companies",
      description: "Read-only CRM search",
      risk_class: "READ_ONLY",
      required_permission: "crm:read",
      is_enabled: false,
      exposure_mode: "LOCAL_ONLY",
      workspace_id: null,
      availability_note: "LOCAL_ONLY: unauthenticated remote MCP exposure is disabled.",
    };
    expect(exp.risk_class).toBe("READ_ONLY");
    expect(exp.exposure_mode).toBe("LOCAL_ONLY");
  });
});
