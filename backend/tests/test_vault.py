"""Pure AES-256-GCM Secrets Vault encryption, separation, masking, tampering, and authz tests."""

from __future__ import annotations

import base64
import os

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app.core.exceptions import ValidationDomainError
from app.core.security import AES256GCMEnvelopeCipher
from app.modules.vault.models import SecretAccessLog, VaultSecret, VaultSecretValue
from app.modules.vault.service import VaultService
from tests.conftest import register_org_admin


@pytest.mark.simulation
@pytest.mark.security
def test_aes256gcm_envelope_cipher_unit_tamper_and_aad() -> None:
    key = base64.urlsafe_b64encode(os.urandom(32)).decode("ascii")
    cipher = AES256GCMEnvelopeCipher(AES256GCMEnvelopeCipher.parse_master_key(key), key_version="v1")

    env = cipher.encrypt("sk-live-super-secret-value-9876", aad_context="org-1:sec-1")
    assert env.algorithm == "AES-256-GCM"
    assert "super-secret" not in env.ciphertext
    assert cipher.decrypt(env, aad_context="org-1:sec-1") == "sk-live-super-secret-value-9876"

    # Cross-org AAD mismatch MUST fail decryption
    with pytest.raises(ValidationDomainError):
        cipher.decrypt(env, aad_context="org-2:sec-1")

    # Tampered ciphertext MUST fail GCM tag authentication
    raw_ct = bytearray(base64.b64decode(env.ciphertext))
    raw_ct[0] ^= 0xFF
    tampered = type(env)(
        algorithm=env.algorithm,
        key_version=env.key_version,
        encrypted_dek=env.encrypted_dek,
        dek_nonce=env.dek_nonce,
        ciphertext=base64.b64encode(bytes(raw_ct)).decode("ascii"),
        data_nonce=env.data_nonce,
    )
    with pytest.raises(ValidationDomainError):
        cipher.decrypt(tampered, aad_context="org-1:sec-1")


@pytest.mark.simulation
@pytest.mark.security
async def test_vault_api_crud_metadata_separation_rotation_and_audit(
    test_app, client: AsyncClient
) -> None:
    admin = await register_org_admin(client, email="vault@nexora.test", organization_name="Vault Org")
    headers = {"Authorization": f"Bearer {admin['tokens']['access_token']}"}
    org_id = admin["user"]["active_organization"]["id"]
    user_id = admin["user"]["user_id"]

    raw_secret = "whsec_very_sensitive_value_1234567890"
    create_resp = await client.post(
        "/api/v1/vault/secrets",
        headers=headers,
        json={
            "name": "whatsapp_app_secret",
            "provider": "whatsapp",
            "secret_value": raw_secret,
            "description": "Webhook HMAC secret",
        },
    )
    assert create_resp.status_code == 201
    created = create_resp.json()["data"]
    secret_id = created["id"]
    assert created["name"] == "WHATSAPP_APP_SECRET"
    assert created["algorithm"] == "AES-256-GCM"
    assert raw_secret not in create_resp.text
    assert created["masked_preview"] == "whs...7890"

    # List & Get metadata NEVER return raw secret
    list_resp = await client.get("/api/v1/vault/secrets", headers=headers)
    assert list_resp.status_code == 200
    assert raw_secret not in list_resp.text

    get_resp = await client.get(f"/api/v1/vault/secrets/{secret_id}", headers=headers)
    assert get_resp.status_code == 200
    assert raw_secret not in get_resp.text

    # Inspect DB tables directly: metadata and encrypted value are separate; no plaintext in DB
    async with test_app.state.db_manager.session_factory() as db:
        meta = await db.get(VaultSecret, secret_id)
        val = await db.get(VaultSecretValue, secret_id)
        assert meta is not None and val is not None
        assert val.algorithm == "AES-256-GCM"
        assert raw_secret not in val.ciphertext
        assert raw_secret not in val.encrypted_dek
        old_dek = val.encrypted_dek
        old_ct = val.ciphertext

        decrypted = await VaultService.decrypt_secret_internal(
            db,
            organization_id=org_id,
            secret_id=secret_id,
            cipher=test_app.state.vault_cipher,
            actor_user_id=user_id,
            purpose="unit_test_verify",
            request_id="req_test_vault",
        )
        assert decrypted == raw_secret

    # Rotate secret value -> new DEK & new ciphertext generated
    new_secret = "whsec_rotated_secret_value_ABCD"
    put_resp = await client.put(
        f"/api/v1/vault/secrets/{secret_id}",
        headers=headers,
        json={"secret_value": new_secret, "description": "Rotated secret"},
    )
    assert put_resp.status_code == 200
    assert new_secret not in put_resp.text
    assert put_resp.json()["data"]["masked_preview"] == "whs...ABCD"

    async with test_app.state.db_manager.session_factory() as db:
        val_after = await db.get(VaultSecretValue, secret_id)
        assert val_after is not None
        assert val_after.encrypted_dek != old_dek
        assert val_after.ciphertext != old_ct
        decrypted_new = await VaultService.decrypt_secret_internal(
            db,
            organization_id=org_id,
            secret_id=secret_id,
            cipher=test_app.state.vault_cipher,
            actor_user_id=user_id,
            purpose="unit_test_verify_rotated",
            request_id="req_test_vault_2",
        )
        assert decrypted_new == new_secret

    # Delete secret and verify access logs + audit logs exist
    del_resp = await client.delete(f"/api/v1/vault/secrets/{secret_id}", headers=headers)
    assert del_resp.status_code == 200

    async with test_app.state.db_manager.session_factory() as db:
        logs = list(
            (await db.execute(select(SecretAccessLog).where(SecretAccessLog.organization_id == org_id)))
            .scalars()
            .all()
        )
        actions = {log.action for log in logs}
        assert {"CREATE", "UPDATE", "DECRYPT_INTERNAL", "DELETE"}.issubset(actions)

    audit_resp = await client.get("/api/v1/audit/logs", headers=headers)
    audit_actions = {row["action"] for row in audit_resp.json()["data"]}
    assert {
        "VAULT_SECRET_CREATED",
        "VAULT_SECRET_DECRYPTED_INTERNAL",
        "VAULT_SECRET_UPDATED",
        "VAULT_SECRET_DELETED",
    }.issubset(audit_actions)
