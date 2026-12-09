"""Validated environment configuration for NEXORA."""

from __future__ import annotations

import json
from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables and `.env`."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "NEXORA"
    app_version: str = "0.12.0-stage12"
    app_build_id: str = "0.12.0-local"
    app_env: Literal["development", "test", "staging", "production"] = "development"
    app_debug: bool = False
    default_execution_mode: Literal["SIMULATION", "SANDBOX", "LIVE"] = "SIMULATION"

    log_level: str = "INFO"
    log_format: Literal["json", "text"] = "json"

    backend_host: str = "127.0.0.1"
    backend_port: int = 8000
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:5174",
            "http://127.0.0.1:5174",
            "http://localhost:4173",
            "http://localhost:4174",
        ]
    )
    owner_console_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: [
            "http://localhost:5174",
            "http://127.0.0.1:5174",
            "http://localhost:4174",
        ]
    )

    database_backend: Literal["sqlite_dev_fallback", "postgresql_pgvector"] = "sqlite_dev_fallback"
    database_url: str = "sqlite+aiosqlite:///./data/nexora_dev.db"

    jwt_secret_key: str = "CHANGE_ME_MIN_32_CHARS_RANDOM_SECRET"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = Field(default=15, ge=1, le=120)
    jwt_refresh_token_expire_days: int = Field(default=7, ge=1, le=90)

    # 32-byte (256-bit) base64url or hex key for AES-256-GCM Secrets Vault
    vault_master_key: str = "CHANGE_ME_FERNET_32BYTE_BASE64_KEY"
    vault_key_version: str = "v1"

    # Rate limiter: memory (single-process local dev) or redis (multi-worker atomic Lua)
    rate_limit_enabled: bool = True
    rate_limiter_backend: Literal["memory", "redis"] = "memory"
    redis_url: str = ""
    redis_connect_timeout_seconds: float = Field(default=1.5, ge=0.1, le=10.0)
    redis_fail_closed_auth: bool = True
    auth_rate_limit_max_requests: int = Field(default=20, ge=1, le=1000)
    auth_rate_limit_window_seconds: int = Field(default=60, ge=1, le=3600)
    expensive_rate_limit_max_requests: int = Field(default=30, ge=1, le=5000)
    expensive_rate_limit_window_seconds: int = Field(default=60, ge=1, le=3600)
    read_rate_limit_max_requests: int = Field(default=240, ge=1, le=10000)
    read_rate_limit_window_seconds: int = Field(default=60, ge=1, le=3600)

    # Free Beta & Owner Full Access controls (additive; local dev preserves full owner access)
    owner_emails: Annotated[list[str], NoDecode] = Field(default_factory=list)
    beta_mode_enabled: bool = False
    cookie_secure: bool = False
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"

    # Google OAuth 2.0 + PKCE settings (never claimed LIVE without real credentials & callback)
    frontend_base_url: str = "http://localhost:5173"
    google_oauth_client_id: str = ""
    google_oauth_client_secret: str = ""
    google_oauth_redirect_uri: str = "http://localhost:5173/auth/google/callback"
    google_oauth_allowed_redirect_uris: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: [
            "http://localhost:5173/auth/google/callback",
            "http://127.0.0.1:5173/auth/google/callback",
            "http://127.0.0.1:8000/api/v1/auth/google/callback",
            "http://localhost:8000/api/v1/auth/google/callback",
            "http://127.0.0.1:8000/auth/google/callback",
            "http://localhost:8000/auth/google/callback",
        ]
    )
    google_oauth_state_ttl_seconds: int = Field(default=600, ge=60, le=1800)

    # Password Reset & Optional SMTP Email Delivery (honest unconfigured default)
    password_reset_token_expire_minutes: int = Field(default=30, ge=5, le=120)
    smtp_host: str = ""
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from_email: str = ""
    smtp_use_tls: bool = True

    # Phase 2: Omnichannel Integrations (Telegram Bot & Gmail / Google Workspace)
    telegram_external_enabled: bool = False
    gmail_external_enabled: bool = False
    gmail_oauth_redirect_uri: str = "http://localhost:5173/integrations?gmail_callback=1"

    # Stage 4: AI Provider & RAG settings (external providers disabled unless explicitly configured)
    llm_provider: Literal["simulation", "gemini"] = "simulation"
    gemini_mode: Literal["SIMULATION", "SANDBOX", "LIVE"] = "SIMULATION"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    gemini_embedding_model: str = "text-embedding-004"
    ai_default_timeout_seconds: int = Field(default=20, ge=1, le=120)
    rag_max_document_bytes: int = Field(default=512 * 1024, ge=1024, le=5 * 1024 * 1024)
    rag_max_chunks_per_document: int = Field(default=200, ge=1, le=1000)

    # Stage 5: MCP Gateway security & transport settings (stdio disabled by default)
    mcp_stdio_enabled: bool = False
    mcp_stdio_allowed_executables: Annotated[list[str], NoDecode] = Field(default_factory=list)
    mcp_remote_allowed_hosts: Annotated[list[str], NoDecode] = Field(default_factory=list)
    mcp_allow_trusted_local_http: bool = False
    mcp_default_timeout_seconds: int = Field(default=15, ge=1, le=120)
    mcp_max_response_bytes: int = Field(default=65536, ge=1024, le=1024 * 1024)
    mcp_approval_ttl_minutes: int = Field(default=30, ge=1, le=1440)
    mcp_server_exposure_mode: Literal["LOCAL_ONLY", "DISABLED"] = "LOCAL_ONLY"

    # Stage 6: Workflow Automation, API/Webhook Hub & Platform Adapters
    automation_max_workflow_steps: int = Field(default=25, ge=1, le=100)
    automation_max_execution_seconds: int = Field(default=60, ge=1, le=300)
    automation_max_nesting_depth: int = Field(default=3, ge=1, le=5)
    webhook_max_body_bytes: int = Field(default=262144, ge=1024, le=2 * 1024 * 1024)
    webhook_timestamp_tolerance_seconds: int = Field(default=300, ge=30, le=3600)
    connector_allowed_hosts: Annotated[list[str], NoDecode] = Field(default_factory=list)
    connector_allow_trusted_local_http: bool = False
    connector_max_response_bytes: int = Field(default=65536, ge=1024, le=1024 * 1024)
    external_automation_providers_enabled: bool = False
    workflow_scheduler_enabled: bool = False
    workflow_scheduler_poll_seconds: int = Field(default=30, ge=1, le=3600)

    # Stage 7: Communication Integrations (WhatsApp Hub, Voice AI, Notification Center)
    whatsapp_api_version: str = "v20.0"
    whatsapp_webhook_max_body_bytes: int = Field(default=262144, ge=1024, le=2 * 1024 * 1024)
    whatsapp_rate_limit_max_requests: int = Field(default=60, ge=1, le=1000)
    whatsapp_rate_limit_window_seconds: int = Field(default=60, ge=1, le=3600)
    whatsapp_external_enabled: bool = False
    voice_max_audio_bytes: int = Field(default=2 * 1024 * 1024, ge=1024, le=10 * 1024 * 1024)
    voice_external_telephony_enabled: bool = False
    notification_webhook_max_retries: int = Field(default=2, ge=0, le=5)

    # Stage 8: Unified Human Approval Center, Security Testing Center & AI Reliability Lab (RL-1)
    approval_default_ttl_minutes: int = Field(default=30, ge=1, le=10080)
    approval_escalation_after_minutes: int = Field(default=15, ge=1, le=10080)
    security_testing_allow_external_targets: bool = False
    reliability_lab_max_cases_per_run: int = Field(default=50, ge=1, le=200)

    # Stage 9: Reliability & Error Handling, Monitoring & Observability, RL-2
    reliability_default_max_attempts: int = Field(default=3, ge=1, le=10)
    reliability_default_base_backoff_ms: int = Field(default=50, ge=5, le=5000)
    reliability_default_max_backoff_ms: int = Field(default=1000, ge=50, le=30000)
    reliability_default_timeout_seconds: float = Field(default=15.0, ge=0.1, le=120.0)
    circuit_breaker_failure_threshold: int = Field(default=3, ge=1, le=50)
    circuit_breaker_recovery_seconds: int = Field(default=30, ge=1, le=3600)
    observability_max_in_memory_samples: int = Field(default=2000, ge=100, le=20000)

    @field_validator(
        "cors_origins",
        "owner_console_origins",
        "owner_emails",
        "google_oauth_allowed_redirect_uris",
        "mcp_stdio_allowed_executables",
        "mcp_remote_allowed_hosts",
        "connector_allowed_hosts",
        mode="before",
    )
    @classmethod
    def _parse_string_list(cls, value: object) -> list[str]:
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return []
            if stripped.startswith("["):
                try:
                    parsed = json.loads(stripped)
                    if isinstance(parsed, list):
                        return [str(item).strip() for item in parsed if str(item).strip()]
                except json.JSONDecodeError:
                    pass
            return [item.strip() for item in stripped.split(",") if item.strip()]
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        return []

    @model_validator(mode="after")
    def _validate_security_posture(self) -> Settings:
        if self.app_env in ("production", "staging"):
            if (
                not self.jwt_secret_key
                or self.jwt_secret_key.startswith("CHANGE_ME")
                or len(self.jwt_secret_key) < 32
            ):
                raise ValueError(
                    "JWT_SECRET_KEY must be at least 32 random characters in staging/production."
                )
            if not self.vault_master_key or self.vault_master_key.startswith("CHANGE_ME"):
                raise ValueError(
                    "VAULT_MASTER_KEY must be an explicit 32-byte key in staging/production."
                )
        return self

    @property
    def all_allowed_origins(self) -> list[str]:
        seen: set[str] = set()
        merged: list[str] = []
        for origin in [*self.cors_origins, *self.owner_console_origins]:
            cleaned = origin.strip().rstrip("/")
            if cleaned and cleaned.lower() not in seen:
                seen.add(cleaned.lower())
                merged.append(cleaned)
        return merged

    @property
    def owner_emails_set(self) -> frozenset[str]:
        return frozenset(e.strip().lower() for e in self.owner_emails if e.strip())

    @property
    def google_oauth_configured(self) -> bool:
        cid = self.google_oauth_client_id.strip()
        csec = self.google_oauth_client_secret.strip()
        return bool(
            cid
            and csec
            and not cid.startswith("CHANGE_ME")
            and not csec.startswith("CHANGE_ME")
        )

    @property
    def smtp_configured(self) -> bool:
        host = self.smtp_host.strip()
        sender = self.smtp_from_email.strip()
        return bool(
            host
            and sender
            and not host.startswith("CHANGE_ME")
            and not sender.startswith("CHANGE_ME")
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
