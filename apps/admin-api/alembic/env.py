"""Alembic environment — async (asyncpg) online mode + offline SQL mode.

The URL is always taken from COMMERCEOS_DB so a single DSN drives both the
app and its migrations. Plain postgres:// URLs are normalized to asyncpg.
"""
import asyncio
import os
import sys
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from sqlalchemy import pool
from sqlalchemy.ext.asyncio import create_async_engine

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)
    sys.path.insert(0, str(Path(config.config_file_name).parent / "src"))

from commerceos_admin.models import Base

target_metadata = Base.metadata

DEFAULT_DSN = "postgresql+asyncpg://postgres:postgres@localhost:5432/commerceos"


def get_url() -> str:
    raw = os.getenv("COMMERCEOS_DB", DEFAULT_DSN)
    if raw.startswith("postgres://"):
        raw = "postgresql+asyncpg://" + raw[len("postgres://") :]
    elif raw.startswith("postgresql://"):
        raw = "postgresql+asyncpg://" + raw[len("postgresql://") :]
    return raw


def run_migrations_offline() -> None:
    context.configure(
        url=get_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    connectable = create_async_engine(get_url(), poolclass=pool.NullPool)
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
