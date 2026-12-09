"""Tests for Alembic version_num column width widening and migration chain compatibility."""

from __future__ import annotations

import os
import pathlib
import subprocess
import sys
from typing import Any

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy.dialects import postgresql

from app.core.database import (
    ALEMBIC_VERSION_NUM_LENGTH,
    ensure_alembic_version_column_width,
)

BACKEND_DIR = pathlib.Path(__file__).resolve().parents[1]


class _ScalarResult:
    def __init__(self, value: Any) -> None:
        self._value = value

    def scalar_one_or_none(self) -> Any:
        return self._value


class _FakePostgresConnection:
    """Minimal SQLAlchemy-compatible Connection stub recording PostgreSQL DDL statements."""

    def __init__(self, *, existing_width: int | None, table_exists: bool) -> None:
        self.dialect = postgresql.dialect()
        self._existing_width = existing_width
        self._table_exists = table_exists
        self.executed_sql: list[str] = []

    def execute(self, statement: Any, params: dict[str, Any] | None = None) -> _ScalarResult:
        sql = str(statement)
        self.executed_sql.append(sql)
        if "FROM information_schema.columns" in sql:
            return _ScalarResult(self._existing_width)
        if "FROM information_schema.tables" in sql:
            return _ScalarResult(1 if self._table_exists else None)
        return _ScalarResult(None)

    def _run_ddl_visitor(self, visitorcallable: Any, element: Any, **kwargs: Any) -> None:
        self.executed_sql.append(
            f"CREATE TABLE {element.fullname} (version_num VARCHAR({element.c.version_num.type.length}))"
        )


class _FakeSqliteConnection:
    def __init__(self) -> None:
        self.dialect = type("_D", (), {"name": "sqlite"})()
        self.executed_sql: list[str] = []

    def execute(self, statement: Any, params: dict[str, Any] | None = None) -> _ScalarResult:
        self.executed_sql.append(str(statement))
        return _ScalarResult(None)


@pytest.mark.simulation
def test_all_alembic_revision_ids_fit_within_configured_version_num_length() -> None:
    """Every revision ID in the chain (including >32-char 0007 and 0008) fits within 128 chars."""
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    script = ScriptDirectory.from_config(cfg)

    revisions = list(script.walk_revisions())
    assert len(revisions) >= 13

    rev_ids = [r.revision for r in revisions]
    assert "0006_stage7_communication_hub" in rev_ids
    assert "0007_stage8_approvals_security_reliability" in rev_ids
    assert "0008_stage9_reliability_observability_rl2" in rev_ids
    assert "0013_password_reset_tokens" in rev_ids

    over_32 = [r for r in rev_ids if len(r) > 32]
    assert sorted(over_32) == [
        "0007_stage8_approvals_security_reliability",
        "0008_stage9_reliability_observability_rl2",
    ]
    for rev in rev_ids:
        assert len(rev) <= ALEMBIC_VERSION_NUM_LENGTH


@pytest.mark.simulation
def test_postgres_version_table_width_widening_fresh_legacy_and_idempotent() -> None:
    """Verify PostgreSQL helper on fresh DB, legacy VARCHAR(32) DB, already-widened DB, and SQLite."""
    # 1. Fresh empty PostgreSQL database -> creates alembic_version with VARCHAR(128)
    fresh_conn = _FakePostgresConnection(existing_width=None, table_exists=False)
    changed_fresh = ensure_alembic_version_column_width(fresh_conn)  # type: ignore[arg-type]
    assert changed_fresh is True
    assert any("CREATE TABLE alembic_version (version_num VARCHAR(128))" in s for s in fresh_conn.executed_sql)

    # 2. Existing PostgreSQL database at 0006 with legacy VARCHAR(32) -> alters column to VARCHAR(128)
    legacy_conn = _FakePostgresConnection(existing_width=32, table_exists=True)
    changed_legacy = ensure_alembic_version_column_width(legacy_conn)  # type: ignore[arg-type]
    assert changed_legacy is True
    assert any(
        "ALTER TABLE alembic_version ALTER COLUMN version_num TYPE VARCHAR(128)" in s
        for s in legacy_conn.executed_sql
    )

    # 3. Already-widened PostgreSQL database (VARCHAR(128)) -> idempotent no-op
    widened_conn = _FakePostgresConnection(existing_width=128, table_exists=True)
    changed_widened = ensure_alembic_version_column_width(widened_conn)  # type: ignore[arg-type]
    assert changed_widened is False
    assert not any("ALTER TABLE" in s for s in widened_conn.executed_sql)

    # 4. SQLite dialect -> safe no-op preserving dev fallback behavior
    sqlite_conn = _FakeSqliteConnection()
    changed_sqlite = ensure_alembic_version_column_width(sqlite_conn)  # type: ignore[arg-type]
    assert changed_sqlite is False
    assert sqlite_conn.executed_sql == []

    # 5. Unsafe identifier rejected
    with pytest.raises(ValueError, match="Unsafe Alembic version table name"):
        ensure_alembic_version_column_width(
            legacy_conn,  # type: ignore[arg-type]
            version_table="alembic_version; DROP TABLE users",
        )


@pytest.mark.simulation
def test_sqlite_alembic_stepwise_upgrade_0006_to_0007_to_head_and_idempotent(
    tmp_path: pathlib.Path,
) -> None:
    """Verify full Alembic upgrade chain, 0006 -> 0007 continuation, idempotency, current & history."""
    db_file = tmp_path / "alembic_chain_verify.db"
    env = os.environ.copy()
    env["DATABASE_URL"] = f"sqlite+aiosqlite:///{db_file.as_posix()}"

    def _run_alembic(*args: str) -> str:
        proc = subprocess.run(
            [sys.executable, "-m", "alembic", *args],
            cwd=str(BACKEND_DIR),
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
        return proc.stdout + proc.stderr

    # Upgrade to 0006 first, then continue to 0007 (>32 chars), then to head (0013)
    _run_alembic("upgrade", "0006_stage7_communication_hub")
    out_0006 = _run_alembic("current")
    assert "0006_stage7_communication_hub" in out_0006

    _run_alembic("upgrade", "0007_stage8_approvals_security_reliability")
    out_0007 = _run_alembic("current")
    assert "0007_stage8_approvals_security_reliability" in out_0007

    _run_alembic("upgrade", "head")
    out_head = _run_alembic("current")
    assert "0013_password_reset_tokens" in out_head

    # Re-run at head (must be idempotent)
    _run_alembic("upgrade", "head")
    out_head_again = _run_alembic("current")
    assert "0013_password_reset_tokens" in out_head_again

    # History intact from 0001 to 0013
    hist = _run_alembic("history")
    assert "0001_stage2_foundation" in hist
    assert "0007_stage8_approvals_security_reliability" in hist
    assert "0013_password_reset_tokens" in hist
