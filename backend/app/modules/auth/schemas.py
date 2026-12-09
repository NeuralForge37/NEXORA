"""Pydantic schemas for Module 14 (Auth, RBAC, and Organizations)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, model_validator

from app.core.rbac import RoleName
from app.modules.auth.models import MembershipStatus


class RegisterRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    full_name: str | None = Field(default=None, max_length=120)
    first_name: str | None = Field(default=None, max_length=60)
    last_name: str | None = Field(default=None, max_length=60)
    organization_name: str = Field(min_length=2, max_length=120)

    @model_validator(mode="after")
    def _resolve_full_name(self) -> RegisterRequest:
        fn = (self.first_name or "").strip()
        ln = (self.last_name or "").strip()
        combined = (self.full_name or "").strip()
        if not combined and (fn or ln):
            combined = f"{fn} {ln}".strip()
        if len(combined) < 2:
            raise ValueError("Provide a full name or first and last name (at least 2 characters).")
        self.full_name = combined[:120]
        return self


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=128)
    organization_id: str | None = None


class RefreshRequest(BaseModel):
    refresh_token: str | None = Field(default=None, min_length=16, max_length=512)


class LogoutRequest(BaseModel):
    refresh_token: str | None = Field(default=None, min_length=16, max_length=512)


class TokenPairResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in_seconds: int


class OrganizationSummary(BaseModel):
    id: str
    name: str
    slug: str
    role: str
    status: str


class AuthMeResponse(BaseModel):
    user_id: str
    email: str
    full_name: str
    status: str
    account_tier: str = "STANDARD"
    auth_provider: str = "password"
    email_verified: bool = False
    is_platform_owner: bool = False
    is_beta_user: bool = False
    active_organization: OrganizationSummary
    organizations: list[OrganizationSummary]
    permissions: list[str]


class AuthSessionResponse(BaseModel):
    tokens: TokenPairResponse
    user: AuthMeResponse


class OrgMemberCreateRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    full_name: str = Field(min_length=2, max_length=120)
    password: str | None = Field(default=None, min_length=8, max_length=128)
    role: RoleName = RoleName.VIEWER


class OrgMemberUpdateRequest(BaseModel):
    role: RoleName | None = None
    status: MembershipStatus | None = None


class OrgMemberResponse(BaseModel):
    user_id: str
    email: str
    full_name: str
    user_status: str
    role: str
    membership_status: str
    joined_at: datetime


class RoleDefinitionResponse(BaseModel):
    role: str
    permissions: list[str]


class GoogleOAuthStartRequest(BaseModel):
    redirect_uri: str | None = Field(default=None, max_length=512)
    return_to: str = Field(default="/capabilities", max_length=255)


class GoogleOAuthStartResponse(BaseModel):
    provider: str = "google"
    authorization_url: str
    state: str
    code_challenge_method: str = "S256"
    expires_at: datetime


class GoogleOAuthCallbackRequest(BaseModel):
    code: str = Field(min_length=4, max_length=2048)
    state: str = Field(min_length=16, max_length=512)
    redirect_uri: str | None = Field(default=None, max_length=512)


class GoogleOAuthStatusResponse(BaseModel):
    provider: str = "google"
    configured: bool
    beta_mode_enabled: bool
    redirect_uri: str
    pkce_required: bool = True
    state_and_nonce_enforced: bool = True
    verification_status: str


class PasswordResetStatusResponse(BaseModel):
    smtp_configured: bool
    delivery_mode: str
    token_ttl_minutes: int
    verification_status: str
    required_env_vars: list[str]


class PasswordResetRequestPayload(BaseModel):
    email: str = Field(min_length=5, max_length=255)


class PasswordResetRequestResponse(BaseModel):
    accepted: bool = True
    email_delivery_status: str
    smtp_configured: bool
    token_ttl_minutes: int
    message: str


class PasswordResetConfirmPayload(BaseModel):
    token: str = Field(min_length=16, max_length=512)
    new_password: str = Field(min_length=8, max_length=128)


class PasswordResetConfirmResponse(BaseModel):
    reset_completed: bool = True
    revoked_sessions: int
    message: str
