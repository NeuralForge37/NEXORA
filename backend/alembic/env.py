"""Async Alembic environment supporting SQLite dev fallback and PostgreSQL."""

from __future__ import annotations

import asyncio
import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from app.core.config import get_settings
from app.core.database import (
    Base,
    _ensure_sqlite_parent_dir,
    ensure_alembic_version_column_width,
)
from app.modules.agents import models as _agent_models  # noqa: F401
from app.modules.approvals import models as _approval_models  # noqa: F401
from app.modules.audit import models as _audit_models  # noqa: F401
from app.modules.auth import models as _auth_models  # noqa: F401
from app.modules.beta_controls import models as _beta_controls_models  # noqa: F401
from app.modules.byok import models as _byok_models  # noqa: F401
from app.modules.channels import models as _channels_models  # noqa: F401
from app.modules.crm import models as _crm_models  # noqa: F401
from app.modules.data_management import models as _data_models  # noqa: F401
from app.modules.docs_onboarding import models as _docs_onboarding_models  # noqa: F401
from app.modules.evaluations import models as _eval_models  # noqa: F401
from app.modules.integrations import models as _integrations_models  # noqa: F401
from app.modules.marketplace import models as _marketplace_models  # noqa: F401
from app.modules.mcp_gateway import models as _mcp_models  # noqa: F401
from app.modules.notifications import models as _notification_models  # noqa: F401
from app.modules.observability import pricing as _observability_pricing  # noqa: F401
from app.modules.operations import models as _ops_models  # noqa: F401
from app.modules.prompts import models as _prompt_models  # noqa: F401
from app.modules.rag import models as _rag_models  # noqa: F401
from app.modules.reliability import models as _reliability_models  # noqa: F401
from app.modules.reliability_lab import models as _reliability_lab_models  # noqa: F401
from app.modules.security_testing import models as _security_testing_models  # noqa: F401
from app.modules.support import models as _support_models  # noqa: F401
from app.modules.system import models as _system_models  # noqa: F401
from app.modules.training import models as _training_models  # noqa: F401
from app.modules.vault import models as _vault_models  # noqa: F401
from app.modules.voice import models as _voice_models  # noqa: F401
from app.modules.whatsapp import models as _whatsapp_models  # noqa: F401
from app.modules.workflows import models as _workflow_models  # noqa: F401
from app.modules.workspaces import models as _workspace_models  # noqa: F401

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _resolve_database_url() -> str:
    override = os.environ.get("DATABASE_URL") or config.get_main_option("sqlalchemy.url")
    if os.environ.get("DATABASE_URL"):
        return os.environ["DATABASE_URL"]
    try:
        return get_settings().database_url
    except Exception:
        return override


def run_migrations_offline() -> None:
    url = _resolve_database_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=url.startswith("sqlite"),
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    is_sqlite = connection.dialect.name == "sqlite"
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        render_as_batch=is_sqlite,
        compare_type=True,
    )

    with context.begin_transaction():
        ensure_alembic_version_column_width(connection)
        context.run_migrations()


async def run_async_migrations() -> None:
    url = _resolve_database_url()
    _ensure_sqlite_parent_dir(url)
    section = config.get_section(config.config_ini_section, {})
    section["sqlalchemy.url"] = url

    connectable = async_engine_from_config(
        section,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
