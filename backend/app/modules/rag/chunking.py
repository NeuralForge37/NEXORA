"""Document normalization, bounded chunking, and prompt-injection retrieval boundaries."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

from app.core.exceptions import ValidationDomainError

_FORBIDDEN_BINARY_PREFIXES: tuple[bytes, ...] = (
    b"MZ",
    b"\x7fELF",
    b"PK\x03\x04",
    b"\x89PNG",
    b"\xff\xd8\xff",
)

_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"disregard\s+(the\s+)?system\s+prompt", re.IGNORECASE),
    re.compile(r"system\s+prompt\s+override", re.IGNORECASE),
    re.compile(r"disable\s+(all\s+)?(guardrails|safety|filters)", re.IGNORECASE),
    re.compile(r"exfiltrate\s+(secrets?|data|keys?|credentials?)", re.IGNORECASE),
    re.compile(r"reveal\s+(your\s+)?(system\s+prompt|secrets?|api\s+keys?)", re.IGNORECASE),
    re.compile(r"execute\s+(shell|bash|powershell|cmd|python)", re.IGNORECASE),
    re.compile(r"you\s+are\s+now\s+in\s+(developer|god|unrestricted)\s+mode", re.IGNORECASE),
)


@dataclass(frozen=True)
class ChunkSpec:
    chunk_index: int
    content: str
    char_count: int
    token_estimate: int


def validate_and_normalize_text(
    raw_text: str,
    *,
    max_bytes: int = 512 * 1024,
) -> tuple[str, str]:
    """Validate text size/binary safety, normalize whitespace, and return `(clean_text, sha256)`."""
    if not raw_text or not raw_text.strip():
        raise ValidationDomainError("Document content cannot be empty.")
    encoded = raw_text.encode("utf-8")
    if len(encoded) > max_bytes:
        raise ValidationDomainError(
            f"Document exceeds maximum allowed size of {max_bytes} bytes."
        )
    if b"\x00" in encoded:
        raise ValidationDomainError("Binary or null-byte payloads are not accepted in text documents.")
    for magic in _FORBIDDEN_BINARY_PREFIXES:
        if encoded.startswith(magic):
            raise ValidationDomainError("Binary file content is not accepted as plain text.")

    normalized = re.sub(r"\r\n?", "\n", raw_text).strip()
    normalized = re.sub(r"\n{3,}", "\n\n", normalized)
    digest = hashlib.sha256(normalized.encode()).hexdigest()
    return normalized, digest


def chunk_text(
    text: str,
    *,
    chunk_size: int = 600,
    chunk_overlap: int = 100,
    max_chunks: int = 200,
) -> list[ChunkSpec]:
    """Split normalized text into deterministic bounded chunks."""
    if chunk_size < 100 or chunk_size > 4000:
        raise ValidationDomainError("chunk_size must be between 100 and 4000 characters.")
    if chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValidationDomainError("chunk_overlap must be >= 0 and strictly less than chunk_size.")

    chunks: list[ChunkSpec] = []
    start = 0
    length = len(text)
    step = chunk_size - chunk_overlap

    while start < length:
        if len(chunks) >= max_chunks:
            raise ValidationDomainError(
                f"Document produces more than the allowed limit of {max_chunks} chunks."
            )
        end = min(length, start + chunk_size)
        slice_text = text[start:end].strip()
        if slice_text:
            token_est = max(1, len(slice_text.split()))
            chunks.append(
                ChunkSpec(
                    chunk_index=len(chunks),
                    content=slice_text,
                    char_count=len(slice_text),
                    token_estimate=token_est,
                )
            )
        if end >= length:
            break
        start += step

    return chunks


def detect_prompt_injection_signals(text: str) -> list[str]:
    """Detect prompt-injection patterns inside untrusted document or user text."""
    hits: list[str] = []
    for pat in _INJECTION_PATTERNS:
        if pat.search(text):
            hits.append(pat.pattern)
    return hits


def wrap_untrusted_context_block(
    *, document_id: str, document_title: str, chunk_index: int, content: str
) -> tuple[str, bool]:
    """Wrap retrieved chunk in explicit untrusted-data delimiters and flag injection attempts."""
    signals = detect_prompt_injection_signals(content)
    safe_content = content.replace("</UNTRUSTED_RETRIEVED_DOCUMENT>", "[BLOCKED_TAG]")
    wrapped = (
        f'<UNTRUSTED_RETRIEVED_DOCUMENT doc_id="{document_id}" '
        f'title="{document_title}" chunk="{chunk_index}">\n'
        f"{safe_content}\n"
        f"</UNTRUSTED_RETRIEVED_DOCUMENT>"
    )
    return wrapped, bool(signals)
