"""Pydantic schemas for Module 14 (Auth, RBAC, and Organizations)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.core.rbac import RoleName
from app.modules.auth.models import MembershipStatus


class RegisterRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=120)
    organization_name: str = Field(min_length=2, max_length=120)


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=128)
    organization_id: str | None = None


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=16, max_length=512)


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
