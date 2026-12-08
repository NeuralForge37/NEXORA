"""Replaceable STT, TTS, and Telephony adapter protocols & deterministic local implementations."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from app.core.exceptions import ValidationDomainError

ALLOWED_AUDIO_EXTENSIONS = frozenset({".wav", ".mp3", ".ogg", ".txt"})
ALLOWED_AUDIO_CONTENT_TYPES = frozenset(
    {
        "audio/wav",
        "audio/x-wav",
        "audio/mpeg",
        "audio/mp3",
        "audio/ogg",
        "text/plain",
        "application/octet-stream",
    }
)


def validate_audio_upload(
    *, filename: str, content_type: str | None, data: bytes, max_bytes: int
) -> tuple[str, str]:
    """Validate audio upload extension, magic bytes, and size limit."""
    cleaned_name = (filename or "").strip()
    if not cleaned_name:
        raise ValidationDomainError("Audio filename is required.")
    dot_idx = cleaned_name.rfind(".")
    ext = cleaned_name[dot_idx:].lower() if dot_idx != -1 else ""
    if ext not in ALLOWED_AUDIO_EXTENSIONS:
        raise ValidationDomainError(
            f"Unsupported audio format '{ext or 'none'}'. Allowed: {', '.join(sorted(ALLOWED_AUDIO_EXTENSIONS))}."
        )
    if not data:
        raise ValidationDomainError("Uploaded audio file is empty.")
    if len(data) > max_bytes:
        raise ValidationDomainError(
            f"Audio file exceeds maximum allowed size ({max_bytes} bytes)."
        )

    # Reject PE/ELF/script executable headers disguised as audio
    if data[:2] == b"MZ" or data[:4] == b"\x7fELF" or data[:2] == b"#!":
        raise ValidationDomainError("Executable binary content rejected by audio upload security.")

    # Verify magic bytes for binary audio formats
    if ext == ".wav" and not (len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WAVE"):
        raise ValidationDomainError("Invalid WAV file signature (expected RIFF/WAVE header).")
    if ext == ".ogg" and not data.startswith(b"OggS"):
        raise ValidationDomainError("Invalid OGG file signature (expected OggS header).")
    if ext == ".mp3" and not (
        data.startswith(b"ID3") or (len(data) >= 2 and data[0] == 0xFF and (data[1] & 0xE0) == 0xE0)
    ):
        raise ValidationDomainError("Invalid MP3 file signature (expected ID3 or MPEG sync frame).")

    ctype = (content_type or "application/octet-stream").split(";")[0].strip().lower()
    if ctype not in ALLOWED_AUDIO_CONTENT_TYPES:
        raise ValidationDomainError(f"Unsupported audio content type '{ctype}'.")
    return ext, ctype


@dataclass(frozen=True)
class TranscriptionResult:
    text: str
    confidence: float
    provider_name: str


@dataclass(frozen=True)
class SynthesisResult:
    provider_name: str
    execution_mode: str
    estimated_duration_seconds: float
    text_length: int
    audio_generated: bool


class STTProvider(Protocol):
    """Replaceable Speech-to-Text provider contract."""

    async def transcribe(
        self,
        *,
        audio_bytes: bytes,
        filename: str,
        ext: str,
        transcript_hint: str | None = None,
    ) -> TranscriptionResult: ...


class TTSProvider(Protocol):
    """Replaceable Text-to-Speech provider contract."""

    async def synthesize_preview(self, *, text: str, execution_mode: str) -> SynthesisResult: ...


class TelephonyProvider(Protocol):
    """Replaceable Telephony provider contract."""

    provider_name: str
    live_telephony_available: bool


class SimulationSTTAdapter:
    """Deterministic local STT adapter for offline WAV/MP3/OGG/TXT testing."""

    async def transcribe(
        self,
        *,
        audio_bytes: bytes,
        filename: str,
        ext: str,
        transcript_hint: str | None = None,
    ) -> TranscriptionResult:
        if transcript_hint and transcript_hint.strip():
            return TranscriptionResult(
                text=transcript_hint.strip(),
                confidence=0.97,
                provider_name="simulation_stt",
            )
        if ext == ".txt":
            decoded = audio_bytes.decode("utf-8", errors="replace").strip()
            if not decoded:
                raise ValidationDomainError("Transcript text file contains no readable text.")
            return TranscriptionResult(
                text=decoded[:4000],
                confidence=0.99,
                provider_name="simulation_stt",
            )
        # Deterministic extraction from local binary audio metadata / trailing ASCII tag if present
        tail_ascii = "".join(chr(b) for b in audio_bytes[-120:] if 32 <= b <= 126).strip()
        if len(tail_ascii) >= 10:
            transcript = tail_ascii
        else:
            transcript = (
                f"Simulated local transcription for {filename} ({len(audio_bytes)} bytes): "
                "Customer requesting order status and support assistance."
            )
        return TranscriptionResult(
            text=transcript,
            confidence=0.94,
            provider_name="simulation_stt",
        )


class SimulationTTSAdapter:
    """Deterministic local TTS adapter; never streams paid cloud telephony audio."""

    async def synthesize_preview(self, *, text: str, execution_mode: str) -> SynthesisResult:
        words = max(1, len((text or "").split()))
        return SynthesisResult(
            provider_name="simulation_tts",
            execution_mode="SIMULATION" if execution_mode == "SIMULATION" else execution_mode,
            estimated_duration_seconds=round(words / 2.5, 2),
            text_length=len(text or ""),
            audio_generated=False,
        )


class SimulationTelephonyAdapter:
    """Local simulation telephony representation (no PSTN/SIP/paid call capability)."""

    provider_name = "simulation_voice"
    live_telephony_available = False


def extract_voice_intent(transcript_text: str) -> str:
    """Deterministic intent classifier for voice transcripts."""
    lowered = (transcript_text or "").lower()
    if any(k in lowered for k in ("invoice", "refund", "billing", "payment", "charge")):
        return "BILLING_INQUIRY"
    if any(k in lowered for k in ("cancel", "urgent", "manager", "escalate", "broken", "outage")):
        return "SUPPORT_ESCALATION"
    if any(k in lowered for k in ("appointment", "schedule", "book", "meeting", "demo")):
        return "APPOINTMENT_REQUEST"
    if any(k in lowered for k in ("order", "delivery", "shipment", "tracking", "status")):
        return "ORDER_STATUS"
    return "GENERAL_INQUIRY"


def summarize_voice_transcript(segments: list[str], intent: str) -> str:
    """Create a concise, deterministic summary from redacted transcript segments."""
    if not segments:
        return "No transcript segments recorded."
    joined = " ".join(s.strip() for s in segments if s.strip())
    snippet = joined[:280] + ("..." if len(joined) > 280 else "")
    return f"Intent={intent}. Segments={len(segments)}. Summary: {snippet}"
