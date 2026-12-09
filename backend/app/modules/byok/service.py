"""BYOK service backed by AES-256-GCM Vault with strict tenant isolation and zero plaintext leakage."""

from __future__ import annotations

import asyncio
import ipaddress
import re
import secrets
import ssl
from typing import Any, Protocol
from urllib.parse import urlparse

import httpx
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.database import new_uuid, utcnow
from app.core.exceptions import NotFoundError, ValidationDomainError
from app.core.rbac import AuthContext
from app.core.security import AES256GCMEnvelopeCipher
from app.modules.agents.providers import ProviderConfigurationError
from app.modules.audit.models import AuditOutcome
from app.modules.audit.service import AuditService
from app.modules.byok.models import AIProviderCredential, BYOKCredentialStatus
from app.modules.byok.schemas import (
    BYOKCredentialCreateRequest,
    BYOKCredentialResponse,
    BYOKCredentialTestResponse,
    BYOKCredentialUpdateRequest,
    BYOKProviderDescriptor,
)
from app.modules.vault.schemas import SecretCreateRequest, SecretUpdateRequest
from app.modules.vault.service import VaultService

NVIDIA_NIM_DEFAULT_BASE_URL = "https://integrate.api.nvidia.com/v1"

SUPPORTED_BYOK_PROVIDERS: dict[str, BYOKProviderDescriptor] = {
    "gemini": BYOKProviderDescriptor(
        provider="gemini",
        display_name="Google Gemini (google-genai)",
        support_status="SUPPORTED",
        supported_models=[
            "gemini-3.5-flash-lite",
            "gemini-2.5-flash",
            "gemini-2.5-flash-lite",
            "gemini-2.5-pro",
        ],
        default_model="gemini-2.5-flash",
        default_base_url="https://generativelanguage.googleapis.com",
        requires_api_key=True,
        supports_custom_base_url=False,
        supports_custom_model_id=False,
        supports_tool_calling=True,
        supports_structured_output=True,
        supports_streaming=False,
        supports_multimodal=False,
        context_window_hint="Up to 1M tokens (model-dependent)",
        notes=(
            "Natively supported by NEXORA's GeminiLLMProvider with function calling, "
            "structured JSON output, and AES-256-GCM Vault storage."
        ),
    ),
    "openai": BYOKProviderDescriptor(
        provider="openai",
        display_name="OpenAI (Chat Completions REST)",
        support_status="SUPPORTED",
        supported_models=[
            "gpt-4o-mini",
            "gpt-4o",
            "gpt-4.1-mini",
            "gpt-4.1",
        ],
        default_model="gpt-4o-mini",
        default_base_url="https://api.openai.com/v1",
        requires_api_key=True,
        supports_custom_base_url=False,
        supports_custom_model_id=False,
        supports_tool_calling=True,
        supports_structured_output=True,
        supports_streaming=False,
        supports_multimodal=False,
        context_window_hint="128K–1M tokens (model-dependent)",
        notes=(
            "Supported via NEXORA's OpenAILLMProvider (native tool calling, structured JSON, "
            "multi-turn memory, AES-256-GCM BYOK Vault). Requires your own OpenAI API key."
        ),
    ),
    "anthropic": BYOKProviderDescriptor(
        provider="anthropic",
        display_name="Anthropic Claude (Messages REST)",
        support_status="SUPPORTED",
        supported_models=[
            "claude-3-5-haiku-latest",
            "claude-3-7-sonnet-latest",
            "claude-sonnet-4-20250514",
        ],
        default_model="claude-3-5-haiku-latest",
        default_base_url="https://api.anthropic.com/v1",
        requires_api_key=True,
        supports_custom_base_url=False,
        supports_custom_model_id=False,
        supports_tool_calling=True,
        supports_structured_output=True,
        supports_streaming=False,
        supports_multimodal=False,
        context_window_hint="200K tokens",
        notes=(
            "Supported via NEXORA's AnthropicLLMProvider (native tool_use, multi-turn memory, "
            "AES-256-GCM BYOK Vault). Requires your own Anthropic API key."
        ),
    ),
    "nvidia_nim": BYOKProviderDescriptor(
        provider="nvidia_nim",
        display_name="NVIDIA NIM (OpenAI-Compatible API)",
        support_status="SUPPORTED",
        supported_models=[
            "meta/llama-3.1-70b-instruct",
            "meta/llama-3.3-70b-instruct",
            "nvidia/llama-3.1-nemotron-70b-instruct",
            "mistralai/mixtral-8x22b-instruct-v0.1",
            "qwen/qwen2.5-72b-instruct",
        ],
        default_model="meta/llama-3.1-70b-instruct",
        default_base_url=NVIDIA_NIM_DEFAULT_BASE_URL,
        requires_api_key=True,
        supports_custom_base_url=True,
        supports_custom_model_id=True,
        supports_tool_calling=True,
        supports_structured_output=True,
        supports_streaming=False,
        supports_multimodal=False,
        context_window_hint="32K–128K tokens (depends on NIM model)",
        notes=(
            "Official OpenAI-compatible NVIDIA NIM adapter (default https://integrate.api.nvidia.com/v1). "
            "Supports NVIDIA Build cloud keys (nvapi-...) and custom HTTPS NIM deployments. "
            "Never falls back to platform keys."
        ),
    ),
    "openai_compatible": BYOKProviderDescriptor(
        provider="openai_compatible",
        display_name="OpenAI-Compatible Custom Endpoint",
        support_status="SUPPORTED",
        supported_models=[
            "llama-3.3-70b-versatile",
            "mixtral-8x7b-32768",
            "deepseek-chat",
            "qwen-2.5-72b-instruct",
        ],
        default_model="llama-3.3-70b-versatile",
        default_base_url=None,
        requires_api_key=True,
        supports_custom_base_url=True,
        supports_custom_model_id=True,
        supports_tool_calling=True,
        supports_structured_output=True,
        supports_streaming=False,
        supports_multimodal=False,
        context_window_hint="Endpoint/model dependent",
        notes=(
            "Connect any SSRF-validated HTTPS OpenAI-compatible API (e.g. Groq, Together, "
            "OpenRouter, Fireworks, vLLM). Private/loopback/metadata IPs are blocked."
        ),
    ),
}

_SENSITIVE_KEY_RE = re.compile(
    r"(AIza[0-9A-Za-z_-]{10,}|sk-[0-9A-Za-z_-]{10,}|nvapi-[0-9A-Za-z_-]{10,}|Bearer\s+\S+)"
)


def _validate_custom_base_url(
    base_url: str | None, *, required: bool, default_url: str | None = None
) -> str | None:
    cleaned = (base_url or "").strip().rstrip("/")
    if not cleaned:
        if required:
            raise ValidationDomainError(
                "A valid HTTPS API Base URL (e.g. https://api.provider.example/v1) is required."
            )
        return default_url
    parsed = urlparse(cleaned)
    if parsed.scheme != "https":
        raise ValidationDomainError(
            "Custom AI provider Base URL must use HTTPS (http:// and non-HTTP schemes are blocked)."
        )
    host = (parsed.hostname or "").strip().lower()
    if not host or host in {"localhost", "127.0.0.1", "0.0.0.0", "::1", "metadata.google.internal"}:  # nosec B104
        raise ValidationDomainError(
            "SSRF protection blocked loopback or metadata host in AI provider Base URL."
        )
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise ValidationDomainError(
                "SSRF protection blocked private or link-local IP address in AI provider Base URL."
            )
    except ValueError:
        pass
    return cleaned


def _sanitize_error_message(raw: str, raw_key: str) -> str:
    cleaned = raw.replace(raw_key, "[REDACTED]") if raw_key else raw
    cleaned = _SENSITIVE_KEY_RE.sub("[REDACTED]", cleaned)
    return cleaned[:240]


class BYOKCredentialTester(Protocol):
    """Pluggable explicit credential verifier (never runs implicitly during save)."""

    async def test_credential(
        self,
        *,
        provider: str,
        api_key: str,
        model_name: str,
        base_url: str | None = None,
    ) -> tuple[bool, str, str]: ...


class LiveGeminiBYOKTester:
    """Non-generative metadata probe (`models.get` / `GET /v1/models`) for all supported BYOK providers."""

    def __init__(self, *, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._transport = transport

    async def test_credential(
        self,
        *,
        provider: str,
        api_key: str,
        model_name: str,
        base_url: str | None = None,
    ) -> tuple[bool, str, str]:
        if provider in ("nvidia_nim", "openai_compatible"):
            resolved_base = (
                base_url
                or (NVIDIA_NIM_DEFAULT_BASE_URL if provider == "nvidia_nim" else "")
            ).rstrip("/")
            if not resolved_base:
                return False, "INVALID_CONFIG", "Custom endpoint Base URL is required."
            try:
                async with httpx.AsyncClient(timeout=15.0, transport=self._transport) as client:
                    resp = await client.get(
                        f"{resolved_base}/models",
                        headers={"Authorization": f"Bearer {api_key}"},
                    )
                if resp.status_code == 200:
                    return (
                        True,
                        "VERIFIED",
                        f"Verified {provider} endpoint '{resolved_base}' (target model '{model_name}').",
                    )
                if resp.status_code in (401, 403):
                    return False, "INVALID_KEY", f"{provider} rejected the supplied API key."
                if resp.status_code == 429:
                    return False, "QUOTA_EXCEEDED", f"{provider} API key reached provider quota."
                return False, "CONNECTION_ERROR", f"{provider} verification returned HTTP {resp.status_code}."
            except httpx.HTTPError as exc:
                safe_msg = _sanitize_error_message(str(exc), api_key)
                return False, "CONNECTION_ERROR", f"{provider} verification failed: {safe_msg}"
        if provider == "openai":
            try:
                async with httpx.AsyncClient(timeout=15.0, transport=self._transport) as client:
                    resp = await client.get(
                        f"https://api.openai.com/v1/models/{model_name}",
                        headers={"Authorization": f"Bearer {api_key}"},
                    )
                if resp.status_code == 200:
                    return True, "VERIFIED", f"Verified OpenAI API key against model '{model_name}'."
                if resp.status_code in (401, 403):
                    return False, "INVALID_KEY", "OpenAI rejected the supplied API key."
                if resp.status_code == 429:
                    return False, "QUOTA_EXCEEDED", "OpenAI API key reached provider quota."
                return False, "CONNECTION_ERROR", f"OpenAI verification returned HTTP {resp.status_code}."
            except httpx.HTTPError as exc:
                safe_msg = _sanitize_error_message(str(exc), api_key)
                return False, "CONNECTION_ERROR", f"OpenAI verification failed: {safe_msg}"

        if provider == "anthropic":
            try:
                async with httpx.AsyncClient(timeout=15.0, transport=self._transport) as client:
                    resp = await client.get(
                        "https://api.anthropic.com/v1/models",
                        headers={"x-api-key": api_key, "anthropic-version": "2023-06-01"},
                    )
                if resp.status_code == 200:
                    return True, "VERIFIED", f"Verified Anthropic API key (target model '{model_name}')."
                if resp.status_code in (401, 403):
                    return False, "INVALID_KEY", "Anthropic rejected the supplied API key."
                if resp.status_code == 429:
                    return False, "QUOTA_EXCEEDED", "Anthropic API key reached provider quota."
                return False, "CONNECTION_ERROR", f"Anthropic verification returned HTTP {resp.status_code}."
            except httpx.HTTPError as exc:
                safe_msg = _sanitize_error_message(str(exc), api_key)
                return False, "CONNECTION_ERROR", f"Anthropic verification failed: {safe_msg}"

        if provider != "gemini":
            return False, "UNSUPPORTED_PROVIDER", f"Provider '{provider}' is not supported."

        def _probe() -> tuple[bool, str, str]:
            try:
                from google import genai
                from google.genai import types
            except ImportError:
                return False, "SDK_MISSING", "google-genai SDK is not installed on the server."

            try:
                ssl_ctx = ssl.create_default_context()
                client = genai.Client(
                    api_key=api_key,
                    http_options=types.HttpOptions(client_args={"verify": ssl_ctx}),
                )
                model_ref = model_name if model_name.startswith("models/") else f"models/{model_name}"
                info = client.models.get(model=model_ref)
                resolved_name = getattr(info, "name", model_name)
                return True, "VERIFIED", f"Verified Gemini API key against {resolved_name}."
            except Exception as exc:  # noqa: BLE001 — external SDK raises heterogeneous error classes
                safe_msg = _sanitize_error_message(str(exc), api_key)
                if "401" in safe_msg or "403" in safe_msg or "API_KEY_INVALID" in safe_msg:
                    return False, "INVALID_KEY", "Gemini rejected the supplied API key."
                if "429" in safe_msg or "RESOURCE_EXHAUSTED" in safe_msg:
                    return False, "QUOTA_EXCEEDED", "Gemini API key reached provider quota."
                return False, "CONNECTION_ERROR", f"Credential verification failed: {safe_msg}"

        return await asyncio.to_thread(_probe)


def _to_response(row: AIProviderCredential) -> BYOKCredentialResponse:
    return BYOKCredentialResponse(
        id=row.id,
        organization_id=row.organization_id,
        workspace_id=row.workspace_id,
        provider=row.provider,
        label=row.label,
        model_name=row.model_name,
        base_url=row.base_url,
        masked_preview=row.masked_preview,
        status=row.status,
        is_default=row.is_default,
        last_tested_at=row.last_tested_at,
        last_test_status=row.last_test_status,
        last_test_message=row.last_test_message,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _validate_provider_and_model(
    provider: str, model_name: str, base_url: str | None = None
) -> tuple[str, str, str | None]:
    normalized = provider.strip().lower()
    desc = SUPPORTED_BYOK_PROVIDERS.get(normalized)
    if desc is None or desc.support_status != "SUPPORTED":
        allowed = ", ".join(f"'{k}'" for k in SUPPORTED_BYOK_PROVIDERS)
        raise ValidationDomainError(
            f"AI provider '{provider}' is not currently supported for BYOK. "
            f"Supported providers: {allowed}."
        )
    cleaned_model = model_name.strip()
    if not cleaned_model or len(cleaned_model) < 2:
        raise ValidationDomainError("Model name must be at least 2 characters.")
    if not desc.supports_custom_model_id and cleaned_model not in desc.supported_models:
        raise ValidationDomainError(
            f"Model '{cleaned_model}' is not in the supported allowlist for '{normalized}': "
            f"{', '.join(desc.supported_models)}."
        )
    resolved_base: str | None = None
    if desc.supports_custom_base_url:
        resolved_base = _validate_custom_base_url(
            base_url,
            required=(normalized == "openai_compatible"),
            default_url=desc.default_base_url,
        )
    return normalized, cleaned_model, resolved_base


class BYOKService:
    """Manages tenant-scoped BYOK AI provider credentials using AES-256-GCM Vault."""

    @staticmethod
    def list_supported_providers() -> list[BYOKProviderDescriptor]:
        return list(SUPPORTED_BYOK_PROVIDERS.values())

    @staticmethod
    async def list_credentials(
        db: AsyncSession, *, organization_id: str
    ) -> list[BYOKCredentialResponse]:
        rows = list(
            (
                await db.execute(
                    select(AIProviderCredential)
                    .where(AIProviderCredential.organization_id == organization_id)
                    .order_by(AIProviderCredential.created_at.desc())
                )
            )
            .scalars()
            .all()
        )
        return [_to_response(row) for row in rows]

    @staticmethod
    async def create_credential(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        cipher: AES256GCMEnvelopeCipher,
        payload: BYOKCredentialCreateRequest,
        execution_mode: str,
    ) -> BYOKCredentialResponse:
        provider, model_name, resolved_base_url = _validate_provider_and_model(
            payload.provider, payload.model_name, payload.base_url
        )
        raw_key = payload.api_key.strip()
        if len(raw_key) < 8:
            raise ValidationDomainError("API key appears too short to be valid.")

        vault_name = f"BYOK_{provider.upper()}_{secrets.token_hex(4).upper()}"
        secret_meta = await VaultService.create_secret(
            db,
            ctx=ctx,
            cipher=cipher,
            payload=SecretCreateRequest(
                name=vault_name,
                provider=provider,
                description=f"BYOK AI credential ({payload.label.strip()})",
                secret_value=raw_key,
                workspace_id=payload.workspace_id,
            ),
            execution_mode=execution_mode,
        )

        if payload.is_default:
            await db.execute(
                update(AIProviderCredential)
                .where(
                    AIProviderCredential.organization_id == ctx.organization_id,
                    AIProviderCredential.provider == provider,
                )
                .values(is_default=False)
            )

        cred = AIProviderCredential(
            id=new_uuid(),
            organization_id=ctx.organization_id,
            workspace_id=payload.workspace_id,
            provider=provider,
            label=payload.label.strip(),
            model_name=model_name,
            base_url=resolved_base_url,
            vault_secret_id=secret_meta.id,
            masked_preview=secret_meta.masked_preview,
            status=BYOKCredentialStatus.ACTIVE.value,
            is_default=payload.is_default,
            last_test_status="NOT_TESTED",
            last_test_message="Saved encrypted in AES-256-GCM Vault. Run explicit test to verify.",
            created_by=ctx.user_id,
            updated_by=ctx.user_id,
        )
        async with AuditService.org_chain_guard(ctx.organization_id):
            db.add(cred)
            await db.flush()
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=payload.workspace_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="BYOK_CREDENTIAL_CREATED",
                resource_type="ai_provider_credential",
                resource_id=cred.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
                metadata={
                    "provider": provider,
                    "model_name": model_name,
                    "masked_preview": cred.masked_preview,
                    "is_default": cred.is_default,
                },
            )
            await db.commit()
            await db.refresh(cred)

        return _to_response(cred)

    @staticmethod
    async def update_credential(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        cipher: AES256GCMEnvelopeCipher,
        credential_id: str,
        payload: BYOKCredentialUpdateRequest,
        execution_mode: str,
    ) -> BYOKCredentialResponse:
        cred = (
            await db.execute(
                select(AIProviderCredential).where(
                    AIProviderCredential.id == credential_id,
                    AIProviderCredential.organization_id == ctx.organization_id,
                )
            )
        ).scalar_one_or_none()
        if cred is None:
            raise NotFoundError("BYOK credential not found in this organization.")

        if payload.model_name is not None or payload.base_url is not None:
            _, validated_model, validated_base = _validate_provider_and_model(
                cred.provider,
                payload.model_name if payload.model_name is not None else cred.model_name,
                payload.base_url if payload.base_url is not None else cred.base_url,
            )
            cred.model_name = validated_model
            cred.base_url = validated_base
        if payload.label is not None:
            cred.label = payload.label.strip()

        rotated = False
        if payload.api_key is not None:
            raw_key = payload.api_key.strip()
            if len(raw_key) < 8:
                raise ValidationDomainError("Replacement API key appears too short.")
            if cred.vault_secret_id:
                updated_secret = await VaultService.update_secret(
                    db,
                    ctx=ctx,
                    cipher=cipher,
                    secret_id=cred.vault_secret_id,
                    payload=SecretUpdateRequest(secret_value=raw_key),
                    execution_mode=execution_mode,
                )
            else:
                vault_name = f"BYOK_{cred.provider.upper()}_{secrets.token_hex(4).upper()}"
                updated_secret = await VaultService.create_secret(
                    db,
                    ctx=ctx,
                    cipher=cipher,
                    payload=SecretCreateRequest(
                        name=vault_name,
                        provider=cred.provider,
                        description=f"BYOK AI credential ({cred.label})",
                        secret_value=raw_key,
                        workspace_id=cred.workspace_id,
                    ),
                    execution_mode=execution_mode,
                )
                cred.vault_secret_id = updated_secret.id
            cred.masked_preview = updated_secret.masked_preview
            cred.status = BYOKCredentialStatus.ACTIVE.value
            cred.last_test_status = "NOT_TESTED"
            cred.last_test_message = "Credential rotated. Run explicit test to verify."
            rotated = True

        if payload.is_default is True:
            await db.execute(
                update(AIProviderCredential)
                .where(
                    AIProviderCredential.organization_id == ctx.organization_id,
                    AIProviderCredential.provider == cred.provider,
                    AIProviderCredential.id != cred.id,
                )
                .values(is_default=False)
            )
            cred.is_default = True
        elif payload.is_default is False:
            cred.is_default = False

        cred.updated_by = ctx.user_id
        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=cred.workspace_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="BYOK_CREDENTIAL_UPDATED",
                resource_type="ai_provider_credential",
                resource_id=cred.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
                metadata={
                    "provider": cred.provider,
                    "model_name": cred.model_name,
                    "rotated_key": rotated,
                    "masked_preview": cred.masked_preview,
                },
            )
            await db.commit()
            await db.refresh(cred)

        return _to_response(cred)

    @staticmethod
    async def test_credential(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        cipher: AES256GCMEnvelopeCipher,
        credential_id: str,
        execution_mode: str,
        tester: BYOKCredentialTester | None = None,
    ) -> BYOKCredentialTestResponse:
        cred = (
            await db.execute(
                select(AIProviderCredential).where(
                    AIProviderCredential.id == credential_id,
                    AIProviderCredential.organization_id == ctx.organization_id,
                )
            )
        ).scalar_one_or_none()
        if cred is None:
            raise NotFoundError("BYOK credential not found in this organization.")
        if cred.status == BYOKCredentialStatus.REVOKED.value or not cred.vault_secret_id:
            raise ValidationDomainError(
                "This BYOK credential has been revoked. Rotate or add a new key before testing."
            )

        plaintext_key = await VaultService.decrypt_secret_internal(
            db,
            organization_id=ctx.organization_id,
            secret_id=cred.vault_secret_id,
            cipher=cipher,
            actor_user_id=ctx.user_id,
            purpose="byok_explicit_credential_test",
            request_id=ctx.request_id,
            execution_mode=execution_mode,
        )

        active_tester = tester or LiveGeminiBYOKTester()
        if isinstance(active_tester, LiveGeminiBYOKTester):
            ok, test_status, message = await active_tester.test_credential(
                provider=cred.provider,
                api_key=plaintext_key,
                model_name=cred.model_name,
                base_url=cred.base_url,
            )
        else:
            ok, test_status, message = await active_tester.test_credential(
                provider=cred.provider,
                api_key=plaintext_key,
                model_name=cred.model_name,
            )
        safe_message = _sanitize_error_message(message, plaintext_key)
        tested_at = utcnow()
        cred.last_tested_at = tested_at
        cred.last_test_status = test_status
        cred.last_test_message = safe_message
        cred.status = (
            BYOKCredentialStatus.ACTIVE.value if ok else BYOKCredentialStatus.ERROR.value
        )
        cred.updated_by = ctx.user_id

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=cred.workspace_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="BYOK_CREDENTIAL_TESTED",
                resource_type="ai_provider_credential",
                resource_id=cred.id,
                outcome=AuditOutcome.SUCCESS if ok else AuditOutcome.FAILURE,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
                metadata={
                    "provider": cred.provider,
                    "model_name": cred.model_name,
                    "test_status": test_status,
                },
            )
            await db.commit()

        return BYOKCredentialTestResponse(
            credential_id=cred.id,
            provider=cred.provider,
            model_name=cred.model_name,
            ok=ok,
            test_status=test_status,
            message=safe_message,
            tested_at=tested_at,
        )

    @staticmethod
    async def revoke_credential(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        credential_id: str,
        execution_mode: str,
    ) -> BYOKCredentialResponse:
        cred = (
            await db.execute(
                select(AIProviderCredential).where(
                    AIProviderCredential.id == credential_id,
                    AIProviderCredential.organization_id == ctx.organization_id,
                )
            )
        ).scalar_one_or_none()
        if cred is None:
            raise NotFoundError("BYOK credential not found in this organization.")

        secret_id_to_delete = cred.vault_secret_id
        cred.vault_secret_id = None
        cred.status = BYOKCredentialStatus.REVOKED.value
        cred.is_default = False
        cred.last_test_status = "REVOKED"
        cred.last_test_message = "Credential revoked and encrypted secret destroyed."
        cred.updated_by = ctx.user_id
        await db.flush()

        if secret_id_to_delete:
            try:
                await VaultService.delete_secret(
                    db,
                    ctx=ctx,
                    secret_id=secret_id_to_delete,
                    execution_mode=execution_mode,
                )
            except NotFoundError:
                pass

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=cred.workspace_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="BYOK_CREDENTIAL_REVOKED",
                resource_type="ai_provider_credential",
                resource_id=cred.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
                metadata={"provider": cred.provider, "masked_preview": cred.masked_preview},
            )
            await db.commit()
            await db.refresh(cred)

        return _to_response(cred)

    @staticmethod
    async def delete_credential(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        credential_id: str,
        execution_mode: str,
    ) -> dict[str, Any]:
        cred = (
            await db.execute(
                select(AIProviderCredential).where(
                    AIProviderCredential.id == credential_id,
                    AIProviderCredential.organization_id == ctx.organization_id,
                )
            )
        ).scalar_one_or_none()
        if cred is None:
            raise NotFoundError("BYOK credential not found in this organization.")

        secret_id_to_delete = cred.vault_secret_id
        provider = cred.provider
        ws_id = cred.workspace_id
        await db.delete(cred)
        await db.flush()

        if secret_id_to_delete:
            try:
                await VaultService.delete_secret(
                    db,
                    ctx=ctx,
                    secret_id=secret_id_to_delete,
                    execution_mode=execution_mode,
                )
            except NotFoundError:
                pass

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                workspace_id=ws_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="BYOK_CREDENTIAL_DELETED",
                resource_type="ai_provider_credential",
                resource_id=credential_id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=execution_mode,
                metadata={"provider": provider},
            )
            await db.commit()

        return {"deleted": True, "credential_id": credential_id}

    @staticmethod
    async def resolve_provider_connection(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        provider_name: str,
        settings: Settings,
        cipher: AES256GCMEnvelopeCipher | None,
    ) -> tuple[str, str | None, str | None, str]:
        """Resolve `(api_key, preferred_model, base_url, source_label)` with strict tenant isolation."""
        selected = (provider_name or "").strip().lower()
        if selected not in SUPPORTED_BYOK_PROVIDERS:
            return "", None, None, "NONE"

        if cipher is not None:
            cred = (
                await db.execute(
                    select(AIProviderCredential)
                    .where(
                        AIProviderCredential.organization_id == ctx.organization_id,
                        AIProviderCredential.provider == selected,
                        AIProviderCredential.status == BYOKCredentialStatus.ACTIVE.value,
                        AIProviderCredential.vault_secret_id.is_not(None),
                    )
                    .order_by(
                        AIProviderCredential.is_default.desc(),
                        AIProviderCredential.updated_at.desc(),
                    )
                    .limit(1)
                )
            ).scalar_one_or_none()
            if cred is not None and cred.vault_secret_id:
                decrypted = await VaultService.decrypt_secret_internal(
                    db,
                    organization_id=ctx.organization_id,
                    secret_id=cred.vault_secret_id,
                    cipher=cipher,
                    actor_user_id=ctx.user_id,
                    purpose=f"agent_execution_byok:{selected}",
                    request_id=ctx.request_id,
                    execution_mode="LIVE",
                )
                return decrypted, cred.model_name, cred.base_url, "BYOK_VAULT"

        if selected in ("openai", "anthropic", "nvidia_nim", "openai_compatible"):
            display = SUPPORTED_BYOK_PROVIDERS[selected].display_name
            raise ProviderConfigurationError(
                f"Real {display} execution requires a tenant BYOK API key. "
                "Add your key under Settings -> AI Provider Keys (BYOK), "
                "or switch the agent to 'simulation' mode."
            )

        # Beta users MUST supply their own key; NEVER consume platform-owned paid credentials!
        must_use_byok = ctx.is_beta_user or (
            settings.beta_mode_enabled and not ctx.is_platform_owner
        )
        if must_use_byok:
            raise ProviderConfigurationError(
                "Real Gemini AI execution requires your own API key (BYOK). Add your Gemini key "
                "under Settings -> AI Provider Keys (BYOK), or switch the agent to 'simulation' mode."
            )

        return settings.gemini_api_key, settings.gemini_model, None, "OWNER_ENV"

    @staticmethod
    async def resolve_provider_api_key(
        db: AsyncSession,
        *,
        ctx: AuthContext,
        provider_name: str,
        settings: Settings,
        cipher: AES256GCMEnvelopeCipher | None,
    ) -> tuple[str, str | None, str]:
        """Backward-compatible wrapper returning `(api_key, preferred_model, source_label)`."""
        key, model, _base_url, source = await BYOKService.resolve_provider_connection(
            db,
            ctx=ctx,
            provider_name=provider_name,
            settings=settings,
            cipher=cipher,
        )
        return key, model, source
