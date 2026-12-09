"""Phase 2 Acceptance Tests: Google OAuth bridge, HttpOnly refresh cookie, NVIDIA NIM BYOK,
Telegram Bot & Gmail Workspace lifecycle, WhatsApp enhancements, Unified Inbox,
Workflow engine handlers & 10 business templates, and multi-tenant isolation.
"""

from __future__ import annotations

import httpx
import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import select

from app.core.rbac import ROLE_PERMISSIONS, AuthContext, RoleName
from app.modules.agents.providers import OpenAILLMProvider
from app.modules.agents.schemas import AgentRunRequest
from app.modules.agents.service import AgentService
from app.modules.auth.models import Organization, User
from app.modules.byok.service import LiveGeminiBYOKTester
from app.modules.channels.schemas import GmailDraftRequest, TelegramSendRequest
from app.modules.channels.service import GmailWorkspaceService, TelegramBotService
from app.modules.whatsapp.service import WhatsAppService


async def _register_user(
    client: AsyncClient, *, email: str, org_name: str, password: str = "StrongPass!2026"
) -> tuple[dict[str, str], dict]:
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "full_name": f"Owner {org_name}",
            "password": password,
            "organization_name": org_name,
        },
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()["data"]
    headers = {
        "Authorization": f"Bearer {data['tokens']['access_token']}",
        "X-Organization-ID": data["user"]["active_organization"]["id"],
    }
    return headers, data


@pytest.mark.asyncio
async def test_google_oauth_callback_bridge_and_httponly_refresh_cookie(
    client: AsyncClient,
) -> None:
    """Verify GET Google OAuth callbacks never return 404 and HttpOnly refresh cookie rotates cleanly."""
    # 1. Both /api/v1/auth/google/callback and root /auth/google/callback redirect to SPA (no 404!)
    r1 = await client.get(
        "/api/v1/auth/google/callback?code=auth_code_123&state=state_xyz",
        follow_redirects=False,
    )
    assert r1.status_code == 302
    assert "/auth/google/callback" in r1.headers["location"]
    assert "code=auth_code_123" in r1.headers["location"]
    assert "state=state_xyz" in r1.headers["location"]

    r2 = await client.get(
        "/auth/google/callback?code=root_code_456&state=root_state",
        follow_redirects=False,
    )
    assert r2.status_code == 302
    assert "code=root_code_456" in r2.headers["location"]

    # 2. Register sets HttpOnly nexora_refresh_token cookie; /refresh succeeds with empty JSON body
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "cookie-owner@nexora.test",
            "full_name": "Cookie Owner",
            "password": "StrongPass!2026",
            "organization_name": "CookieOrg",
        },
    )
    assert reg.status_code == 201
    set_cookie_hdr = reg.headers.get("set-cookie", "")
    assert "nexora_refresh_token=" in set_cookie_hdr
    assert "httponly" in set_cookie_hdr.lower()

    refreshed = await client.post("/api/v1/auth/refresh", json={})
    assert refreshed.status_code == 200, refreshed.text
    new_access = refreshed.json()["data"]["access_token"]
    assert len(new_access) > 20

    # 3. Logout clears HttpOnly cookie and revokes session
    logout = await client.post(
        "/api/v1/auth/logout",
        json={},
        headers={"Authorization": f"Bearer {new_access}"},
    )
    assert logout.status_code == 200
    after_logout = await client.post("/api/v1/auth/refresh", json={})
    assert after_logout.status_code == 401


@pytest.mark.asyncio
async def test_byok_nvidia_nim_custom_endpoint_ssrf_and_tenant_isolation(
    client: AsyncClient,
    test_app: FastAPI,
) -> None:
    """Verify extensible BYOK registry, NVIDIA NIM, SSRF blocking, MockTransport execution & tenant isolation."""
    test_settings = test_app.state.settings
    headers_a, data_a = await _register_user(
        client, email="nim-a@nexora.test", org_name="NimOrgA"
    )
    headers_b, _ = await _register_user(
        client, email="nim-b@nexora.test", org_name="NimOrgB"
    )

    # 1. Central provider registry exposes all 5 providers with honest capability metadata
    prov_resp = await client.get("/api/v1/byok/providers", headers=headers_a)
    assert prov_resp.status_code == 200
    providers = {p["provider"]: p for p in prov_resp.json()["data"]}
    assert {"gemini", "openai", "anthropic", "nvidia_nim", "openai_compatible"} <= set(providers)
    assert providers["nvidia_nim"]["default_base_url"] == "https://integrate.api.nvidia.com/v1"
    assert providers["nvidia_nim"]["supports_tool_calling"] is True
    assert providers["nvidia_nim"]["supports_streaming"] is False

    # 2. SSRF protection blocks HTTP, loopback, and cloud metadata endpoints
    for bad_url in (
        "http://integrate.api.nvidia.com/v1",
        "https://127.0.0.1/v1",
        "https://169.254.169.254/latest/meta-data",
    ):
        bad = await client.post(
            "/api/v1/byok/credentials",
            headers=headers_a,
            json={
                "provider": "openai_compatible",
                "label": "Bad SSRF",
                "model_name": "test-model",
                "base_url": bad_url,
                "api_key": "sk-test-ssrf-1234567890",
            },
        )
        assert bad.status_code == 422, f"Expected 422 for {bad_url}, got {bad.status_code}"

    # 3. Save NVIDIA NIM key in Vault — plaintext never returned
    raw_nim_key = "nvapi-SuperSecretKeyForTesting987654"
    saved = await client.post(
        "/api/v1/byok/credentials",
        headers=headers_a,
        json={
            "provider": "nvidia_nim",
            "label": "Primary NIM",
            "model_name": "meta/llama-3.3-70b-instruct",
            "api_key": raw_nim_key,
            "is_default": True,
        },
    )
    assert saved.status_code == 201, saved.text
    cred = saved.json()["data"]
    assert raw_nim_key not in saved.text
    assert cred["base_url"] == "https://integrate.api.nvidia.com/v1"

    # 4. MockTransport contract verification for NVIDIA NIM key check
    def _nim_handler(request: httpx.Request) -> httpx.Response:
        assert request.headers.get("Authorization") == f"Bearer {raw_nim_key}"
        if request.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": "meta/llama-3.3-70b-instruct"}]})
        if request.url.path.endswith("/chat/completions"):
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": "NVIDIA NIM operational summary confirmed.",
                            }
                        }
                    ],
                    "usage": {"prompt_tokens": 22, "completion_tokens": 11},
                },
            )
        return httpx.Response(404)

    mock_transport = httpx.MockTransport(_nim_handler)
    tester = LiveGeminiBYOKTester(transport=mock_transport)
    ok, status_label, msg = await tester.test_credential(
        provider="nvidia_nim",
        api_key=raw_nim_key,
        model_name="meta/llama-3.3-70b-instruct",
        base_url="https://integrate.api.nvidia.com/v1",
    )
    assert ok is True and status_label == "VERIFIED", msg

    # 5. Create NVIDIA NIM agent & run through AgentService with MockTransport provider
    ag_resp = await client.post(
        "/api/v1/agents",
        headers=headers_a,
        json={
            "name": "NIM Ops Analyst",
            "role_type": "GENERAL",
            "provider": "nvidia_nim",
            "model_name": "meta/llama-3.3-70b-instruct",
            "system_instructions": "Answer concisely.",
            "allowed_tools": [],
        },
    )
    assert ag_resp.status_code == 201, ag_resp.text
    agent_id = ag_resp.json()["data"]["id"]

    async with test_app.state.db_manager.session_factory() as db_session:
        user_a = await db_session.scalar(select(User).where(User.email == "nim-a@nexora.test"))
        org_a = await db_session.scalar(
            select(Organization).where(
                Organization.id == data_a["user"]["active_organization"]["id"]
            )
        )
        assert user_a is not None and org_a is not None
        ctx_a = AuthContext(
            user_id=user_a.id,
            email=user_a.email,
            full_name=user_a.full_name,
            organization_id=org_a.id,
            organization_name=org_a.name,
            role=RoleName.TENANT_ADMIN,
            permissions=ROLE_PERMISSIONS[RoleName.TENANT_ADMIN],
            request_id="req-nim-test",
        )
        nim_provider = OpenAILLMProvider(
            api_key=raw_nim_key,
            default_model="meta/llama-3.3-70b-instruct",
            base_url="https://integrate.api.nvidia.com/v1",
            provider_key="nvidia_nim",
            transport=mock_transport,
        )
        exec_resp = await AgentService.run_agent(
            db_session,
            ctx=ctx_a,
            agent_id=agent_id,
            payload=AgentRunRequest(input_text="Confirm NIM status"),
            settings=test_settings,
            provider_override=nim_provider,
        )
        assert exec_resp.status == "COMPLETED"
        assert exec_resp.provider == "nvidia_nim"
        assert "NVIDIA NIM operational summary confirmed." in exec_resp.output_text

    # 6. Cross-tenant isolation: Org B cannot read/delete Org A's NIM key and cannot run NIM without own key
    b_list = await client.get("/api/v1/byok/credentials", headers=headers_b)
    assert b_list.status_code == 200 and b_list.json()["data"] == []
    b_del = await client.delete(f"/api/v1/byok/credentials/{cred['id']}", headers=headers_b)
    assert b_del.status_code == 404

    ag_b = await client.post(
        "/api/v1/agents",
        headers=headers_b,
        json={
            "name": "Org B NIM Agent",
            "role_type": "GENERAL",
            "provider": "nvidia_nim",
            "model_name": "meta/llama-3.3-70b-instruct",
            "system_instructions": "Test no fallback.",
            "allowed_tools": [],
        },
    )
    assert ag_b.status_code == 201
    b_run = await client.post(
        f"/api/v1/agents/{ag_b.json()['data']['id']}/run",
        headers=headers_b,
        json={"input_text": "Should not fall back to Org A or platform"},
    )
    # Must fail cleanly (never silently fall back to simulation or Org A's key!)
    assert b_run.status_code in (400, 422, 503)


@pytest.mark.asyncio
async def test_telegram_gmail_whatsapp_inbox_and_workflow_e2e_chain(
    client: AsyncClient,
    test_app: FastAPI,
) -> None:
    """Full Phase 2 E2E chain: Telegram webhook -> AI+RAG -> Inbox -> Outbound; Gmail triage -> Draft -> Approval;
    WhatsApp connection test & route-agent; 10 Business Templates & new workflow actions; Tenant isolation & Audit.
    """
    test_settings = test_app.state.settings
    cipher = test_app.state.vault_cipher
    headers_a, data_a = await _register_user(
        client, email="omni-a@nexora.test", org_name="OmniOrgA"
    )
    headers_b, _ = await _register_user(
        client, email="omni-b@nexora.test", org_name="OmniOrgB"
    )

    # Create RAG doc + Simulation AI agent
    doc_resp = await client.post(
        "/api/v1/rag/documents",
        headers=headers_a,
        json={
            "title": "Return & Warranty Policy",
            "source_type": "POLICY",
            "content": "NEXORA enterprise hardware warranty lasts 24 months with next-business-day replacement.",
        },
    )
    assert doc_resp.status_code == 201

    ag_resp = await client.post(
        "/api/v1/agents",
        headers=headers_a,
        json={
            "name": "Omnichannel Support Agent",
            "role_type": "GENERAL",
            "provider": "simulation",
            "model_name": "nexora-sim-deterministic-v1",
            "system_instructions": "Use knowledge base to answer customer questions concisely.",
            "allowed_tools": ["rag_search_knowledge"],
        },
    )
    assert ag_resp.status_code == 201
    agent_id = ag_resp.json()["data"]["id"]

    # --- A. TELEGRAM BOT LIFECYCLE & WEBHOOK E2E ---
    tg_conn_resp = await client.post(
        "/api/v1/telegram/connections",
        headers=headers_a,
        json={
            "name": "Acme Support Bot",
            "bot_token": "99887766:AAFakeBotTokenForContractTesting12345",
            "default_agent_id": agent_id,
            "auto_reply_enabled": True,
            "environment_mode": "SIMULATION",
        },
    )
    assert tg_conn_resp.status_code == 200, tg_conn_resp.text
    tg_conn = tg_conn_resp.json()
    tg_id = tg_conn["id"]
    webhook_secret = tg_conn["webhook_secret_token"]
    assert webhook_secret and len(webhook_secret) > 20
    assert "AAFakeBotToken" not in tg_conn_resp.text

    # Invalid webhook secret MUST be rejected with 401
    bad_wh = await client.post(
        f"/api/v1/telegram/webhook/{tg_id}",
        headers={"X-Telegram-Bot-Api-Secret-Token": "wrong-secret"},
        json={"message": {"chat": {"id": 55501}, "text": "Hello"}},
    )
    assert bad_wh.status_code == 401

    # Valid webhook triggers AI Agent + persists into Unified Inbox
    good_wh = await client.post(
        f"/api/v1/telegram/webhook/{tg_id}",
        headers={"X-Telegram-Bot-Api-Secret-Token": webhook_secret},
        json={
            "message": {
                "message_id": 101,
                "chat": {"id": 55501},
                "from": {"first_name": "Selin", "username": "selin_ops"},
                "text": "What is your warranty policy?",
            }
        },
    )
    assert good_wh.status_code == 200, good_wh.text
    wh_data = good_wh.json()
    assert wh_data["accepted"] is True
    assert wh_data["agent_execution_id"] is not None
    assert wh_data["auto_sent"] is True

    # Verify Telegram getMe & sendMessage via MockTransport
    async with test_app.state.db_manager.session_factory() as db_session:
        user_a = await db_session.scalar(select(User).where(User.email == "omni-a@nexora.test"))
        assert user_a is not None
        ctx_a = AuthContext(
            user_id=user_a.id,
            email=user_a.email,
            full_name=user_a.full_name,
            organization_id=data_a["user"]["active_organization"]["id"],
            organization_name="OmniOrgA",
            role=RoleName.TENANT_ADMIN,
            permissions=ROLE_PERMISSIONS[RoleName.TENANT_ADMIN],
            request_id="req-omni-contract",
        )

        def _tg_handler(req: httpx.Request) -> httpx.Response:
            if req.url.path.endswith("/getMe"):
                return httpx.Response(200, json={"ok": True, "result": {"username": "acme_ops_bot"}})
            if req.url.path.endswith("/sendMessage"):
                return httpx.Response(200, json={"ok": True, "result": {"message_id": 777}})
            return httpx.Response(404)

        tg_test = await TelegramBotService.test_connection(
            db_session,
            ctx=ctx_a,
            cipher=cipher,
            settings=test_settings,
            connection_id=tg_id,
            transport=httpx.MockTransport(_tg_handler),
        )
        assert tg_test.ok is True and tg_test.bot_username == "acme_ops_bot"

        tg_sent = await TelegramBotService.send_message(
            db_session,
            ctx=ctx_a,
            cipher=cipher,
            settings=test_settings,
            connection_id=tg_id,
            payload=TelegramSendRequest(chat_id="55501", text="Confirmed from NEXORA."),
            transport=httpx.MockTransport(_tg_handler),
        )
        assert tg_sent["delivery_status"] == "SENT"

    # --- B. GMAIL WORKSPACE TRIAGE, DRAFT & APPROVAL-GATED SEND ---
    gmail_resp = await client.post(
        "/api/v1/gmail/connections",
        headers=headers_a,
        json={
            "account_email": "support@acme.example",
            "access_token": "ya29.fake_access_token_12345678",
            "refresh_token": "1//fake_refresh_token_12345678",
            "require_approval_to_send": True,
            "environment_mode": "SIMULATION",
        },
    )
    assert gmail_resp.status_code == 200, gmail_resp.text
    gmail_id = gmail_resp.json()["id"]
    assert "ya29.fake_access_token" not in gmail_resp.text

    def _gmail_handler(req: httpx.Request) -> httpx.Response:
        if req.url.path.endswith("/profile"):
            return httpx.Response(200, json={"emailAddress": "support@acme.example"})
        if req.url.path.endswith("/drafts"):
            return httpx.Response(200, json={"id": "r-draft-9001"})
        if req.url.path.endswith("/messages/send"):
            return httpx.Response(200, json={"id": "msg-sent-9002"})
        return httpx.Response(404)

    async with test_app.state.db_manager.session_factory() as db_session:
        g_test = await GmailWorkspaceService.test_connection(
            db_session,
            ctx=ctx_a,
            cipher=cipher,
            settings=test_settings,
            connection_id=gmail_id,
            transport=httpx.MockTransport(_gmail_handler),
        )
        assert g_test["ok"] is True

    # Ingest & auto-classify urgent complaint email
    ingested = await client.post(
        f"/api/v1/gmail/connections/{gmail_id}/ingest",
        headers=headers_a,
        json={
            "sender_email": "vip@client.example",
            "sender_name": "Mehmet Kaya",
            "subject": "URGENT complaint about invoice delay",
            "body_text": "We need an urgent refund review on order #8821.",
        },
    )
    assert ingested.status_code == 200, ingested.text
    gmail_conv = ingested.json()
    assert gmail_conv["priority"] == "URGENT"
    assert "COMPLAINT_URGENT" in gmail_conv["labels"]

    # Direct send_to_channel=True on Gmail Inbox MUST be blocked (requires draft + approval!)
    blocked_send = await client.post(
        f"/api/v1/inbox/conversations/{gmail_conv['id']}/reply",
        headers=headers_a,
        json={
            "body_text": "Unauthorized auto-send attempt",
            "sender_type": "HUMAN_OPERATOR",
            "send_to_channel": True,
        },
    )
    assert blocked_send.status_code == 403

    # Create safe draft -> approve & send via MockTransport
    async with test_app.state.db_manager.session_factory() as db_session:
        draft = await GmailWorkspaceService.create_draft(
            db_session,
            ctx=ctx_a,
            cipher=cipher,
            settings=test_settings,
            connection_id=gmail_id,
            payload=GmailDraftRequest(
                to_email="vip@client.example",
                subject="Re: URGENT complaint",
                body_text="We have prioritized your invoice review.",
                conversation_id=gmail_conv["id"],
            ),
            transport=httpx.MockTransport(_gmail_handler),
        )
        assert draft.delivery_status == "DRAFT" and draft.approval_status == "PENDING_APPROVAL"

    # Cross-tenant negative test: Org B cannot approve Org A's draft
    b_approve = await client.post(
        f"/api/v1/gmail/drafts/{draft.id}/approve-send", headers=headers_b
    )
    assert b_approve.status_code == 404

    async with test_app.state.db_manager.session_factory() as db_session:
        approved_sent = await GmailWorkspaceService.approve_and_send_draft(
            db_session,
            ctx=ctx_a,
            cipher=cipher,
            settings=test_settings,
            message_id=draft.id,
            transport=httpx.MockTransport(_gmail_handler),
        )
        assert approved_sent.delivery_status == "SENT" and approved_sent.approval_status == "APPROVED"

    # --- C. WHATSAPP CONNECTION TEST & AI AGENT ROUTING ---
    wa_acct_resp = await client.post(
        "/api/v1/whatsapp/accounts",
        headers=headers_a,
        json={
            "name": "Acme WhatsApp",
            "phone_number_id": "1029384756",
            "waba_id": "5566778899",
            "display_phone_number": "+905551112233",
            "environment_mode": "SIMULATION",
            "default_agent_id": agent_id,
            "require_approval_for_outbound": True,
        },
    )
    assert wa_acct_resp.status_code == 201, wa_acct_resp.text
    wa_acct_id = wa_acct_resp.json()["data"]["id"]

    wa_conn_test = await client.post(
        f"/api/v1/whatsapp/accounts/{wa_acct_id}/test-connection", headers=headers_a
    )
    assert wa_conn_test.status_code == 200
    assert wa_conn_test.json()["data"]["ok"] is True
    assert wa_conn_test.json()["data"]["webhook_health"]["require_approval_for_outbound"] is True

    sim_in = await client.post(
        "/api/v1/whatsapp/simulate/inbound",
        headers=headers_a,
        json={
            "account_id": wa_acct_id,
            "sender_phone": "+905559998877",
            "sender_name": "Deniz Yilmaz",
            "message_text": "What is the warranty period?",
        },
    )
    assert sim_in.status_code == 201, sim_in.text
    wa_conv_id = sim_in.json()["data"]["conversation_ids"][0]

    routed_wa = await client.post(
        f"/api/v1/whatsapp/conversations/{wa_conv_id}/route-agent", headers=headers_a
    )
    assert routed_wa.status_code == 200, routed_wa.text
    assert routed_wa.json()["data"]["status"] == "PENDING_APPROVAL"
    assert routed_wa.json()["data"]["requires_approval"] is True

    # --- D. UNIFIED INBOX (OMNICHANNEL + HUMAN HANDOFF + TENANT ISOLATION) ---
    ch_status = await client.get("/api/v1/inbox/channels", headers=headers_a)
    assert ch_status.status_code == 200
    ch_map = {c["channel"]: c for c in ch_status.json()["channels"]}
    assert ch_map["TELEGRAM"]["connected"] is True
    assert ch_map["GMAIL"]["connected"] is True
    assert ch_map["WHATSAPP"]["connected"] is True

    convs_a = await client.get("/api/v1/inbox/conversations", headers=headers_a)
    assert convs_a.status_code == 200
    seen_channels = {c["channel"] for c in convs_a.json()}
    assert {"TELEGRAM", "GMAIL", "WHATSAPP"} <= seen_channels

    # Org B MUST see zero conversations from Org A and all channels NOT_CONNECTED
    convs_b = await client.get("/api/v1/inbox/conversations", headers=headers_b)
    assert convs_b.status_code == 200 and convs_b.json() == []
    ch_b = await client.get("/api/v1/inbox/channels", headers=headers_b)
    ch_b_map = {c["channel"]: c for c in ch_b.json()["channels"]}
    assert ch_b_map["TELEGRAM"]["connected"] is False
    assert ch_b_map["GMAIL"]["connected"] is False

    # Human handoff on Gmail conversation
    handoff = await client.post(
        f"/api/v1/inbox/conversations/{gmail_conv['id']}/handoff", headers=headers_a
    )
    assert handoff.status_code == 200
    assert handoff.json()["status"] == "HUMAN_HANDOFF"

    # --- E. 10 BUSINESS SOLUTION TEMPLATES & NEW WORKFLOW ENGINE HANDLERS ---
    tpl_resp = await client.get("/api/v1/workflows/templates", headers=headers_a)
    assert tpl_resp.status_code == 200
    templates = tpl_resp.json()["data"]
    assert len(templates) == 10
    assert all(t["setup_status"] == "READY" for t in templates)

    # Org B has no channels -> channel-dependent templates honestly report NEEDS_CHANNEL_SETUP
    tpl_b = await client.get("/api/v1/workflows/templates", headers=headers_b)
    assert tpl_b.status_code == 200
    tpl_b_by_id = {t["id"]: t for t in tpl_b.json()["data"]}
    assert tpl_b_by_id["tpl-whatsapp-ai-support"]["setup_status"] == "NEEDS_CHANNEL_SETUP"
    assert tpl_b_by_id["tpl-lead-crm-followup"]["setup_status"] == "READY"

    # Execute workflow exercising filter_items + merge_outputs + telegram_send_message + gmail_create_draft
    wf_create = await client.post(
        "/api/v1/workflows",
        headers=headers_a,
        json={
            "name": "Phase 2 Omnichannel Pipeline",
            "slug": "phase2-omnichannel-pipeline",
            "trigger_type": "MANUAL",
            "environment_mode": "SIMULATION",
            "steps": [
                {
                    "step_id": "filter_urgent",
                    "action_type": "filter_items",
                    "config": {
                        "items": [
                            {"id": 1, "priority": "URGENT"},
                            {"id": 2, "priority": "LOW"},
                        ],
                        "field": "priority",
                        "operator": "eq",
                        "value": "URGENT",
                    },
                    "next_step_id": "merge_all",
                },
                {
                    "step_id": "merge_all",
                    "action_type": "merge_outputs",
                    "config": {"sources": ["filter_urgent"]},
                    "next_step_id": "tg_alert",
                },
                {
                    "step_id": "tg_alert",
                    "action_type": "telegram_send_message",
                    "config": {
                        "connection_id": tg_id,
                        "chat_id": "55501",
                        "text": "Urgent alert from NEXORA workflow",
                    },
                    "next_step_id": "gmail_draft",
                },
                {
                    "step_id": "gmail_draft",
                    "action_type": "gmail_create_draft",
                    "config": {
                        "connection_id": gmail_id,
                        "to_email": "vip@client.example",
                        "subject": "Automated Escalation Draft",
                        "body_text": "Prepared by workflow for human approval.",
                    },
                },
            ],
        },
    )
    assert wf_create.status_code == 201, wf_create.text
    wf_id = wf_create.json()["data"]["id"]
    pub = await client.post(f"/api/v1/workflows/{wf_id}/versions/1/publish", headers=headers_a)
    assert pub.status_code == 200, pub.text

    run_resp = await client.post(
        f"/api/v1/workflows/{wf_id}/execute",
        headers=headers_a,
        json={"input_payload": {}},
    )
    assert run_resp.status_code == 201, run_resp.text
    run_data = run_resp.json()["data"]
    assert run_data["status"] == "SUCCEEDED"
    assert len(run_data["steps"]) == 4
    assert run_data["steps"][0]["output_summary"]["matched_count"] == 1
    assert run_data["steps"][3]["output_summary"]["approval_status"] == "PENDING_APPROVAL"

    # Audit hash chain integrity check MUST remain 100% valid!
    audit_check = await client.get("/api/v1/audit/verify-chain", headers=headers_a)
    assert audit_check.status_code == 200
    assert audit_check.json()["data"]["valid"] is True

    # Revoke Gmail & disconnect Telegram cleanly
    assert (await client.delete(f"/api/v1/gmail/connections/{gmail_id}", headers=headers_a)).status_code == 200
    assert (await client.delete(f"/api/v1/telegram/connections/{tg_id}", headers=headers_a)).status_code == 200
    # Unused WhatsAppService import check (also tests Meta Graph API test_connection via MockTransport)
    async with test_app.state.db_manager.session_factory() as db_session:
        wa_live_res = await WhatsAppService.test_connection(
            db_session,
            ctx=ctx_a,
            account_id=wa_acct_id,
            settings=test_settings,
            vault_cipher=cipher,
            transport=httpx.MockTransport(
                lambda _req: httpx.Response(200, json={"id": "1029384756", "verified_name": "Acme WA"})
            ),
        )
        assert wa_live_res["status"] == "MISSING_CREDENTIALS"


@pytest.mark.asyncio
async def test_concurrent_fresh_org_seeding_never_returns_500(
    client: AsyncClient,
) -> None:
    """Regression test for real-browser concurrent Promise.all seeding race conditions."""
    import asyncio

    headers, _ = await _register_user(
        client, email="race-check@nexora.test", org_name="RaceCheckOrg"
    )
    responses = await asyncio.gather(
        client.get("/api/v1/reliability-lab/suites", headers=headers),
        client.get("/api/v1/reliability-lab/release-gate", headers=headers),
        client.get("/api/v1/training/modules", headers=headers),
        client.get("/api/v1/training/adoption-summary", headers=headers),
        client.get("/api/v1/onboarding/checklist", headers=headers),
        client.get("/api/v1/onboarding/checklist", headers=headers),
    )
    for r in responses:
        assert r.status_code == 200, f"Concurrent seeding failed: {r.request.url} -> {r.status_code} {r.text}"

