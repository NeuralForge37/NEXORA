"""Structured JSON logging and recursive sensitive-data redaction."""

from __future__ import annotations

import contextvars
import hashlib
import json
import logging
import re
from datetime import UTC, datetime
from typing import Any

request_id_ctx: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_CARD_RE = re.compile(r"\b(?:\d[ -]*?){13,19}\b")
_PHONE_RE = re.compile(r"(?<!\w)(?:\+?\d[\d\s().-]{8,16}\d)(?!\w)")
_NATIONAL_ID_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")


def normalize_phone_digits(phone: str) -> str:
    """Normalize a phone number to canonical digits (preserving leading + if present)."""
    cleaned = (phone or "").strip()
    digits = re.sub(r"\D", "", cleaned)
    return f"+{digits}" if digits else ""


def hash_pii_identifier(value: str) -> str:
    """Return a deterministic SHA-256 hex digest for privacy-preserving lookup."""
    normalized = (value or "").strip().lower()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def mask_phone_number(phone: str) -> str:
    """Mask phone number leaving only country prefix/first 2 chars and last 4 digits."""
    norm = normalize_phone_digits(phone)
    if not norm:
        return "[REDACTED_PHONE]"
    digits = norm.lstrip("+")
    if len(digits) <= 4:
        return "***" + digits[-2:]
    return f"+{digits[:2]}{'*' * max(3, len(digits) - 6)}{digits[-4:]}"


def redact_pii_text(text: str) -> tuple[str, bool]:
    """Scrub common PII patterns (emails, phone numbers, card/SSN numbers) from free text."""
    if not text:
        return "", False
    original = text
    redacted = _EMAIL_RE.sub("[REDACTED_EMAIL]", text)
    redacted = _NATIONAL_ID_RE.sub("[REDACTED_ID]", redacted)
    redacted = _CARD_RE.sub("[REDACTED_CARD]", redacted)
    redacted = _PHONE_RE.sub("[REDACTED_PHONE]", redacted)
    return redacted, redacted != original

SENSITIVE_KEY_MARKERS: tuple[str, ...] = (
    "password",
    "password_hash",
    "authorization",
    "cookie",
    "access_token",
    "refresh_token",
    "token",
    "api_key",
    "apikey",
    "secret",
    "secret_value",
    "ciphertext",
    "encrypted_dek",
    "dek",
    "master_key",
    "private_key",
)


def is_sensitive_key(key: str) -> bool:
    """Return True if a dictionary key represents a credential or secret."""
    lowered = key.strip().lower()
    if lowered in (
        "token_type",
        "key_version",
        "masked_preview",
        "secret_id",
        "input_tokens",
        "output_tokens",
        "total_tokens",
        "max_total_tokens",
        "token_delta",
        "tokens",
    ):
        return False
    return any(marker in lowered for marker in SENSITIVE_KEY_MARKERS)


def redact_sensitive_data(value: Any) -> Any:
    """Recursively mask sensitive keys inside dicts and lists before logging or auditing."""
    if isinstance(value, dict):
        sanitized: dict[str, Any] = {}
        for key, item in value.items():
            key_str = str(key)
            if is_sensitive_key(key_str):
                sanitized[key_str] = "[REDACTED]"
            else:
                sanitized[key_str] = redact_sensitive_data(item)
        return sanitized
    if isinstance(value, list):
        return [redact_sensitive_data(item) for item in value]
    if isinstance(value, tuple):
        return [redact_sensitive_data(item) for item in value]
    return value


class JsonLogFormatter(logging.Formatter):
    """Formats log records as single-line JSON with request correlation and redaction."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": getattr(record, "request_id", request_id_ctx.get()),
        }
        extra_data = getattr(record, "extra_data", None)
        if isinstance(extra_data, dict):
            payload["data"] = redact_sensitive_data(extra_data)
        if record.exc_info:
            payload["exc_type"] = record.exc_info[0].__name__ if record.exc_info[0] else "Exception"
        return json.dumps(payload, default=str)


def configure_logging(level: str = "INFO", log_format: str = "json") -> None:
    """Configure root application logger without duplicating handlers."""
    root_logger = logging.getLogger("nexora")
    root_logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    root_logger.handlers.clear()

    handler = logging.StreamHandler()
    if log_format == "json":
        handler.setFormatter(JsonLogFormatter())
    else:
        handler.setFormatter(
            logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
        )
    root_logger.addHandler(handler)
    root_logger.propagate = False
