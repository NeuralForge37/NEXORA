"""Alembic upgrade/downgrade round-trip migration test on an isolated temp SQLite DB."""

from __future__ import annotations

import os
import pathlib
import subprocess
import sys

import pytest
from sqlalchemy import create_engine, inspect


@pytest.mark.simulation
def test_alembic_upgrade_downgrade_roundtrip(tmp_path: pathlib.Path) -> None:
    backend_dir = pathlib.Path(__file__).resolve().parents[1]
    db_file = tmp_path / "alembic_roundtrip.db"
    async_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    sync_url = f"sqlite:///{db_file.as_posix()}"

    env = os.environ.copy()
    env["DATABASE_URL"] = async_url
    alembic_exe = pathlib.Path(sys.executable).with_name("alembic.exe")
    cmd_prefix = [str(alembic_exe)] if alembic_exe.exists() else [sys.executable, "-m", "alembic"]

    up = subprocess.run(
        [*cmd_prefix, "upgrade", "head"],
        cwd=str(backend_dir),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert up.returncode == 0, up.stderr + up.stdout

    sync_engine = create_engine(sync_url)
    tables = set(inspect(sync_engine).get_table_names())
    sync_engine.dispose()
    expected = {
        "organizations",
        "users",
        "organization_memberships",
        "refresh_tokens",
        "password_reset_tokens",
        "workspaces",
        "workspace_members",
        "workspace_activities",
        "vault_secrets",
        "vault_secret_values",
        "secret_access_logs",
        "audit_logs",
        "crm_companies",
        "crm_contacts",
        "crm_leads",
        "crm_opportunities",
        "crm_activities",
        "ops_workflows",
        "ops_projects",
        "ops_tasks",
        "ops_task_comments",
        "ops_task_activities",
        "ops_notification_events",
        "data_import_jobs",
        "data_export_jobs",
        "prompt_templates",
        "prompt_versions",
        "rag_documents",
        "rag_document_chunks",
        "rag_query_logs",
        "ai_agents",
        "agent_executions",
        "agent_execution_steps",
        "multi_agent_runs",
        "eval_datasets",
        "eval_cases",
        "eval_runs",
        "eval_case_results",
        "mcp_servers",
        "mcp_discovered_tools",
        "mcp_approval_requests",
        "mcp_executions",
        "mcp_exposure_policies",
        "automation_workflows",
        "automation_workflow_versions",
        "automation_workflow_runs",
        "automation_workflow_step_runs",
        "automation_workflow_approvals",
        "api_connectors",
        "webhook_endpoints",
        "webhook_deliveries",
        "idempotency_records",
        "automation_provider_connections",
        "notifications",
        "notification_deliveries",
        "notification_preferences",
        "whatsapp_accounts",
        "whatsapp_templates",
        "whatsapp_consents",
        "whatsapp_conversations",
        "whatsapp_messages",
        "voice_sessions",
        "voice_transcript_segments",
        "unified_approval_requests",
        "unified_approval_events",
        "security_test_runs",
        "security_test_results",
        "reliability_suites",
        "reliability_runs",
        "reliability_case_results",
        "reliability_reports",
        "reliability_error_events",
        "dead_letter_jobs",
        "circuit_breaker_states",
        "reliability_lab_model_pricing",
        "feature_flags",
        "onboarding_checklists",
        "training_modules",
        "adoption_progress",
        "oauth_login_states",
        "ai_provider_credentials",
        "beta_capacity_config",
        "beta_usage_counters",
        "support_reports",
        "agent_memory_sessions",
        "agent_memory_messages",
        "alembic_version",
    }
    assert expected.issubset(tables)

    down = subprocess.run(
        [*cmd_prefix, "downgrade", "base"],
        cwd=str(backend_dir),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert down.returncode == 0, down.stderr + down.stdout

    re_up = subprocess.run(
        [*cmd_prefix, "upgrade", "head"],
        cwd=str(backend_dir),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert re_up.returncode == 0, re_up.stderr + re_up.stdout
