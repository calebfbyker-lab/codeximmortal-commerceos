"""Smoke tests for the Postgres-backed store.

These run in CI against the postgres:16 service container after `alembic
upgrade head`. Locally they skip unless COMMERCEOS_DB points at a Postgres
DSN — migration and seeding must be done by Alembic first.
"""
import os

import pytest

DB = os.getenv("COMMERCEOS_DB", "")
requires_pg = pytest.mark.skipif(
    not DB.startswith(("postgres://", "postgresql://")),
    reason="requires COMMERCEOS_DB pointing at a Postgres DSN",
)

pytestmark = pytest.mark.asyncio


@requires_pg
async def test_migration_seeded_defaults():
    from commerceos_admin.postgres_store import PostgresStore

    store = PostgresStore(DB)
    conf = await store.config()
    assert conf["policy"]["version"] == 1
    assert conf["policy"]["automation_enabled"] is False
    assert conf["frozen"] is False
    assert await store.integrity() is True


@requires_pg
async def test_propose_is_idempotent():
    from commerceos_admin.policy import Action
    from commerceos_admin.postgres_store import PostgresStore

    store = PostgresStore(DB)
    key = "ci-smoke-idem-0001"
    action = Action(kind="vendor_payment", amount_minor=100, recipient="unlisted", asset="USDC", chain_id=84532)
    first = await store.propose("owner", key, action, balance_minor=10_000_000, spent_minor=0)
    assert first["status"] in {"pending", "denied", "simulation_only"}
    replay = await store.propose("owner", key, action, balance_minor=10_000_000, spent_minor=0)
    assert replay["id"] == first["id"]
    with pytest.raises(ValueError, match="idempotency"):
        conflicting = Action(kind="vendor_payment", amount_minor=999, recipient="unlisted", asset="USDC", chain_id=84532)
        await store.propose("owner", key, conflicting, balance_minor=10_000_000, spent_minor=0)
