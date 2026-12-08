# PROMPT-022 — Make & Zapier Honest Automation Adapter Integration

- **Verification Status:** `PARTIAL` — `MakeAdapter` and `ZapierAdapter` contracts, `SIMULATION` execution, missing-credential rejection, honest capability flags (`supports_workflow_listing=False` for Zapier), and approval controls are **VERIFIED** (`test_marketplace_and_adapters.py`, `test_stage6_e2e_acceptance.py`). External Make/Zapier account execution is **PENDING** owner-authorized accounts & paid plan verification.
- **Business Problem Solved:** Trigger existing company Make scenarios and Zapier Zaps safely while being transparent about platform API limitations and paid quota rules.
- **When to Use It:** When organizations already run Make scenarios or Zapier Catch Hooks and want governed event forwarding from NEXORA.
- **Required Environment & Permissions:** `integrations:register`, `integrations:approve`, `providers:manage`; Secrets Vault token for Make; allowlisted webhook URLs.

## Complete Standalone Implementation Prompt (Model-Agnostic)
> Inspect the existing automation adapter protocol, Secrets Vault, and SSRF URL validator before editing. Implement `MakeAdapter` (supporting `Authorization: Token <key>` and Custom Webhook scenario triggering) and `ZapierAdapter` (supporting Catch Hook webhook triggering). Explicitly distinguish webhook-based triggering from full workflow management APIs: set `supports_workflow_listing=False` and `supports_execution_status=False` for Zapier and Make Custom Webhooks rather than fabricating unsupported listing endpoints. Keep external calls disabled by default (`EXTERNAL_AUTOMATION_PROVIDERS_ENABLED=false`), reject plaintext secrets, require approval before triggering, disclose Make operation quotas and Zapier paid webhook requirements in adapter metadata, and verify all validation/simulation paths with automated tests without paid accounts.

## Security, Privacy, Backup & Rollback
- **Rollback:** Disable provider connection via `POST /api/v1/marketplace/providers/{id}/disable`; rotate Vault tokens if compromised.
- **Verification Evidence:** `test_marketplace_and_adapters.py`, `test_stage6_e2e_acceptance.py`.
- **Known Limitations:** Zapier provides no general public API to list or poll arbitrary Zaps; Make scenario listing/polling is marked PENDING.

## Türkçe Kullanım Rehberi
1. Make ve Zapier adaptörlerini test ortamında ücretli hesap açmadan `SIMULATION` modunda doğrulayın.
2. Zapier yalnızca yetkili Catch Hook webhook tetiklemesi destekler; hesaptaki tüm Zap'leri listeleme özelliği sunmadığı arayüzde açıkça belirtilir.
3. Canlıya geçmeden önce Make aylık işlem kotalarını ve Zapier ücretli webhook plan gereksinimlerini kontrol edin.
