import asyncio
import os
import pytest

asyncpg = pytest.importorskip('asyncpg')

DSN = os.environ.get('REVENUE_PG_DSN')
pytestmark = pytest.mark.skipif(not DSN, reason='REVENUE_PG_DSN not set')

from revenue_rails.migrations.apply import apply as apply_migrations


def test_migrations_apply_and_are_idempotent():
    async def body():
        await apply_migrations(DSN)
        conn = await asyncpg.connect(DSN)
        try:
            rows = await conn.fetch("SELECT name FROM schema_migrations ORDER BY name")
        finally:
            await conn.close()
        return rows
    rows = asyncio.run(body())
    assert [r['name'] for r in rows] == ['001_init.sql', '002_offers_quotes.sql']
    asyncio.run(apply_migrations(DSN))


def test_expected_objects_exist():
    async def body():
        conn = await asyncpg.connect(DSN)
        try:
            tables = {r['tablename'] for r in await conn.fetch(
                "SELECT tablename FROM pg_tables WHERE schemaname='public'")}
            views = {r['viewname'] for r in await conn.fetch(
                "SELECT viewname FROM pg_views WHERE schemaname='public'")}
            funcs = {r['proname'] for r in await conn.fetch(
                "SELECT proname FROM pg_proc p JOIN pg_namespace n ON p.pronamespace=n.oid "
                "WHERE n.nspname='public'")}
            triggers = {r['tgname'] for r in await conn.fetch(
                "SELECT tgname FROM pg_trigger WHERE NOT tgisinternal")}
        finally:
            await conn.close()
        return tables, views, funcs, triggers
    tables, views, funcs, triggers = asyncio.run(body())
    expected_tables = {'accounts', 'assets', 'offers', 'orders', 'deposit_addresses',
                       'payments', 'ledger_tx', 'ledger_entries', 'webhook_events',
                       'watcher_checkpoints', 'quotes', 'offer_price_history', 'schema_migrations'}
    assert expected_tables <= tables, f'missing tables: {expected_tables - tables}'
    assert 'balances' in views
    assert 'record_offer_price_change' in funcs
    assert 'offer_price_audit' in triggers


def test_price_history_trigger_records_actor():
    async def body():
        conn = await asyncpg.connect(DSN)
        try:
            await conn.execute("SET app.actor = 'integration-tester'")
            await conn.execute("DELETE FROM offers WHERE id='it-price-test'")
            await conn.execute(
                "INSERT INTO offers(id,name,asset,chain_id,amount_base) "
                "VALUES('it-price-test','IT','USD',0,1000)")
            await conn.execute("UPDATE offers SET amount_base=2000 WHERE id='it-price-test'")
            hist = await conn.fetch(
                "SELECT amount_base, changed_by FROM offer_price_history "
                "WHERE offer_id='it-price-test' ORDER BY id")
            await conn.execute("DELETE FROM offers WHERE id='it-price-test'")
        finally:
            await conn.close()
        return hist
    hist = asyncio.run(body())
    assert [(h['amount_base'], h['changed_by']) for h in hist] == \
        [(1000, 'integration-tester'), (2000, 'integration-tester')]


def test_orders_offer_fk_enforced():
    async def body():
        conn = await asyncpg.connect(DSN)
        try:
            acct = await conn.fetchval(
                "INSERT INTO accounts(external_subject) VALUES('fk-test') RETURNING id")
            try:
                await conn.execute(
                    "INSERT INTO orders(account_id,offer_id,rail,asset,chain_id,amount_base) "
                    "VALUES($1,'no-such-offer','stripe','USD',0,100)", acct)
                inserted = True
            except asyncpg.ForeignKeyViolationError:
                inserted = False
            await conn.execute("DELETE FROM accounts WHERE id=$1", acct)
        finally:
            await conn.close()
        return inserted
    assert not asyncio.run(body())
