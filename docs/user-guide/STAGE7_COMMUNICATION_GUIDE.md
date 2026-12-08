# Stage 7 User & Integration Guide — Communication Integrations

This guide covers **Stage 7** modules implemented in NEXORA:

1. **Module 11 — WhatsApp Business Communication Hub** (`/whatsapp`, `/api/v1/whatsapp/...`)
2. **Module 12 — Voice AI & Telephony Operations** (`/voice`, `/api/v1/voice/...`)
3. **Module 20 — Omnichannel Notification Center** (`/notifications`, `/api/v1/notifications/...`)

---

## 1. Execution Mode Honesty (`SIMULATION` / `SANDBOX` / `LIVE`)

- **Default Local Mode:** `SIMULATION` (zero live Meta WhatsApp API calls, zero paid PSTN/SIP telephony calls, zero live SMTP calls).
- **External Opt-In Gates (Disabled by Default):**
  - `WHATSAPP_EXTERNAL_ENABLED=false` — Meta Graph API (`https://graph.facebook.com/{api_version}/{phone_number_id}/messages`) is blocked unless explicitly enabled, Vault secrets (`access_token_secret_id`, `app_secret_id`) are configured, and `graph.facebook.com` is allowlisted in `CONNECTOR_ALLOWED_HOSTS`.
  - `VOICE_EXTERNAL_TELEPHONY_ENABLED=false` — Live telephony is disabled locally; local WAV/MP3/OGG/TXT upload and deterministic simulation turns are supported.

---

## 2. WhatsApp Business Hub Flow

1. Store Meta credentials (`app_secret`, `verify_token`, and for SANDBOX/LIVE `access_token`) in **Secrets Vault** (`/vault`).
2. Register a WhatsApp account (`/whatsapp` or `POST /api/v1/whatsapp/accounts`) referencing those Vault secret IDs.
3. Meta GET webhook verification (`GET /api/v1/whatsapp/webhooks/{account_id}`) verifies `hub.mode=subscribe` and `hub.verify_token` in constant time and echoes `hub.challenge`.
4. Meta POST webhooks (`POST /api/v1/whatsapp/webhooks/{account_id}`) enforce payload limits, rate limiting, `X-Hub-Signature-256` HMAC-SHA256 verification, replay timestamp tolerance, and Stage 6 `IdempotencyService` deduplication by `wamid`.
5. Inbound messages automatically match CRM contacts by normalized phone, log redacted CRM activities, refresh Meta's **24-hour customer service window**, retrieve RAG context, run the configured AI Agent, and queue sensitive/approval-gated replies in `PENDING_APPROVAL` while emitting a Module 20 Notification.
6. Outbound free-form text messages outside the 24-hour window are blocked (`422`); approved WhatsApp templates (`POST /api/v1/whatsapp/templates`) must be used instead. Customers sending `STOP` are opted out and blocked from future outbound sends (`403`).

---

## 3. Voice AI & Telephony Operations Flow

1. Create a `SIMULATION` voice session (`POST /api/v1/voice/sessions`) with optional caller phone (hashed/masked for privacy and matched safely to CRM).
2. Ensure caller recording & AI consent is explicitly recorded (`consent_recorded=true`); otherwise transcription is denied (`403`).
3. Upload a validated local `.wav`/`.mp3`/`.ogg`/`.txt` file (`POST /api/v1/voice/sessions/{id}/transcribe-audio`) or submit a simulation turn (`POST /api/v1/voice/sessions/{id}/turn`).
4. PII (emails, phones, card numbers, IDs) is scrubbed before persistence; intent, summary, and AI response draft are computed.
5. An authorized manager explicitly approves CRM activity logging (`POST /api/v1/voice/sessions/{id}/approve-crm-activity`) or requests human handoff (`POST /api/v1/voice/sessions/{id}/handoff`), emitting a `VOICE_ALERT` in Module 20.

---

## 4. Omnichannel Notification Center

- View and manage notifications at `/notifications` (`GET /api/v1/notifications`, mark read / mark all read, per-user channel preferences, delivery status & retry logs).
- Stage 6 workflow action `emit_notification_event` writes directly into Module 20 (`notifications` + `notification_deliveries`).
