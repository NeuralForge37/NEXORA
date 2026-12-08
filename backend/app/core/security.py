"""Security primitives: Argon2id passwords, PyJWT access tokens, and pure AES-256-GCM Vault."""

from __future__ import annotations

import base64
import binascii
import hashlib
import logging
import os
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.exceptions import UnauthorizedError, ValidationDomainError

logger = logging.getLogger("nexora.security")

_PASSWORD_HASHER = PasswordHasher(
    time_cost=2,
    memory_cost=65536,
    parallelism=2,
)

_DEV_FALLBACK_SALT = b"nexora-dev-only-aes256gcm-fallback-v1"


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _PASSWORD_HASHER.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored Argon2id hash."""
    try:
        return _PASSWORD_HASHER.verify(password_hash, plain_password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def generate_refresh_token() -> str:
    """Generate a high-entropy opaque refresh token."""
    return secrets.token_urlsafe(48)


def hash_token(raw_token: str) -> str:
    """Return hex SHA-256 digest of an opaque token for database storage."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_access_token(
    *,
    user_id: str,
    organization_id: str,
    role: str,
    secret_key: str,
    algorithm: str = "HS256",
    expires_minutes: int = 15,
) -> str:
    """Create a short-lived signed JWT access token."""
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": user_id,
        "org_id": organization_id,
        "role": role,
        "type": "access",
        "jti": secrets.token_hex(16),
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=expires_minutes)).timestamp()),
    }
    return jwt.encode(payload, secret_key, algorithm=algorithm)


def decode_access_token(
    token: str,
    *,
    secret_key: str,
    algorithm: str = "HS256",
) -> dict[str, Any]:
    """Decode and validate a JWT access token."""
    try:
        payload = jwt.decode(token, secret_key, algorithms=[algorithm])
    except jwt.ExpiredSignatureError as exc:
        raise UnauthorizedError("Access token has expired.") from exc
    except jwt.InvalidTokenError as exc:
        raise UnauthorizedError("Access token is invalid.") from exc

    if payload.get("type") != "access" or not payload.get("sub") or not payload.get("org_id"):
        raise UnauthorizedError("Access token claims are incomplete.")
    return payload


@dataclass(frozen=True)
class EncryptedEnvelope:
    """Pure AES-256-GCM envelope ciphertext bundle."""

    algorithm: str
    key_version: str
    encrypted_dek: str
    dek_nonce: str
    ciphertext: str
    data_nonce: str


class AES256GCMEnvelopeCipher:
    """Pure AES-256-GCM envelope encryption (KEK wraps per-secret 256-bit DEK).

    Notice: Uses `cryptography.hazmat.primitives.ciphers.aead.AESGCM` exclusively.
    Does NOT use Fernet. Each secret receives an independent 32-byte DEK and
    fresh 96-bit (12-byte) nonces bound with AAD (`organization_id:secret_name`).
    """

    ALGORITHM = "AES-256-GCM"
    NONCE_BYTES = 12
    KEY_BYTES = 32

    def __init__(self, master_key_bytes: bytes, key_version: str = "v1") -> None:
        if len(master_key_bytes) != self.KEY_BYTES:
            raise ValueError("Master key must be exactly 32 bytes (256 bits) for AES-256-GCM.")
        self._kek = AESGCM(master_key_bytes)
        self.key_version = key_version

    @classmethod
    def from_config(cls, raw_key: str, *, app_env: str, key_version: str = "v1") -> AES256GCMEnvelopeCipher:
        """Parse an explicit 32-byte key from env, or derive a dev-only key in local dev."""
        cleaned = (raw_key or "").strip()
        if not cleaned or cleaned.startswith("CHANGE_ME"):
            if app_env in ("production", "staging"):
                raise ValueError("VAULT_MASTER_KEY must be configured in staging/production.")
            logger.warning(
                "Using deterministic dev-only AES-256-GCM fallback key because VAULT_MASTER_KEY "
                "is unset/placeholder. Set a real 32-byte key in `.env` before storing sensitive data."
            )
            dev_key = hashlib.sha256(_DEV_FALLBACK_SALT).digest()
            return cls(dev_key, key_version=key_version)

        return cls(cls.parse_master_key(cleaned), key_version=key_version)

    @classmethod
    def parse_master_key(cls, raw_key: str) -> bytes:
        """Decode a 32-byte key from hex (64 chars) or base64/base64url."""
        stripped = raw_key.strip()
        if len(stripped) == 64:
            try:
                decoded_hex = bytes.fromhex(stripped)
                if len(decoded_hex) == cls.KEY_BYTES:
                    return decoded_hex
            except ValueError:
                pass

        padded = stripped + ("=" * ((4 - len(stripped) % 4) % 4))
        for decoder in (base64.urlsafe_b64decode, base64.b64decode):
            try:
                raw_bytes = decoder(padded.encode("ascii"))
                if len(raw_bytes) == cls.KEY_BYTES:
                    return raw_bytes
            except (binascii.Error, ValueError):
                continue

        raise ValueError(
            "VAULT_MASTER_KEY must decode to exactly 32 bytes (64 hex chars or 32-byte base64url)."
        )

    def encrypt(self, plaintext: str, *, aad_context: str) -> EncryptedEnvelope:
        """Encrypt plaintext with a fresh random 256-bit DEK wrapped by the master KEK."""
        if plaintext == "":
            raise ValidationDomainError("Secret value cannot be empty.")

        dek = os.urandom(self.KEY_BYTES)
        dek_nonce = os.urandom(self.NONCE_BYTES)
        data_nonce = os.urandom(self.NONCE_BYTES)

        encrypted_dek = self._kek.encrypt(
            dek_nonce,
            dek,
            f"dek:{aad_context}".encode(),
        )
        data_cipher = AESGCM(dek)
        ciphertext = data_cipher.encrypt(
            data_nonce,
            plaintext.encode("utf-8"),
            f"data:{aad_context}".encode(),
        )

        return EncryptedEnvelope(
            algorithm=self.ALGORITHM,
            key_version=self.key_version,
            encrypted_dek=base64.b64encode(encrypted_dek).decode("ascii"),
            dek_nonce=base64.b64encode(dek_nonce).decode("ascii"),
            ciphertext=base64.b64encode(ciphertext).decode("ascii"),
            data_nonce=base64.b64encode(data_nonce).decode("ascii"),
        )

    def decrypt(self, envelope: EncryptedEnvelope, *, aad_context: str) -> str:
        """Unwrap DEK and decrypt ciphertext, enforcing AAD integrity."""
        try:
            dek_nonce = base64.b64decode(envelope.dek_nonce)
            encrypted_dek = base64.b64decode(envelope.encrypted_dek)
            data_nonce = base64.b64decode(envelope.data_nonce)
            ciphertext = base64.b64decode(envelope.ciphertext)

            dek = self._kek.decrypt(
                dek_nonce,
                encrypted_dek,
                f"dek:{aad_context}".encode(),
            )
            plaintext_bytes = AESGCM(dek).decrypt(
                data_nonce,
                ciphertext,
                f"data:{aad_context}".encode(),
            )
            return plaintext_bytes.decode("utf-8")
        except (InvalidTag, ValueError, binascii.Error) as exc:
            raise ValidationDomainError(
                "Secret decryption failed integrity or key validation."
            ) from exc


def mask_secret_value(plaintext: str) -> str:
    """Return a non-reversible masked preview for UI and API metadata responses."""
    length = len(plaintext)
    if length <= 4:
        return "*" * max(4, length)
    if length <= 10:
        return f"{plaintext[:1]}{'*' * (length - 2)}{plaintext[-1:]}"
    return f"{plaintext[:3]}...{plaintext[-4:]}"
