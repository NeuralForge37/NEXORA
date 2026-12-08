"""Security validators for CSV uploads and formula-injection safe CSV exports."""

from __future__ import annotations

import csv
import io
import re
from typing import Any

from app.core.exceptions import ValidationDomainError

MAX_CSV_BYTES = 2 * 1024 * 1024  # 2 MB safe local limit
MAX_CSV_ROWS = 2000

_FORBIDDEN_MAGIC_PREFIXES: tuple[bytes, ...] = (
    b"MZ",  # Windows PE/EXE
    b"\x7fELF",  # Linux ELF
    b"PK\x03\x04",  # ZIP / Office archive
    b"%PDF",  # PDF
    b"\x89PNG",  # PNG
    b"\xff\xd8\xff",  # JPEG
)

_FORMULA_PREFIXES: tuple[str, ...] = ("=", "+", "-", "@", "\t", "\r")
_SAFE_FILENAME_RE = re.compile(r"^[A-Za-z0-9._-]{1,160}$")


def validate_upload_filename(filename: str | None) -> str:
    """Reject path traversal attempts, null bytes, and non-CSV filenames."""
    if not filename or not filename.strip():
        raise ValidationDomainError("Uploaded file must have a valid filename.")
    raw = filename.strip()
    if ".." in raw or "/" in raw or "\\" in raw or "\x00" in raw:
        raise ValidationDomainError("Filename contains forbidden path traversal characters.")
    if not _SAFE_FILENAME_RE.match(raw):
        raise ValidationDomainError("Filename contains unsupported characters.")
    if not raw.lower().endswith(".csv"):
        raise ValidationDomainError("Only .csv files are accepted for tabular data import.")
    return raw


def parse_and_validate_csv(
    raw_bytes: bytes,
    *,
    max_bytes: int = MAX_CSV_BYTES,
    max_rows: int = MAX_CSV_ROWS,
) -> tuple[list[str], list[dict[str, str]]]:
    """Inspect file bytes (not trusting MIME), enforce UTF-8, and parse rows safely."""
    if not raw_bytes:
        raise ValidationDomainError("Uploaded CSV file is empty.")
    if len(raw_bytes) > max_bytes:
        raise ValidationDomainError(
            f"Uploaded CSV exceeds maximum allowed size of {max_bytes} bytes."
        )
    if b"\x00" in raw_bytes:
        raise ValidationDomainError("Binary or null-byte content is not allowed in CSV uploads.")
    for magic in _FORBIDDEN_MAGIC_PREFIXES:
        if raw_bytes.startswith(magic):
            raise ValidationDomainError("Uploaded file content does not appear to be plain CSV text.")

    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValidationDomainError("CSV file must be valid UTF-8 encoded text.") from exc

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ValidationDomainError("CSV file is missing a header row.")
    headers = [h.strip() for h in reader.fieldnames if h and h.strip()]
    if not headers:
        raise ValidationDomainError("CSV header row contains no usable column names.")

    rows: list[dict[str, str]] = []
    for idx, row in enumerate(reader, start=1):
        if idx > max_rows:
            raise ValidationDomainError(
                f"CSV row count exceeds maximum allowed limit of {max_rows} rows."
            )
        cleaned = {
            (k.strip() if k else ""): (v.strip() if isinstance(v, str) else "")
            for k, v in row.items()
            if k is not None and k.strip()
        }
        if any(cleaned.values()):
            rows.append(cleaned)

    if not rows:
        raise ValidationDomainError("CSV file contains headers but no data rows.")
    return headers, rows


def sanitize_csv_cell(value: Any) -> str:
    """Neutralize spreadsheet formula injection (CSV Injection / DDE) on export."""
    if value is None:
        return ""
    text = str(value)
    stripped = text.lstrip(" ")
    if stripped and (stripped[0] in _FORMULA_PREFIXES or text[0] in _FORMULA_PREFIXES):
        return f"'{text}"
    return text


def render_safe_csv(headers: list[str], rows: list[dict[str, Any]]) -> str:
    """Render RFC 4180 CSV with every cell sanitized against formula injection."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow([sanitize_csv_cell(h) for h in headers])
    for row in rows:
        writer.writerow([sanitize_csv_cell(row.get(h, "")) for h in headers])
    return buf.getvalue()
