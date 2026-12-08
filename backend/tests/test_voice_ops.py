"""Comprehensive tests for Module 12 (Voice AI & Telephony Operations) in SIMULATION mode."""

from __future__ import annotations

import pytest
from httpx import AsyncClient

from tests.conftest import register_org_admin


def _auth_headers(session: dict) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {session['tokens']['access_token']}",
        "X-Organization-ID": session["user"]["active_organization"]["id"],
    }


def _make_minimal_wav_bytes() -> bytes:
    """Create a valid minimal RIFF/WAVE header payload for local offline audio tests."""
    return b"RIFF\x24\x00\x00\x00WAVEfmt \x10\x00\x00\x00\x01\x00\x01\x00\x40\x1f\x00\x00\x80\x3e\x00\x00\x02\x00\x10\x00data\x00\x00\x00\x00"


@pytest.mark.simulation
@pytest.mark.asyncio
async def test_voice_consent_audio_security_pii_redaction_crm_and_handoff(
    client: AsyncClient,
) -> None:
    admin = await register_org_admin(client, email="voice-admin@acme.test", organization_name="Voice Org A")
    org_b = await register_org_admin(client, email="voice-other@beta.test", organization_name="Voice Org B")
    h_a = _auth_headers(admin)
    h_b = _auth_headers(org_b)

    # Create CRM contact matching caller phone
    contact = (
        await client.post(
            "/api/v1/crm/contacts",
            headers=h_a,
            json={
                "first_name": "Grace",
                "last_name": "Hopper",
                "email": "grace@acme.test",
                "phone": "+16505553333",
            },
        )
    ).json()["data"]

    # 1. LIVE telephony disabled by default (403)
    live_denied = await client.post(
        "/api/v1/voice/sessions",
        headers=h_a,
        json={"direction": "INBOUND", "channel_mode": "LIVE", "consent_recorded": True},
    )
    assert live_denied.status_code == 403

    # 2. Create SIMULATION session WITHOUT consent -> transcription blocked (403)
    sess_resp = await client.post(
        "/api/v1/voice/sessions",
        headers=h_a,
        json={
            "direction": "LOCAL_UPLOAD",
            "channel_mode": "SIMULATION",
            "caller_phone": "+16505553333",
            "consent_recorded": False,
        },
    )
    assert sess_resp.status_code == 201, sess_resp.text
    sess = sess_resp.json()["data"]
    sid = sess["id"]
    assert sess["crm_contact_id"] == contact["id"]
    assert "+16505553333" not in sess["caller_masked"]

    no_consent = await client.post(
        f"/api/v1/voice/sessions/{sid}/turn",
        headers=h_a,
        json={"speaker": "CALLER", "transcript_text": "Should fail without consent"},
    )
    assert no_consent.status_code == 403

    # 3. Record consent -> reject fake disguised PE executable .wav (422)
    consent_ok = await client.post(
        f"/api/v1/voice/sessions/{sid}/consent",
        headers=h_a,
        json={"consent_recorded": True},
    )
    assert consent_ok.status_code == 200
    assert consent_ok.json()["data"]["consent_recorded"] is True

    fake_exe = await client.post(
        f"/api/v1/voice/sessions/{sid}/transcribe-audio",
        headers=h_a,
        files={"file": ("malware.wav", b"MZ\x90\x00NOT_A_WAV", "audio/wav")},
    )
    assert fake_exe.status_code == 422

    # 4. Upload valid RIFF/WAVE local audio with PII in transcript -> auto-redacted!
    wav_ok = await client.post(
        f"/api/v1/voice/sessions/{sid}/transcribe-audio",
        headers=h_a,
        files={"file": ("billing_call.wav", _make_minimal_wav_bytes(), "audio/wav")},
        data={
            "transcript_hint": "Hi, my invoice #404 has a billing charge. Email me at grace@secret.test or call +16505553333."
        },
    )
    assert wav_ok.status_code == 200, wav_ok.text
    transcribed = wav_ok.json()["data"]
    assert transcribed["status"] == "TRANSCRIBED"
    assert transcribed["detected_intent"] == "BILLING_INQUIRY"
    assert transcribed["pii_redacted"] is True
    assert "grace@secret.test" not in transcribed["summary_text"]
    assert "[REDACTED_EMAIL]" in transcribed["segments"][0]["raw_text_redacted"]
    assert "[REDACTED_PHONE]" in transcribed["segments"][0]["raw_text_redacted"]
    assert transcribed["crm_activity_approved"] is False

    # 5. Explicitly approve CRM Call Activity (and reject duplicate approval 409)
    crm_ok = await client.post(
        f"/api/v1/voice/sessions/{sid}/approve-crm-activity",
        headers=h_a,
        json={},
    )
    assert crm_ok.status_code == 200, crm_ok.text
    assert crm_ok.json()["data"]["crm_activity_approved"] is True
    assert crm_ok.json()["data"]["crm_activity_id"] is not None

    crm_dup = await client.post(
        f"/api/v1/voice/sessions/{sid}/approve-crm-activity",
        headers=h_a,
        json={},
    )
    assert crm_dup.status_code == 409

    # 6. Human handoff emits Module 20 VOICE_ALERT notification
    handoff = await client.post(
        f"/api/v1/voice/sessions/{sid}/handoff",
        headers=h_a,
        json={"reason": "Billing specialist requested"},
    )
    assert handoff.status_code == 200
    assert handoff.json()["data"]["status"] == "HANDOFF_REQUESTED"

    inbox = (await client.get("/api/v1/notifications", headers=h_a)).json()["data"]["items"]
    assert any(n["category"] == "VOICE_HANDOFF" and n["source_module"] == "voice" for n in inbox)

    # 7. Cross-tenant isolation (Org B gets 404)
    assert (await client.get(f"/api/v1/voice/sessions/{sid}", headers=h_b)).status_code == 404
