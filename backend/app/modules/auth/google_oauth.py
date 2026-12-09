"""Google OAuth 2.0 Authorization Code + PKCE service with anti-ATO account linking."""

from __future__ import annotations

import base64
import hashlib
import json
import secrets
from dataclasses import dataclass
from datetime import timedelta
from typing import Any, Protocol
from urllib.parse import urlencode

import httpx
import jwt
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.database import new_uuid, utcnow
from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    UnauthorizedError,
    ValidationDomainError,
)
from app.core.rbac import AuthContext, RoleName
from app.core.security import (
    AES256GCMEnvelopeCipher,
    EncryptedEnvelope,
    hash_password,
    hash_token,
)
from app.modules.audit.models import AuditOutcome
from app.modules.audit.service import AuditService
from app.modules.auth.models import (
    AccountTier,
    AuthProviderType,
    MembershipStatus,
    OAuthLoginState,
    Organization,
    OrganizationMembership,
    OrganizationStatus,
    User,
    UserStatus,
)
from app.modules.auth.schemas import (
    AuthSessionResponse,
    GoogleOAuthCallbackRequest,
    GoogleOAuthStartRequest,
    GoogleOAuthStartResponse,
    GoogleOAuthStatusResponse,
)
from app.modules.auth.service import (
    AuthService,
    _ensure_aware_utc,
    _normalize_email,
    _slugify,
)
from app.modules.workspaces.models import (
    Workspace,
    WorkspaceAccessLevel,
    WorkspaceActivity,
    WorkspaceMember,
    WorkspaceStatus,
)

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"  # nosec B105
GOOGLE_JWKS_URL = "https://www.googleapis.com/oauth2/v3/certs"
GOOGLE_VALID_ISSUERS = frozenset({"https://accounts.google.com", "accounts.google.com"})


@dataclass(frozen=True)
class VerifiedGoogleIdentity:
    """Server-verified identity claims returned from Google OAuth/OIDC."""

    sub: str
    email: str
    email_verified: bool
    full_name: str
    nonce: str


class GoogleOAuthVerifier(Protocol):
    """Pluggable server-side OAuth code exchange and ID token verifier."""

    async def exchange_and_verify(
        self,
        *,
        code: str,
        code_verifier: str,
        redirect_uri: str,
        expected_nonce: str,
        settings: Settings,
    ) -> VerifiedGoogleIdentity: ...


class LiveGoogleOAuthVerifier:
    """Real Google OAuth 2.0 + OIDC ID token verifier (RS256 JWKS + PKCE)."""

    async def exchange_and_verify(
        self,
        *,
        code: str,
        code_verifier: str,
        redirect_uri: str,
        expected_nonce: str,
        settings: Settings,
    ) -> VerifiedGoogleIdentity:
        if not settings.google_oauth_configured:
            raise ValidationDomainError(
                "Google OAuth is not configured on this server. Set GOOGLE_OAUTH_CLIENT_ID and "
                "GOOGLE_OAUTH_CLIENT_SECRET."
            )

        form_data = {
            "client_id": settings.google_oauth_client_id.strip(),
            "client_secret": settings.google_oauth_client_secret.strip(),
            "code": code,
            "code_verifier": code_verifier,
            "grant_type": "authorization_code",
            "redirect_uri": redirect_uri,
        }
        async with httpx.AsyncClient(timeout=15.0) as client:
            token_resp = await client.post(GOOGLE_TOKEN_URL, data=form_data)
            if token_resp.status_code != 200:
                raise UnauthorizedError(
                    "Google authorization code exchange failed or code has expired."
                )
            token_payload = token_resp.json()
            raw_id_token = str(token_payload.get("id_token") or "").strip()
            if not raw_id_token:
                raise UnauthorizedError("Google token response did not include an OIDC id_token.")

            jwks_resp = await client.get(GOOGLE_JWKS_URL)
            if jwks_resp.status_code != 200:
                raise UnauthorizedError("Unable to fetch Google OIDC verification keys.")
            jwks_data = jwks_resp.json()

        header = jwt.get_unverified_header(raw_id_token)
        kid = header.get("kid")
        jwk_set = jwt.PyJWKSet.from_dict(jwks_data)
        signing_key = None
        for key in jwk_set.keys:
            if key.key_id == kid:
                signing_key = key.key
                break
        if signing_key is None:
            raise UnauthorizedError("Google ID token signing key could not be verified.")

        try:
            claims: dict[str, Any] = jwt.decode(
                raw_id_token,
                signing_key,
                algorithms=["RS256"],
                audience=settings.google_oauth_client_id.strip(),
                options={"require": ["exp", "iat", "sub", "iss", "aud"]},
            )
        except jwt.InvalidTokenError as exc:
            raise UnauthorizedError("Google ID token signature or claims are invalid.") from exc

        if str(claims.get("iss", "")) not in GOOGLE_VALID_ISSUERS:
            raise UnauthorizedError("Google ID token issuer is invalid.")

        token_nonce = str(claims.get("nonce") or "")
        if not token_nonce or not secrets.compare_digest(token_nonce, expected_nonce):
            raise UnauthorizedError("Google ID token nonce verification failed.")

        sub = str(claims.get("sub") or "").strip()
        email = str(claims.get("email") or "").strip().lower()
        email_verified = bool(claims.get("email_verified") is True)
        full_name = str(claims.get("name") or email.split("@")[0]).strip()[:120]

        if not sub or not email:
            raise UnauthorizedError("Google ID token is missing required identity claims.")

        return VerifiedGoogleIdentity(
            sub=sub,
            email=email,
            email_verified=email_verified,
            full_name=full_name or "NEXORA User",
            nonce=token_nonce,
        )


def _compute_pkce_s256(code_verifier: str) -> str:
    digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def _sanitize_return_to(return_to: str | None) -> str:
    candidate = (return_to or "/capabilities").strip()
    if not candidate.startswith("/") or candidate.startswith("//") or "://" in candidate:
        return "/capabilities"
    return candidate[:200]


def _validate_redirect_uri(redirect_uri: str | None, settings: Settings) -> str:
    target = (redirect_uri or settings.google_oauth_redirect_uri).strip()
    allowed = {settings.google_oauth_redirect_uri.strip()} | {
        u.strip() for u in settings.google_oauth_allowed_redirect_uris if u.strip()
    }
    if target not in allowed:
        raise ValidationDomainError(
            "Requested OAuth redirect_uri is not in the server-configured allowlist."
        )
    return target


def _serialize_encrypted_verifier(
    cipher: AES256GCMEnvelopeCipher, *, state_id: str, code_verifier: str, raw_nonce: str
) -> str:
    payload = json.dumps({"v": code_verifier, "n": raw_nonce})
    envelope = cipher.encrypt(payload, aad_context=f"oauth_state:{state_id}")
    return json.dumps(
        {
            "algorithm": envelope.algorithm,
            "key_version": envelope.key_version,
            "encrypted_dek": envelope.encrypted_dek,
            "dek_nonce": envelope.dek_nonce,
            "ciphertext": envelope.ciphertext,
            "data_nonce": envelope.data_nonce,
        }
    )


def _deserialize_encrypted_verifier(
    cipher: AES256GCMEnvelopeCipher, *, state_id: str, stored_blob: str
) -> tuple[str, str]:
    raw = json.loads(stored_blob)
    envelope = EncryptedEnvelope(
        algorithm=raw["algorithm"],
        key_version=raw["key_version"],
        encrypted_dek=raw["encrypted_dek"],
        dek_nonce=raw["dek_nonce"],
        ciphertext=raw["ciphertext"],
        data_nonce=raw["data_nonce"],
    )
    decrypted = json.loads(cipher.decrypt(envelope, aad_context=f"oauth_state:{state_id}"))
    return str(decrypted["v"]), str(decrypted["n"])


class GoogleOAuthService:
    """Manages Google OAuth 2.0 + PKCE login, anti-ATO protection, and isolated workspace onboarding."""

    @staticmethod
    def get_status(settings: Settings) -> GoogleOAuthStatusResponse:
        configured = settings.google_oauth_configured
        return GoogleOAuthStatusResponse(
            configured=configured,
            beta_mode_enabled=settings.beta_mode_enabled,
            redirect_uri=settings.google_oauth_redirect_uri,
            verification_status="CONFIGURED_NOT_LIVE_TESTED" if configured else "NOT_CONFIGURED",
        )

    @staticmethod
    async def start_login(
        db: AsyncSession,
        *,
        settings: Settings,
        cipher: AES256GCMEnvelopeCipher,
        payload: GoogleOAuthStartRequest,
        initiator_ip: str,
    ) -> GoogleOAuthStartResponse:
        if not settings.google_oauth_configured:
            raise ValidationDomainError(
                "Google Login is not configured yet. Configure GOOGLE_OAUTH_CLIENT_ID and "
                "GOOGLE_OAUTH_CLIENT_SECRET on the server or sign in with email & password."
            )

        redirect_uri = _validate_redirect_uri(payload.redirect_uri, settings)
        return_to = _sanitize_return_to(payload.return_to)

        raw_state = secrets.token_urlsafe(32)
        raw_nonce = secrets.token_urlsafe(32)
        code_verifier = secrets.token_urlsafe(64)
        code_challenge = _compute_pkce_s256(code_verifier)

        state_id = new_uuid()
        now = utcnow()
        expires_at = now + timedelta(seconds=settings.google_oauth_state_ttl_seconds)

        state_record = OAuthLoginState(
            id=state_id,
            provider="google",
            state_hash=hash_token(raw_state),
            nonce_hash=hash_token(raw_nonce),
            code_verifier_encrypted=_serialize_encrypted_verifier(
                cipher, state_id=state_id, code_verifier=code_verifier, raw_nonce=raw_nonce
            ),
            redirect_uri=redirect_uri,
            return_to=return_to,
            initiator_ip=(initiator_ip or "unknown")[:128],
            expires_at=expires_at,
        )
        db.add(state_record)
        await db.commit()

        params = urlencode(
            {
                "client_id": settings.google_oauth_client_id.strip(),
                "redirect_uri": redirect_uri,
                "response_type": "code",
                "scope": "openid email profile",
                "state": raw_state,
                "nonce": raw_nonce,
                "code_challenge": code_challenge,
                "code_challenge_method": "S256",
                "prompt": "select_account",
            }
        )
        return GoogleOAuthStartResponse(
            authorization_url=f"{GOOGLE_AUTH_URL}?{params}",
            state=raw_state,
            expires_at=expires_at,
        )

    @staticmethod
    async def _consume_state_and_verify(
        db: AsyncSession,
        *,
        settings: Settings,
        cipher: AES256GCMEnvelopeCipher,
        payload: GoogleOAuthCallbackRequest,
        verifier: GoogleOAuthVerifier,
    ) -> tuple[VerifiedGoogleIdentity, OAuthLoginState]:
        state_hash = hash_token(payload.state)
        state_record = (
            await db.execute(
                select(OAuthLoginState).where(
                    OAuthLoginState.provider == "google",
                    OAuthLoginState.state_hash == state_hash,
                )
            )
        ).scalar_one_or_none()
        if state_record is None:
            raise UnauthorizedError("OAuth state parameter is invalid or unrecognized.")

        now = utcnow()
        if state_record.consumed_at is not None:
            raise UnauthorizedError("OAuth state has already been consumed (replay blocked).")
        if _ensure_aware_utc(state_record.expires_at) <= now:
            raise UnauthorizedError("OAuth login state has expired. Please restart sign-in.")

        if payload.redirect_uri and payload.redirect_uri.strip() != state_record.redirect_uri:
            raise UnauthorizedError("OAuth redirect_uri does not match the initiated login flow.")

        # Atomically claim state to prevent concurrent authorization-code replay
        claim_res = await db.execute(
            update(OAuthLoginState)
            .where(
                OAuthLoginState.id == state_record.id,
                OAuthLoginState.consumed_at.is_(None),
            )
            .values(consumed_at=now)
        )
        await db.commit()
        if int(getattr(claim_res, "rowcount", 0) or 0) != 1:
            raise UnauthorizedError("OAuth state has already been consumed (replay blocked).")

        code_verifier, raw_nonce = _deserialize_encrypted_verifier(
            cipher, state_id=state_record.id, stored_blob=state_record.code_verifier_encrypted
        )

        identity = await verifier.exchange_and_verify(
            code=payload.code,
            code_verifier=code_verifier,
            redirect_uri=state_record.redirect_uri,
            expected_nonce=raw_nonce,
            settings=settings,
        )

        if not secrets.compare_digest(hash_token(identity.nonce), state_record.nonce_hash):
            raise UnauthorizedError("OAuth nonce mismatch detected.")

        if not identity.email_verified:
            raise ForbiddenError(
                "Google account email must be verified before signing in to NEXORA."
            )

        return identity, state_record

    @classmethod
    async def complete_callback(
        cls,
        db: AsyncSession,
        *,
        settings: Settings,
        cipher: AES256GCMEnvelopeCipher,
        payload: GoogleOAuthCallbackRequest,
        request_id: str,
        verifier: GoogleOAuthVerifier | None = None,
    ) -> tuple[AuthSessionResponse, str]:
        active_verifier = verifier or LiveGoogleOAuthVerifier()
        identity, state_record = await cls._consume_state_and_verify(
            db,
            settings=settings,
            cipher=cipher,
            payload=payload,
            verifier=active_verifier,
        )

        normalized_email = _normalize_email(identity.email)

        # 1. Lookup strictly by immutable Google subject (`sub`) first
        user = (
            await db.execute(select(User).where(User.google_sub == identity.sub))
        ).scalar_one_or_none()

        if user is not None:
            if user.status != UserStatus.ACTIVE.value:
                raise UnauthorizedError("User account is disabled or locked.")
            mem_row = (
                await db.execute(
                    select(OrganizationMembership, Organization)
                    .join(Organization, Organization.id == OrganizationMembership.organization_id)
                    .where(
                        OrganizationMembership.user_id == user.id,
                        OrganizationMembership.status == MembershipStatus.ACTIVE.value,
                        Organization.status == OrganizationStatus.ACTIVE.value,
                    )
                    .order_by(Organization.created_at.asc())
                )
            ).first()
            if mem_row is None:
                raise ForbiddenError("No active organization membership found for this account.")
            membership, org = mem_row
            user.last_active_at = utcnow()
            user.email_verified = True
            async with AuditService.org_chain_guard(org.id):
                tokens, _ = await AuthService._issue_tokens(
                    db,
                    settings=settings,
                    user=user,
                    organization_id=org.id,
                    role=membership.role,
                )
                await AuditService.append_event(
                    db,
                    organization_id=org.id,
                    actor_user_id=user.id,
                    actor_email=user.email,
                    action="AUTH_GOOGLE_LOGIN",
                    resource_type="user",
                    resource_id=user.id,
                    outcome=AuditOutcome.SUCCESS,
                    request_id=request_id,
                    execution_mode=settings.default_execution_mode,
                    metadata={"provider": "google", "account_tier": user.account_tier},
                )
                await db.commit()
            me = await AuthService._build_me_response(
                db, user=user, active_org_id=org.id, settings=settings
            )
            return AuthSessionResponse(tokens=tokens, user=me), state_record.return_to

        # 2. Prevent account takeover via unlinked email collision
        existing_by_email = (
            await db.execute(select(User).where(User.email == normalized_email))
        ).scalar_one_or_none()
        if existing_by_email is not None:
            first_mem = (
                await db.execute(
                    select(OrganizationMembership).where(
                        OrganizationMembership.user_id == existing_by_email.id
                    )
                )
            ).scalars().first()
            if first_mem is not None:
                await AuditService.record_and_commit(
                    db,
                    organization_id=first_mem.organization_id,
                    actor_user_id=existing_by_email.id,
                    actor_email=existing_by_email.email,
                    action="AUTH_GOOGLE_LINK_BLOCKED",
                    resource_type="user",
                    resource_id=existing_by_email.id,
                    outcome=AuditOutcome.DENIED,
                    request_id=request_id,
                    execution_mode=settings.default_execution_mode,
                    metadata={"reason": "existing_password_account_requires_explicit_link"},
                )
            raise ConflictError(
                "An account with this email already exists using password authentication. "
                "Sign in with your password first and explicitly link Google from Account Settings."
            )

        # 3. Brand-new Google user -> check beta capacity unless server-listed owner
        is_owner_email = normalized_email in settings.owner_emails_set
        if not is_owner_email:
            from app.modules.beta_controls.service import BetaControlsService

            await BetaControlsService.enforce_beta_signup_capacity(db)

        display_name = identity.full_name.strip() or normalized_email.split("@")[0]
        org_name = f"{display_name}'s Workspace"
        base_slug = _slugify(display_name)
        slug = base_slug
        if (
            await db.execute(select(Organization.id).where(Organization.slug == slug))
        ).scalar_one_or_none() is not None:
            slug = f"{base_slug}-{secrets.token_hex(3)}"

        org = Organization(
            id=new_uuid(),
            name=org_name[:120],
            slug=slug,
            status=OrganizationStatus.ACTIVE.value,
        )
        # Generate an unusable high-entropy password hash for OAuth-only users
        unusable_pw_hash = hash_password(secrets.token_urlsafe(48))
        assigned_tier = AccountTier.OWNER.value if is_owner_email else AccountTier.BETA.value
        assigned_role = RoleName.SUPER_ADMIN.value if is_owner_email else RoleName.TENANT_ADMIN.value
        user = User(
            id=new_uuid(),
            email=normalized_email,
            full_name=display_name[:120],
            password_hash=unusable_pw_hash,
            status=UserStatus.ACTIVE.value,
            is_super_admin=is_owner_email,
            account_tier=assigned_tier,
            auth_provider=AuthProviderType.GOOGLE.value,
            google_sub=identity.sub,
            email_verified=True,
            last_active_at=utcnow(),
        )
        membership = OrganizationMembership(
            id=new_uuid(),
            organization_id=org.id,
            user_id=user.id,
            role=assigned_role,
            status=MembershipStatus.ACTIVE.value,
        )
        default_ws = Workspace(
            id=new_uuid(),
            organization_id=org.id,
            name="General Workspace",
            slug="general",
            description="Isolated workspace initialized via Google OAuth onboarding.",
            status=WorkspaceStatus.ACTIVE.value,
            settings_json={"default_execution_mode": settings.default_execution_mode},
            created_by=user.id,
        )
        ws_member = WorkspaceMember(
            id=new_uuid(),
            workspace_id=default_ws.id,
            organization_id=org.id,
            user_id=user.id,
            access_level=WorkspaceAccessLevel.ADMIN.value,
        )
        ws_activity = WorkspaceActivity(
            id=new_uuid(),
            workspace_id=default_ws.id,
            organization_id=org.id,
            actor_user_id=user.id,
            action="WORKSPACE_CREATED",
            summary="Isolated beta workspace initialized via Google OAuth.",
            metadata_json={"workspace_slug": default_ws.slug, "account_tier": assigned_tier},
        )

        async with AuditService.org_chain_guard(org.id):
            db.add_all([org, user])
            await db.flush()
            db.add_all([membership, default_ws])
            await db.flush()
            db.add_all([ws_member, ws_activity])
            await db.flush()
            tokens, _ = await AuthService._issue_tokens(
                db,
                settings=settings,
                user=user,
                organization_id=org.id,
                role=membership.role,
            )
            await AuditService.append_event(
                db,
                organization_id=org.id,
                workspace_id=default_ws.id,
                actor_user_id=user.id,
                actor_email=user.email,
                action="AUTH_GOOGLE_REGISTER",
                resource_type="user",
                resource_id=user.id,
                outcome=AuditOutcome.SUCCESS,
                request_id=request_id,
                execution_mode=settings.default_execution_mode,
                metadata={
                    "provider": "google",
                    "account_tier": assigned_tier,
                    "organization_slug": org.slug,
                },
            )
            await db.commit()

        me = await AuthService._build_me_response(
            db, user=user, active_org_id=org.id, settings=settings
        )
        return AuthSessionResponse(tokens=tokens, user=me), state_record.return_to

    @classmethod
    async def link_authenticated_account(
        cls,
        db: AsyncSession,
        *,
        ctx: AuthContext,
        settings: Settings,
        cipher: AES256GCMEnvelopeCipher,
        payload: GoogleOAuthCallbackRequest,
        verifier: GoogleOAuthVerifier | None = None,
    ) -> dict[str, Any]:
        """Explicitly link Google identity to an already authenticated password user."""
        active_verifier = verifier or LiveGoogleOAuthVerifier()
        identity, _ = await cls._consume_state_and_verify(
            db,
            settings=settings,
            cipher=cipher,
            payload=payload,
            verifier=active_verifier,
        )
        normalized_email = _normalize_email(identity.email)
        if normalized_email != ctx.email.strip().lower():
            raise ForbiddenError(
                "Google account email does not match your authenticated NEXORA account email."
            )

        existing_sub_user = (
            await db.execute(select(User).where(User.google_sub == identity.sub))
        ).scalar_one_or_none()
        if existing_sub_user is not None and existing_sub_user.id != ctx.user_id:
            raise ConflictError("This Google identity is already linked to another account.")

        user = await db.get(User, ctx.user_id)
        if user is None:
            raise UnauthorizedError("Authenticated user no longer exists.")

        user.google_sub = identity.sub
        user.email_verified = True
        user.auth_provider = AuthProviderType.HYBRID.value

        async with AuditService.org_chain_guard(ctx.organization_id):
            await AuditService.append_event(
                db,
                organization_id=ctx.organization_id,
                actor_user_id=ctx.user_id,
                actor_email=ctx.email,
                action="AUTH_GOOGLE_LINKED",
                resource_type="user",
                resource_id=ctx.user_id,
                outcome=AuditOutcome.SUCCESS,
                request_id=ctx.request_id,
                execution_mode=settings.default_execution_mode,
                metadata={"auth_provider": user.auth_provider},
            )
            await db.commit()

        return {
            "linked": True,
            "provider": "google",
            "auth_provider": user.auth_provider,
            "email_verified": user.email_verified,
        }


async def count_beta_users_and_orgs(db: AsyncSession) -> tuple[int, int]:
    """Return `(beta_user_count, total_org_count)` for capacity enforcement."""
    beta_users = int(
        (
            await db.execute(
                select(func.count(User.id)).where(User.account_tier == AccountTier.BETA.value)
            )
        ).scalar_one()
    )
    total_orgs = int((await db.execute(select(func.count(Organization.id)))).scalar_one())
    return beta_users, total_orgs
