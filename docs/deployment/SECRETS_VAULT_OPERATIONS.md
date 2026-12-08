# Secrets Vault Operations & Limitations (`docs/deployment/SECRETS_VAULT_OPERATIONS.md`)

## 1. Encryption Architecture (Pure AES-256-GCM Envelope Encryption)

Module 15 (`backend/app/modules/vault/`) uses **`cryptography.hazmat.primitives.ciphers.aead.AESGCM` exclusively** (AES-256-GCM). Fernet is NOT used.

1. **Metadata vs. Ciphertext Separation:**
   - `vault_secrets` stores only non-sensitive metadata (`name`, `provider`, `masked_preview`, `key_version`, `organization_id`).
   - `vault_secret_values` stores `algorithm = "AES-256-GCM"`, `encrypted_dek`, `dek_nonce`, `ciphertext`, `data_nonce`.
2. **Envelope Encryption Flow:**
   - Master Key (KEK): 256-bit (32-byte) key loaded from `VAULT_MASTER_KEY` environment variable (never hardcoded in source or committed to Git).
   - Per-Secret Key (DEK): Fresh `os.urandom(32)` generated on every secret creation and rotation.
   - Fresh 96-bit nonces (`os.urandom(12)`) generated for both DEK wrapping and data encryption.
   - Additional Authenticated Data (AAD): Bound to `dek:{organization_id}:{secret_id}` and `data:{organization_id}:{secret_id}` so ciphertext cannot be transplanted across organizations or secrets.
3. **Zero Plaintext Exposure:**
   - Normal HTTP `GET`/`POST`/`PUT` endpoints return metadata + `masked_preview` only.
   - Logs and Audit Trail events pass through `redact_sensitive_data()`.
   - Every create, update, delete, and internal decryption writes both `secret_access_logs` and `audit_logs`.

---

## 2. Key Rotation & Backup Implications

- **Individual Secret Rotation (`PUT /api/v1/vault/secrets/{id}`):** Immediately generates a brand-new 256-bit DEK and nonces.
- **Master Key (KEK) Rotation:** When rotating `VAULT_MASTER_KEY` in production:
  1. Keep the previous KEK available during an offline/maintenance re-wrap job,
  2. Unwrap each row's DEK with the old KEK and re-wrap with the new KEK while incrementing `key_version` (e.g. `v1` → `v2`),
  3. Update `VAULT_KEY_VERSION` and retire the old KEK.
- **Backup Rule:** Database backups (`vault_secret_values`) are **unrecoverable without `VAULT_MASTER_KEY`**. Back up `VAULT_MASTER_KEY` separately in a secure secret manager or offline hardware backup—never alongside DB dumps.

---

## 3. Honest Limitations vs. External KMS / HSM

- This Stage 2 Vault is a **local application-layer envelope encryption vault**, NOT an external KMS (AWS KMS, GCP Cloud KMS, Azure Key Vault) or hardware HSM.
- Because `VAULT_MASTER_KEY` resides in the backend process environment, a host compromise with memory/env read access on the API server can access the KEK.
- For high-security cloud production deployments, wrap DEKs via Cloud KMS / Vault Transit in Stage 12 while keeping the same `vault_secret_values` schema.
