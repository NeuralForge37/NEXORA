"""Async SQLAlchemy 2.x database engine, session management, and SQLite/PostgreSQL helpers."""

from __future__ import annotations

import pathlib
import re
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from sqlalchemy import (
    Column,
    DateTime,
    MetaData,
    PrimaryKeyConstraint,
    String,
    Table,
    event,
    text,
)
from sqlalchemy.engine import Connection
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.pool import StaticPool

NAMING_CONVENTION: dict[str, str] = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Shared declarative base for all NEXORA SQLAlchemy models."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def utcnow() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(UTC)


def new_uuid() -> str:
    """Return canonical lowercase UUID4 string."""
    return str(uuid4())


class UUIDPrimaryKeyMixin:
    """Reusable UUID primary key mixin compatible with both SQLite and PostgreSQL."""

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)


class TimestampMixin:
    """UTC created_at / updated_at columns."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


def _ensure_sqlite_parent_dir(database_url: str) -> None:
    if not database_url.startswith("sqlite"):
        return
    if ":memory:" in database_url:
        return
    prefix = "sqlite+aiosqlite:///"
    if database_url.startswith(prefix):
        raw_path = database_url[len(prefix) :]
        if raw_path and not raw_path.startswith(":"):
            pathlib.Path(raw_path).parent.mkdir(parents=True, exist_ok=True)


ALEMBIC_VERSION_NUM_LENGTH = 128
_SAFE_SQL_IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def ensure_alembic_version_column_width(
    connection: Connection,
    *,
    version_table: str = "alembic_version",
    version_table_schema: str | None = None,
    min_length: int = ALEMBIC_VERSION_NUM_LENGTH,
) -> bool:
    """Idempotently ensure PostgreSQL alembic_version.version_num fits long revision IDs.

    Returns True when the table was created or the column width was widened, False otherwise.
    On SQLite and other dialects that do not enforce VARCHAR(32) truncation, this is a no-op.
    """
    if connection.dialect.name != "postgresql":
        return False
    if not _SAFE_SQL_IDENTIFIER_RE.match(version_table):
        raise ValueError(f"Unsafe Alembic version table name: {version_table!r}")
    if version_table_schema is not None and not _SAFE_SQL_IDENTIFIER_RE.match(version_table_schema):
        raise ValueError(f"Unsafe Alembic version schema name: {version_table_schema!r}")
    if not isinstance(min_length, int) or min_length < 32 or min_length > 512:
        raise ValueError(f"Invalid Alembic version_num min_length: {min_length!r}")

    existing_width = connection.execute(
        text(
            "SELECT character_maximum_length "
            "FROM information_schema.columns "
            "WHERE table_schema = COALESCE(:schema_name, current_schema()) "
            "AND table_name = :table_name "
            "AND column_name = 'version_num'"
        ),
        {"schema_name": version_table_schema, "table_name": version_table},
    ).scalar_one_or_none()

    if existing_width is None:
        # Either the table does not exist yet (fresh DB) or version_num is unbounded TEXT.
        # Check table existence via information_schema so we do not fail if column is TEXT.
        table_exists = connection.execute(
            text(
                "SELECT 1 "
                "FROM information_schema.tables "
                "WHERE table_schema = COALESCE(:schema_name, current_schema()) "
                "AND table_name = :table_name"
            ),
            {"schema_name": version_table_schema, "table_name": version_table},
        ).scalar_one_or_none()
        if table_exists is None:
            version_tbl = Table(
                version_table,
                MetaData(),
                Column("version_num", String(min_length), nullable=False),
                PrimaryKeyConstraint("version_num", name=f"{version_table}_pkc"),
                schema=version_table_schema,
            )
            version_tbl.create(bind=connection, checkfirst=True)
            return True
        return False

    if int(existing_width) >= min_length:
        return False

    preparer = connection.dialect.identifier_preparer
    quoted_table = preparer.quote(version_table)
    if version_table_schema is not None:
        quoted_table = preparer.quote(version_table_schema) + "." + quoted_table

    ddl = (
        "ALTER TABLE "
        + quoted_table
        + " ALTER COLUMN version_num TYPE VARCHAR("
        + str(min_length)
        + ")"
    )
    connection.execute(text(ddl))
    return True


class DatabaseManager:
    """Owns the async engine and session factory for a FastAPI app instance."""

    def __init__(self, database_url: str) -> None:
        _ensure_sqlite_parent_dir(database_url)
        self.database_url = database_url
        self.is_sqlite = database_url.startswith("sqlite")
        engine_kwargs: dict[str, Any] = {"future": True}
        if self.is_sqlite:
            engine_kwargs["connect_args"] = {"check_same_thread": False, "timeout": 30}
            if ":memory:" in database_url:
                engine_kwargs["poolclass"] = StaticPool
        else:
            engine_kwargs["pool_pre_ping"] = True

        self.engine: AsyncEngine = create_async_engine(database_url, **engine_kwargs)

        if self.is_sqlite:

            @event.listens_for(self.engine.sync_engine, "connect")
            def _set_sqlite_pragmas(dbapi_connection: Any, _connection_record: Any) -> None:
                dbapi_connection.isolation_level = None
                cursor = dbapi_connection.cursor()
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.execute("PRAGMA busy_timeout=15000")
                if ":memory:" not in database_url:
                    cursor.execute("PRAGMA journal_mode=WAL")
                cursor.close()

            @event.listens_for(self.engine.sync_engine, "begin")
            def _sqlite_begin_immediate(conn: Any) -> None:
                conn.exec_driver_sql("BEGIN IMMEDIATE")

        self.session_factory = async_sessionmaker(
            bind=self.engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )

    async def dispose(self) -> None:
        await self.engine.dispose()

    async def check_connectivity(self) -> bool:
        try:
            async with self.engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
            return True
        except (SQLAlchemyError, OSError):
            return False


async def get_db_session(request_db_manager: DatabaseManager) -> AsyncIterator[AsyncSession]:
    """Yield an async session with rollback on unhandled error."""
    async with request_db_manager.session_factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
