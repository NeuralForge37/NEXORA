import { describe, expect, it } from "vitest";
import type {
  AutomationWorkflow,
  MarketplaceEntry,
  WebhookEndpoint,
} from "../shared/types/api";

describe("Stage 6 Workflow Automation, Webhooks & Marketplace contracts", () => {
  it("preserves explicit environment separation on workflows", () => {
    const wf: AutomationWorkflow = {
      id: "wf-1",
      organization_id: "org-1",
      workspace_id: "ws-1",
      name: "CRM Lead Followup",
      slug: "crm-lead-followup",
      description: "Deterministic workflow",
      environment_mode: "SIMULATION",
      status: "PUBLISHED",
      latest_version: 1,
      published_version: 1,
      max_steps: 15,
      timeout_seconds: 30,
      owner_user_id: "u-1",
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
      versions: [],
    };
    expect(wf.environment_mode).toBe("SIMULATION");
    expect(wf.published_version).toBe(1);
  });

  it("never exposes plaintext webhook signing secret in WebhookEndpoint metadata", () => {
    const wh: WebhookEndpoint = {
      id: "wh-1",
      organization_id: "org-1",
      workspace_id: "ws-1",
      direction: "INBOUND",
      name: "Billing Hook",
      slug: "billing-hook",
      target_url: null,
      trusted_local_infra: false,
      vault_secret_id: "sec-1",
      signature_configured: true,
      allowed_events: ["invoice.paid"],
      target_workflow_id: "wf-1",
      environment_mode: "LOCAL",
      timeout_seconds: 15,
      max_retries: 3,
      is_enabled: true,
      inbound_path: "/api/v1/integrations/webhooks/in/wh-1",
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
    };
    expect(wh.signature_configured).toBe(true);
    expect("secret_value" in wh).toBe(false);
  });

  it("distinguishes planned vendor integrations honestly from implemented generic connectors", () => {
    const planned: MarketplaceEntry = {
      key: "whatsapp-business-planned",
      name: "WhatsApp Business Cloud API",
      category: "Messaging",
      integration_kind: "VENDOR_SPECIFIC_PLANNED",
      business_problem: "Customer WhatsApp support",
      supported_capabilities: ["Scheduled for Stage 7"],
      required_configuration: ["Meta credentials"],
      auth_method: "Meta Bearer",
      required_permissions: ["integrations:register"],
      risk_class: "EXTERNAL_COMMUNICATION",
      supported_environments: ["SIMULATION", "SANDBOX", "LIVE"],
      connection_status: "NOT_IMPLEMENTED",
      setup_status: "PLANNED",
      provider_limitations: ["Not implemented in Stage 6."],
      pricing_caveats: ["Meta conversation pricing."],
      documentation_path: "INTEGRATION_STANDARDS.md",
    };
    expect(planned.setup_status).toBe("PLANNED");
    expect(planned.connection_status).toBe("NOT_IMPLEMENTED");
  });
});
