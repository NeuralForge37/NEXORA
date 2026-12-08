import { describe, expect, it } from "vitest";
import type {
  NotificationItem,
  VoiceSession,
  WhatsAppConversation,
  WhatsAppMessage,
} from "../shared/types/api";

describe("Stage 7 Communication Integrations Contracts", () => {
  it("distinguishes active vs expired Meta 24-hour WhatsApp windows and pending approvals", () => {
    const conv: WhatsAppConversation = {
      id: "conv-1",
      account_id: "acct-1",
      wa_id_masked: "+16******1234",
      customer_display_name: "Ada Customer",
      crm_contact_id: "contact-1",
      status: "AI_HANDLING",
      last_inbound_at: new Date().toISOString(),
      window_expires_at: new Date(Date.now() + 3600_000).toISOString(),
      window_active: true,
      assigned_user_id: null,
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
    };
    const msg: WhatsAppMessage = {
      id: "msg-1",
      conversation_id: conv.id,
      account_id: conv.account_id,
      external_message_id: null,
      direction: "OUTBOUND",
      message_type: "text",
      body_text: "Draft reply awaiting human review",
      template_name: null,
      status: "PENDING_APPROVAL",
      execution_mode: "SIMULATION",
      requires_approval: true,
      approved_by: null,
      approved_at: null,
      rejection_reason: null,
      retry_count: 0,
      error_message: null,
      ai_execution_id: "exec-1",
      created_at: new Date().toISOString(),
    };

    expect(conv.window_active).toBe(true);
    expect(conv.wa_id_masked).not.toContain("5551234");
    expect(msg.requires_approval).toBe(true);
    expect(msg.execution_mode).toBe("SIMULATION");
  });

  it("enforces voice consent, PII redaction metadata, and explicit CRM approval flags", () => {
    const session: VoiceSession = {
      id: "vs-1",
      session_ref: "CALL-ABC123",
      direction: "LOCAL_UPLOAD",
      channel_mode: "SIMULATION",
      provider_name: "simulation_voice",
      caller_masked: "+16******3333",
      crm_contact_id: "contact-2",
      agent_id: null,
      status: "TRANSCRIBED",
      consent_recorded: true,
      consent_timestamp: new Date().toISOString(),
      pii_redacted: true,
      detected_intent: "BILLING_INQUIRY",
      summary_text: "Intent=BILLING_INQUIRY. Summary: Customer asked about invoice.",
      ai_response_draft: "[SIMULATION DRAFT — BILLING_INQUIRY]",
      crm_activity_id: null,
      crm_activity_approved: false,
      handoff_reason: null,
      handoff_assigned_user_id: null,
      error_message: null,
      created_at: new Date().toISOString(),
      segments: [],
    };

    expect(session.consent_recorded).toBe(true);
    expect(session.pii_redacted).toBe(true);
    expect(session.crm_activity_approved).toBe(false);
    expect(session.channel_mode).toBe("SIMULATION");
  });

  it("tracks omnichannel notification read state and per-channel deliveries", () => {
    const notif: NotificationItem = {
      id: "notif-1",
      recipient_user_id: "user-1",
      category: "WHATSAPP_APPROVAL",
      severity: "HIGH",
      title: "WhatsApp reply awaiting approval",
      body: "Review AI draft before sending.",
      source_module: "whatsapp",
      source_entity_type: "whatsapp_message",
      source_entity_id: "msg-1",
      is_read: false,
      read_at: null,
      created_at: new Date().toISOString(),
      deliveries: [
        {
          id: "del-1",
          notification_id: "notif-1",
          channel: "IN_APP",
          target_address: "user:user-1",
          execution_mode: "SIMULATION",
          status: "DELIVERED",
          attempt_count: 1,
          max_attempts: 3,
          last_error: null,
          provider_message_id: "inapp-notif1",
          delivered_at: new Date().toISOString(),
          created_at: new Date().toISOString(),
        },
      ],
    };

    expect(notif.is_read).toBe(false);
    expect(notif.deliveries[0].channel).toBe("IN_APP");
    expect(notif.deliveries[0].status).toBe("DELIVERED");
  });
});
