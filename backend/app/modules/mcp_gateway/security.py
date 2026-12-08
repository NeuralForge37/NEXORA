"""MCP transport, SSRF, DNS-rebinding, redirect, TLS, stdio, and schema security validators."""

from __future__ import annotations

import hashlib
import ipaddress
import json
import os
import pathlib
import re
import socket
from collections.abc import Callable
from typing import Any
from urllib.parse import urlparse

from app.core.config import Settings
from app.core.exceptions import ForbiddenError, ValidationDomainError
from app.modules.mcp_gateway.models import MCPEnvironmentMode, MCPTransportType
from app.modules.rag.chunking import detect_prompt_injection_signals

DNSResolver = Callable[[str, int], list[str]]

_SHELL_META_RE = re.compile(r"[;&|`$><\r\n]")
_FORBIDDEN_SHELL_BASENAMES = frozenset(
    {"sh", "bash", "zsh", "dash", "cmd", "cmd.exe", "powershell", "powershell.exe", "pwsh", "pwsh.exe"}
)
_SECRET_VALUE_RE = re.compile(
    r"(AIza[0-9A-Za-z\-_]{20,}|sk-[0-9A-Za-z]{16,}|ghp_[0-9A-Za-z]{20,}|AKIA[0-9A-Z]{16}|Bearer\s+[0-9A-Za-z\-._~+/]+=*|-----BEGIN\s+[A-Z ]+PRIVATE KEY-----)",
    re.IGNORECASE,
)
_SECRET_KEY_NAME_RE = re.compile(r"(secret|token|password|api_?key|authorization|private_key)", re.IGNORECASE)
_SUPPORTED_JSON_SCHEMA_TYPES = frozenset({"string", "integer", "number", "boolean", "array", "object"})


def default_dns_resolver(hostname: str, port: int) -> list[str]:
    """Resolve hostname to unique IP string addresses using OS resolver."""
    infos = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    ips: list[str] = []
    for info in infos:
        addr = str(info[4][0])
        if addr not in ips:
            ips.append(addr)
    return ips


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


def redact_mcp_payload(data: Any, *, max_str_len: int = 800) -> Any:
    """Recursively redact secret keys/values and bound string lengths for safe storage."""
    if isinstance(data, dict):
        cleaned: dict[str, Any] = {}
        for k, v in list(data.items())[:50]:
            if _SECRET_KEY_NAME_RE.search(str(k)):
                cleaned[str(k)] = "[REDACTED]"
            else:
                cleaned[str(k)] = redact_mcp_payload(v, max_str_len=max_str_len)
        return cleaned
    if isinstance(data, list):
        return [redact_mcp_payload(item, max_str_len=max_str_len) for item in data[:50]]
    if isinstance(data, str):
        sanitized = _SECRET_VALUE_RE.sub("[REDACTED]", data)
        if len(sanitized) > max_str_len:
            return sanitized[:max_str_len] + "...[truncated]"
        return sanitized
    return data


def reject_plaintext_secrets_in_config(config: dict[str, Any]) -> None:
    """Block storing plaintext credentials inside MCP server connection_config_json."""
    for key, val in config.items():
        if _SECRET_KEY_NAME_RE.search(str(key)):
            raise ValidationDomainError(
                f"Plaintext credential field '{key}' is prohibited in server configuration. "
                "Store credentials in the AES-256-GCM Secrets Vault and pass vault_secret_id."
            )
        if isinstance(val, str) and _SECRET_VALUE_RE.search(val):
            raise ValidationDomainError(
                "Plaintext API keys, tokens, or private keys must not be stored in server configuration. "
                "Use Secrets Vault."
            )
        if isinstance(val, dict):
            reject_plaintext_secrets_in_config(val)
        elif isinstance(val, list):
            for item in val:
                if isinstance(item, str) and _SECRET_VALUE_RE.search(item):
                    raise ValidationDomainError(
                        "Plaintext secret detected in server configuration list. Use Secrets Vault."
                    )


def validate_remote_mcp_url(
    url: str,
    *,
    environment_mode: str,
    settings: Settings,
    trusted_local_infra: bool = False,
    dns_resolver: DNSResolver | None = None,
) -> str:
    """Validate remote Streamable HTTP MCP URL against SSRF, scheme, allowlist, and TLS policies."""
    cleaned = (url or "").strip()
    if not cleaned:
        raise ValidationDomainError("Remote MCP server requires a non-empty 'url'.")
    parsed = urlparse(cleaned)
    scheme = (parsed.scheme or "").lower()
    if scheme not in {"https", "http"}:
        raise ValidationDomainError(
            f"Unsupported MCP URL scheme '{scheme}'. Only HTTPS (or explicitly allowed local HTTP) is permitted."
        )
    if parsed.username or parsed.password:
        raise ValidationDomainError("Embedded credentials in MCP URLs are prohibited; use Secrets Vault.")

    hostname = (parsed.hostname or "").strip().lower()
    if not hostname:
        raise ValidationDomainError("MCP server URL must specify a valid hostname.")

    # Require HTTPS for remote LIVE / SANDBOX connections
    if scheme == "http":
        if environment_mode == MCPEnvironmentMode.LIVE.value:
            raise ValidationDomainError("HTTPS is strictly required for LIVE remote MCP servers.")
        if not (settings.mcp_allow_trusted_local_http and trusted_local_infra):
            raise ValidationDomainError(
                "Plain HTTP MCP endpoints are rejected unless mcp_allow_trusted_local_http is explicitly "
                "enabled and the server is registered as trusted local infrastructure."
            )

    # Host allowlist check (applies to non-local-trusted remote hosts)
    allowed_hosts = [h.strip().lower() for h in settings.mcp_remote_allowed_hosts if h.strip()]
    if not trusted_local_infra:
        if not allowed_hosts:
            raise ForbiddenError(
                "Remote MCP host is not allowlisted. Configure MCP_REMOTE_ALLOWED_HOSTS explicitly."
            )
        if hostname not in allowed_hosts:
            raise ForbiddenError(
                f"Remote MCP host '{hostname}' is not in the configured MCP_REMOTE_ALLOWED_HOSTS allowlist."
            )

    # Reject localhost names and private/loopback/link-local IPs unless trusted_local_infra
    if not trusted_local_infra and hostname in {"localhost", "localhost.localdomain", "ip6-localhost"}:
        raise ForbiddenError(
            "Localhost destinations are denied for remote MCP servers (SSRF protection)."
        )

    port = parsed.port or (443 if scheme == "https" else 80)
    try:
        # Direct IP literal check
        ipaddress.ip_address(hostname)
        resolved_ips = [hostname]
    except ValueError:
        resolver = dns_resolver or default_dns_resolver
        try:
            resolved_ips = resolver(hostname, port)
        except OSError as exc:
            raise ValidationDomainError(
                f"Failed to resolve MCP host '{hostname}' for SSRF validation: {exc}"
            ) from exc

    if not resolved_ips:
        raise ValidationDomainError(f"MCP host '{hostname}' did not resolve to any IP address.")

    if not trusted_local_infra:
        for ip_str in resolved_ips:
            if _is_non_public_ip(ip_str):
                raise ForbiddenError(
                    f"MCP host '{hostname}' resolved to non-public/private IP '{ip_str}' and was blocked (SSRF protection)."
                )

    return cleaned


def validate_redirect_destination(
    redirect_url: str,
    *,
    environment_mode: str,
    settings: Settings,
    trusted_local_infra: bool = False,
    dns_resolver: DNSResolver | None = None,
) -> str:
    """Re-validate any HTTP redirect destination against full SSRF & host-allowlist rules."""
    return validate_remote_mcp_url(
        redirect_url,
        environment_mode=environment_mode,
        settings=settings,
        trusted_local_infra=trusted_local_infra,
        dns_resolver=dns_resolver,
    )


def validate_stdio_config(
    config: dict[str, Any],
    *,
    settings: Settings,
) -> tuple[str, list[str], str | None, dict[str, str]]:
    """Validate local stdio MCP process config; disabled by default, zero shell execution."""
    if not settings.mcp_stdio_enabled:
        raise ForbiddenError(
            "Local stdio MCP transport is disabled by default. Explicitly enable MCP_STDIO_ENABLED "
            "and register allowed executable paths before using stdio."
        )

    executable = str(config.get("command") or "").strip()
    if not executable:
        raise ValidationDomainError("stdio MCP transport requires an explicit absolute 'command' path.")
    if _SHELL_META_RE.search(executable):
        raise ValidationDomainError("Shell metacharacters are prohibited in stdio command paths.")

    exec_path = pathlib.Path(executable)
    if not exec_path.is_absolute():
        raise ValidationDomainError(
            "Implicit PATH-based executable lookup is prohibited; provide an absolute executable path."
        )
    if exec_path.name.lower() in _FORBIDDEN_SHELL_BASENAMES:
        raise ForbiddenError(
            f"Shell interpreter '{exec_path.name}' cannot be registered as an MCP stdio server."
        )

    normalized_allowed = {
        os.path.normcase(os.path.normpath(p)) for p in settings.mcp_stdio_allowed_executables if p.strip()
    }
    normalized_exec = os.path.normcase(os.path.normpath(str(exec_path)))
    if normalized_exec not in normalized_allowed:
        raise ForbiddenError(
            f"Executable '{executable}' is not in MCP_STDIO_ALLOWED_EXECUTABLES allowlist."
        )

    raw_args = config.get("args", [])
    if not isinstance(raw_args, list):
        raise ValidationDomainError("stdio 'args' must be a list of strings.")
    args: list[str] = []
    for item in raw_args:
        arg_str = str(item)
        if _SHELL_META_RE.search(arg_str):
            raise ValidationDomainError(
                f"Shell metacharacter rejected in stdio argument '{arg_str[:40]}'."
            )
        if _SECRET_VALUE_RE.search(arg_str) or _SECRET_KEY_NAME_RE.search(arg_str):
            raise ValidationDomainError(
                "Secrets must never be passed via stdio command-line arguments."
            )
        args.append(arg_str)

    cwd_raw = config.get("cwd")
    cwd_clean: str | None = None
    if cwd_raw is not None:
        cwd_str = str(cwd_raw).strip()
        if ".." in pathlib.Path(cwd_str).parts or not pathlib.Path(cwd_str).is_absolute():
            raise ValidationDomainError("stdio 'cwd' must be an absolute path without '..' traversal.")
        if not pathlib.Path(cwd_str).is_dir():
            raise ValidationDomainError(f"stdio 'cwd' directory does not exist: {cwd_str}")
        cwd_clean = cwd_str

    raw_env = config.get("env", {})
    if not isinstance(raw_env, dict):
        raise ValidationDomainError("stdio 'env' must be a dictionary of string key/values.")
    safe_env: dict[str, str] = {}
    for k, v in raw_env.items():
        key_str = str(k).strip()
        val_str = str(v)
        if _SECRET_KEY_NAME_RE.search(key_str) or _SECRET_VALUE_RE.search(val_str):
            raise ValidationDomainError(
                f"Plaintext secret env var '{key_str}' is prohibited in stdio config; use Vault."
            )
        safe_env[key_str] = val_str

    return str(exec_path), args, cwd_clean, safe_env


def validate_server_connection_config(
    *,
    transport_type: str,
    environment_mode: str,
    connection_config: dict[str, Any],
    settings: Settings,
    dns_resolver: DNSResolver | None = None,
) -> dict[str, Any]:
    """Validate and normalize server connection configuration by transport type."""
    reject_plaintext_secrets_in_config(connection_config)

    if transport_type == MCPTransportType.STREAMABLE_HTTP.value:
        if connection_config.get("verify_tls") is False:
            raise ValidationDomainError("Disabling TLS verification (verify_tls=False) is prohibited.")
        trusted_local = bool(connection_config.get("trusted_local_infra", False))
        url = validate_remote_mcp_url(
            str(connection_config.get("url") or ""),
            environment_mode=environment_mode,
            settings=settings,
            trusted_local_infra=trusted_local,
            dns_resolver=dns_resolver,
        )
        return {
            "url": url,
            "trusted_local_infra": trusted_local,
            "verify_tls": True,
        }

    if transport_type == MCPTransportType.STDIO.value:
        cmd, args, cwd, env = validate_stdio_config(connection_config, settings=settings)
        return {
            "command": cmd,
            "args": args,
            "cwd": cwd,
            "env": env,
            "process_boundary": "explicit_allowlisted_stdio_no_shell",
        }

    if transport_type == MCPTransportType.LOCAL_IN_MEMORY_TEST.value:
        if environment_mode == MCPEnvironmentMode.LIVE.value:
            raise ValidationDomainError(
                "LOCAL_IN_MEMORY_TEST transport cannot be registered as LIVE environment mode."
            )
        profile = str(connection_config.get("test_profile") or "standard_governance_fixture").strip()
        return {"test_profile": profile}

    raise ValidationDomainError(f"Unsupported MCP transport_type '{transport_type}'.")


def compute_schema_fingerprint(schema: dict[str, Any]) -> str:
    """Compute deterministic SHA-256 fingerprint of a normalized tool input schema."""
    canonical = json.dumps(schema, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def compute_arguments_hash(arguments: dict[str, Any]) -> str:
    """Compute deterministic SHA-256 digest of exact tool invocation arguments."""
    canonical = json.dumps(arguments, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def validate_tool_input_schema(schema: Any) -> dict[str, Any]:
    """Validate untrusted remote JSON Schema structure and reject unsafe/malformed constructs."""
    if not isinstance(schema, dict):
        raise ValidationDomainError("Tool input_schema must be a JSON object.")
    schema_type = schema.get("type", "object")
    if schema_type != "object":
        raise ValidationDomainError("Tool input_schema root 'type' must be 'object'.")
    raw_serialized = json.dumps(schema)
    if len(raw_serialized.encode("utf-8")) > 32768:
        raise ValidationDomainError("Tool input_schema exceeds maximum allowed size (32 KB).")
    if "$ref" in raw_serialized:
        raise ValidationDomainError("External or dynamic '$ref' constructs are not supported in tool schemas.")

    properties = schema.get("properties", {})
    if not isinstance(properties, dict):
        raise ValidationDomainError("Tool input_schema 'properties' must be a JSON object.")
    if len(properties) > 40:
        raise ValidationDomainError("Tool input_schema exceeds maximum of 40 properties.")

    for prop_name, prop_def in properties.items():
        if not isinstance(prop_def, dict):
            raise ValidationDomainError(f"Schema property '{prop_name}' definition must be an object.")
        ptype = prop_def.get("type")
        if ptype is not None and ptype not in _SUPPORTED_JSON_SCHEMA_TYPES:
            raise ValidationDomainError(
                f"Unsupported JSON Schema type '{ptype}' for property '{prop_name}'."
            )

    required = schema.get("required", [])
    if not isinstance(required, list) or not all(isinstance(r, str) for r in required):
        raise ValidationDomainError("Tool input_schema 'required' must be a list of strings.")

    return {
        "type": "object",
        "properties": properties,
        "required": required,
        "additionalProperties": bool(schema.get("additionalProperties", False)),
    }


def validate_arguments_against_schema(
    arguments: dict[str, Any], schema: dict[str, Any]
) -> dict[str, Any]:
    """Strictly validate caller arguments against a normalized tool input schema."""
    if not isinstance(arguments, dict):
        raise ValidationDomainError("Tool arguments must be a JSON object.")
    encoded = json.dumps(arguments, default=str).encode("utf-8")
    if len(encoded) > 16384:
        raise ValidationDomainError("Tool arguments exceed maximum allowed size (16 KB).")

    properties: dict[str, Any] = schema.get("properties", {})
    required: list[str] = schema.get("required", [])
    allow_additional = bool(schema.get("additionalProperties", False))

    for req_key in required:
        if req_key not in arguments or arguments[req_key] is None:
            raise ValidationDomainError(f"Missing required tool argument: '{req_key}'.")

    for key, val in arguments.items():
        if key not in properties:
            if not allow_additional:
                raise ValidationDomainError(f"Unexpected tool argument '{key}' is not in tool schema.")
            continue
        spec = properties[key]
        expected_type = spec.get("type")
        if expected_type == "string":
            if not isinstance(val, str):
                raise ValidationDomainError(f"Tool argument '{key}' must be a string.")
            max_len = spec.get("maxLength", 4000)
            if isinstance(max_len, int) and len(val) > max_len:
                raise ValidationDomainError(f"Tool argument '{key}' exceeds maxLength {max_len}.")
        elif expected_type == "integer":
            if isinstance(val, bool) or not isinstance(val, int):
                raise ValidationDomainError(f"Tool argument '{key}' must be an integer.")
            if isinstance(spec.get("minimum"), (int, float)) and val < spec["minimum"]:
                raise ValidationDomainError(f"Tool argument '{key}' is below minimum {spec['minimum']}.")
            if isinstance(spec.get("maximum"), (int, float)) and val > spec["maximum"]:
                raise ValidationDomainError(f"Tool argument '{key}' exceeds maximum {spec['maximum']}.")
        elif expected_type == "number":
            if isinstance(val, bool) or not isinstance(val, (int, float)):
                raise ValidationDomainError(f"Tool argument '{key}' must be a number.")
        elif expected_type == "boolean":
            if not isinstance(val, bool):
                raise ValidationDomainError(f"Tool argument '{key}' must be a boolean.")
        elif expected_type == "array":
            if not isinstance(val, list):
                raise ValidationDomainError(f"Tool argument '{key}' must be an array.")
        elif expected_type == "object" and not isinstance(val, dict):
            raise ValidationDomainError(f"Tool argument '{key}' must be an object.")

        allowed_enum = spec.get("enum")
        if isinstance(allowed_enum, list) and val not in allowed_enum:
            raise ValidationDomainError(
                f"Tool argument '{key}' must be one of {allowed_enum}."
            )

    return arguments


def inspect_untrusted_tool_text(text: str) -> tuple[str, bool]:
    """Flag prompt-injection signals in untrusted remote tool descriptions/outputs."""
    signals = detect_prompt_injection_signals(text or "")
    return (text or "").strip()[:2000], bool(signals)
