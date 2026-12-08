"""Validated environment configuration for NEXORA."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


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
    app_env: Literal["development", "test", "staging", "production"] = "development"
    app_debug: bool = False
    default_execution_mode: Literal["SIMULATION", "SANDBOX", "LIVE"] = "SIMULATION"

    log_level: str = "INFO"
    log_format: Literal["json", "text"] = "json"

    backend_host: str = "127.0.0.1"
    backend_port: int = 8000
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:5173"])

    database_backend: Literal["sqlite_dev_fallback", "postgresql_pgvector"] = "sqlite_dev_fallback"
    database_url: str = "sqlite+aiosqlite:///./data/nexora_dev.db"

    jwt_secret_key: str = "CHANGE_ME_MIN_32_CHARS_RANDOM_SECRET"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = Field(default=15, ge=1, le=120)
    jwt_refresh_token_expire_days: int = Field(default=7, ge=1, le=90)

    # 32-byte (256-bit) base64url or hex key for AES-256-GCM Secrets Vault
    vault_master_key: str = "CHANGE_ME_FERNET_32BYTE_BASE64_KEY"
    vault_key_version: str = "v1"

    # Lightweight in-memory rate limiter (single-process local dev ONLY; see docs/deployment)
    rate_limit_enabled: bool = True
    auth_rate_limit_max_requests: int = Field(default=20, ge=1, le=1000)
    auth_rate_limit_window_seconds: int = Field(default=60, ge=1, le=3600)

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
    mcp_stdio_allowed_executables: list[str] = Field(default_factory=list)
    mcp_remote_allowed_hosts: list[str] = Field(default_factory=list)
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
    connector_allowed_hosts: list[str] = Field(default_factory=list)
    connector_allow_trusted_local_http: bool = False
    connector_max_response_bytes: int = Field(default=65536, ge=1024, le=1024 * 1024)
    external_automation_providers_enabled: bool = False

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

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _parse_cors_origins(cls, value: object) -> list[str]:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        return ["http://localhost:5173"]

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


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
