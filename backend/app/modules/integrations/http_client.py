"""Hardened outbound HTTP connector & SSRF/DNS-rebinding/TLS/method/redirect validator."""

from __future__ import annotations

import fnmatch
import ipaddress
import json
from dataclasses import dataclass
from typing import Any
from urllib.parse import urljoin, urlparse

import httpx

from app.core.config import Settings
from app.core.exceptions import ForbiddenError, ValidationDomainError
from app.modules.mcp_gateway.security import (
    DNSResolver,
    default_dns_resolver,
    redact_mcp_payload,
)

_ALLOWED_HTTP_METHODS = frozenset({"GET", "POST", "PUT", "PATCH", "DELETE"})


def _is_non_public_ip(ip_str: str) -> bool:
    ip = ipaddress.ip_address(ip_str)
    return bool(
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validate_connector_url(
    url: str,
    *,
    environment_mode: str,
    settings: Settings,
    trusted_local_infra: bool = False,
    dns_resolver: DNSResolver | None = None,
) -> str:
    """Validate connector or webhook destination URL against SSRF, scheme, allowlist & TLS rules."""
    cleaned = (url or "").strip()
    if not cleaned:
        raise ValidationDomainError("Destination URL cannot be empty.")
    parsed = urlparse(cleaned)
    scheme = (parsed.scheme or "").lower()
    if scheme not in {"https", "http"}:
        raise ValidationDomainError(
            f"Unsafe URL scheme '{scheme}' rejected. Only HTTPS (or explicitly allowed local HTTP) is permitted."
        )
    if parsed.username or parsed.password:
        raise ValidationDomainError("Embedded credentials in URLs are prohibited; use Secrets Vault.")
    if parsed.query and any(
        tok in parsed.query.lower() for tok in ("api_key=", "apikey=", "token=", "secret=", "password=")
    ):
        raise ValidationDomainError(
            "Secrets must NEVER be passed in URL query strings; use Vault-backed headers."
        )

    hostname = (parsed.hostname or "").strip().lower()
    if not hostname:
        raise ValidationDomainError("Destination URL must include a valid hostname.")

    if scheme == "http":
        if environment_mode == "LIVE":
            raise ValidationDomainError("HTTPS is strictly required for LIVE external endpoints.")
        if not (settings.connector_allow_trusted_local_http and trusted_local_infra):
            raise ValidationDomainError(
                "Plain HTTP endpoints are blocked unless connector_allow_trusted_local_http is enabled "
                "for an explicitly trusted local infrastructure endpoint."
            )

    allowed_hosts = [h.strip().lower() for h in settings.connector_allowed_hosts if h.strip()]
    if not trusted_local_infra:
        if not allowed_hosts:
            raise ForbiddenError(
                "External destination host is not allowlisted. Configure CONNECTOR_ALLOWED_HOSTS explicitly."
            )
        if hostname not in allowed_hosts:
            raise ForbiddenError(
                f"Host '{hostname}' is not in the configured CONNECTOR_ALLOWED_HOSTS allowlist."
            )
        if hostname in {"localhost", "localhost.localdomain", "ip6-localhost"}:
            raise ForbiddenError("Localhost destinations are denied (SSRF protection).")

    port = parsed.port or (443 if scheme == "https" else 80)
    try:
        ipaddress.ip_address(hostname)
        resolved_ips = [hostname]
    except ValueError:
        resolver = dns_resolver or default_dns_resolver
        try:
            resolved_ips = resolver(hostname, port)
        except OSError as exc:
            raise ValidationDomainError(f"DNS resolution failed for '{hostname}': {exc}") from exc

    if not resolved_ips:
        raise ValidationDomainError(f"Host '{hostname}' resolved to zero IP addresses.")

    if not trusted_local_infra:
        for ip_str in resolved_ips:
            if _is_non_public_ip(ip_str):
                raise ForbiddenError(
                    f"Host '{hostname}' resolved to private/loopback/metadata IP '{ip_str}' (SSRF blocked)."
                )

    return cleaned


def validate_endpoint_path_allowed(path: str, allowed_patterns: list[str]) -> str:
    """Validate relative endpoint path against connector allowlist patterns."""
    cleaned = (path or "/").strip()
    if "://" in cleaned or cleaned.startswith("//"):
        raise ValidationDomainError(
            "Endpoint path must be relative to the connector base_url (no full URL override)."
        )
    if not cleaned.startswith("/"):
        cleaned = "/" + cleaned
    if ".." in cleaned.split("/"):
        raise ValidationDomainError("Path traversal ('..') is prohibited in endpoint paths.")
    if allowed_patterns and not any(fnmatch.fnmatch(cleaned, pat) for pat in allowed_patterns):
        raise ForbiddenError(
            f"Endpoint path '{cleaned}' is not permitted by connector allowed_endpoint_patterns."
        )
    return cleaned


def validate_http_methods(methods: list[str]) -> list[str]:
    if not methods:
        return ["GET"]
    normalized: list[str] = []
    for m in methods:
        up = m.strip().upper()
        if up not in _ALLOWED_HTTP_METHODS:
            raise ValidationDomainError(f"Unsupported HTTP method '{m}'.")
        if up not in normalized:
            normalized.append(up)
    return normalized


@dataclass(frozen=True)
class SafeHTTPResponse:
    status_code: int
    headers_summary: dict[str, str]
    body_text: str
    body_json: dict[str, Any] | list[Any] | None
    byte_length: int


async def execute_safe_http_request(
    *,
    url: str,
    method: str,
    environment_mode: str,
    settings: Settings,
    trusted_local_infra: bool = False,
    headers: dict[str, str] | None = None,
    json_body: dict[str, Any] | None = None,
    raw_body: bytes | None = None,
    timeout_seconds: int = 15,
    max_response_bytes: int = 65536,
    dns_resolver: DNSResolver | None = None,
    transport_override: httpx.AsyncBaseTransport | None = None,
) -> SafeHTTPResponse:
    """Execute a strictly SSRF-validated, TLS-verified, size-bounded outbound HTTP request."""
    # Re-validate destination at request execution time (prevents DNS rebinding!)
    validated_url = validate_connector_url(
        url,
        environment_mode=environment_mode,
        settings=settings,
        trusted_local_infra=trusted_local_infra,
        dns_resolver=dns_resolver,
    )

    timeout_cfg = httpx.Timeout(
        connect=min(5.0, float(timeout_seconds)),
        read=float(timeout_seconds),
        write=min(10.0, float(timeout_seconds)),
        pool=5.0,
    )
    client_kwargs: dict[str, Any] = {
        "verify": True,  # NEVER disable TLS verification
        "follow_redirects": False,  # NEVER follow blind redirects
        "timeout": timeout_cfg,
    }
    if transport_override is not None:
        client_kwargs["transport"] = transport_override

    async with httpx.AsyncClient(**client_kwargs) as client:
        resp = await client.request(
            method=method.upper(),
            url=validated_url,
            headers=headers or {},
            json=json_body if raw_body is None else None,
            content=raw_body,
        )

    # Reject redirects to disallowed or private destinations explicitly
    if resp.status_code in {301, 302, 303, 307, 308}:
        loc = resp.headers.get("location", "")
        resolved_loc = urljoin(validated_url, loc)
        try:
            validate_connector_url(
                resolved_loc,
                environment_mode=environment_mode,
                settings=settings,
                trusted_local_infra=trusted_local_infra,
                dns_resolver=dns_resolver,
            )
        except (ForbiddenError, ValidationDomainError) as exc:
            raise ForbiddenError(f"Blocked unsafe HTTP redirect destination: {exc.detail}") from exc
        raise ForbiddenError(
            "Outbound HTTP redirects are disabled for security; register the final destination explicitly."
        )

    raw_bytes = resp.content or b""
    effective_cap = min(max_response_bytes, settings.connector_max_response_bytes)
    if len(raw_bytes) > effective_cap:
        raise ValidationDomainError(
            f"Outbound HTTP response ({len(raw_bytes)} bytes) exceeded max limit ({effective_cap} bytes)."
        )

    text_body = raw_bytes.decode("utf-8", errors="replace")
    parsed_json: dict[str, Any] | list[Any] | None = None
    try:
        candidate = json.loads(text_body)
        if isinstance(candidate, (dict, list)):
            parsed_json = redact_mcp_payload(candidate)
    except ValueError:
        parsed_json = None

    safe_headers = {
        k.lower(): v[:120]
        for k, v in resp.headers.items()
        if k.lower() in {"content-type", "x-request-id", "retry-after"}
    }
    return SafeHTTPResponse(
        status_code=resp.status_code,
        headers_summary=safe_headers,
        body_text=str(redact_mcp_payload(text_body, max_str_len=2000)),
        body_json=parsed_json,
        byte_length=len(raw_bytes),
    )
