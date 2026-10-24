import asyncio
import os
import tempfile
import uuid
import pytest

asyncpg = pytest.importorskip('asyncpg')

DSN = os.environ.get('REVENUE_PG_DSN')
pytestmark = pytest.mark.skipif(not DSN, reason='REVENUE_PG_DSN not set')

from revenue_rails.ledger import Ledger
from revenue_rails.migrations.apply import apply as apply_migrations
from commerceos.store import Store


async def _seed(sub, offer_id, amount, asset='USD', chain_id=0):
    conn = await asyncpg.connect(DSN)
    try:
        acct = await conn.fetchval(
            "INSERT INTO accounts(external_subject) VALUES($1) "
            "ON CONFLICT (external_subject) DO UPDATE SET external_subject=EXCLUDED.external_subject "
            "RETURNING id", sub)
        await conn.execute(
            "INSERT INTO offers(id,name,asset,chain_id,amount_base) VALUES($1,'IT',$2,$3,$4) "
            "ON CONFLICT (id) DO NOTHING", offer_id, asset, chain_id, amount)
        order_id = await conn.fetchval(
            "INSERT INTO orders(account_id,offer_id,rail,asset,chain_id,amount_base,status) "
            "VALUES($1,$2,'stripe',$3,$4,$5,'awaiting_payment') RETURNING id",
            acct, offer_id, asset, chain_id, amount)
    finally:
        await conn.close()
    return acct, order_id


async def _balance(acct, asset):
    conn = await asyncpg.connect(DSN)
    try:
        return await conn.fetchval(
            "SELECT balance_base FROM balances WHERE account_id=$1 AND asset=$2", acct, asset)
    finally:
        await conn.close()


@pytest.fixture(scope='module')
def stack():
    asyncio.run(apply_migrations(DSN))
    with tempfile.TemporaryDirectory() as tmp:
        gov_path = os.path.join(tmp, 'gov.sqlite')
        led = Ledger(DSN, gov_path)
        asyncio.run(led.start())
        yield led, Store(gov_path)
        asyncio.run(led.stop())


def test_credit_idempotent_double_entry_and_paid_at(stack):
    led, _ = stack
    tag = uuid.uuid4().hex[:8]

    async def body():
        acct, order_id = await _seed(f'it-sub-{tag}', f'it-offer-{tag}', 4900)
        ref = f'it:pi_{tag}'
        first = await led.credit_payment(rail='stripe', provider_ref=ref, account_id=acct,
                                          order_id=order_id, asset='USD', chain_id=0, amount_base=4900)
        second = await led.credit_payment(rail='stripe', provider_ref=ref, account_id=acct,
                                           order_id=order_id, asset='USD', chain_id=0, amount_base=4900)
        conn = await asyncpg.connect(DSN)
        try:
            paid = await conn.fetchval("SELECT paid_at IS NOT NULL FROM orders WHERE id=$1", order_id)
            sysbal = await conn.fetchval(
                "SELECT SUM(le.amount_base) FROM ledger_entries le "
                "JOIN accounts a ON a.id = le.account_id WHERE a.system AND le.asset='USD'")
        finally:
            await conn.close()
        return acct, first, second, paid, sysbal
    acct, first, second, paid, sysbal = asyncio.run(body())
    assert first['result'] == 'credited'
    assert second['result'] == 'duplicate'
    assert asyncio.run(_balance(acct, 'USD')) == 4900
    assert paid is True
    assert sysbal == -4900


def test_mirror_into_governance_and_fail_closed_treasury(stack):
    led, gov = stack
    tag = uuid.uuid4().hex[:8]

    async def body():
        acct, order_id = await _seed(f'it-sub-{tag}', f'it-offer-{tag}', 1500)
        ref = f'it:pi_{tag}'
        result = await led.credit_payment(rail='stripe', provider_ref=ref, account_id=acct,
                                          order_id=order_id, asset='USD', chain_id=0, amount_base=1500)
        replay = await led.credit_payment(rail='stripe', provider_ref=ref, account_id=acct,
                                          order_id=order_id, asset='USD', chain_id=0, amount_base=1500)
        return result, replay
    result, replay = asyncio.run(body())
    assert result['result'] == 'credited' and result['mirror'] == 'credited'
    assert replay['result'] == 'duplicate' and replay['mirror'] == 'duplicate'
    assert gov.record_rail_credit('stripe', 'USD', 0, 1500, f'stripe:it:pi_{tag}') == 'duplicate'
    assert gov.treasury('USD', 0) is None
    gov.attest('owner', 'USD', 0, 0)
    assert gov.treasury('USD', 0) == 1500
    assert gov.integrity() is True


def test_reorg_reversal_then_recredit(stack):
    led, _ = stack
    tag = uuid.uuid4().hex[:8]

    async def body():
        acct, _order = await _seed(f'it-sub-{tag}', f'it-offer-{tag}', 7000, asset='USDC', chain_id=84532)
        ref = f'it:tx_{tag}:0'
        r1 = await led.credit_payment(rail='onchain', provider_ref=ref, account_id=acct,
                                       order_id=None, asset='USDC', chain_id=84532,
                                       amount_base=7000, tx_hash=f'0x{tag}', block_number=500)
        bal1 = await _balance(acct, 'USDC')
        await led.reorg(84532, 500)
        conn = await asyncpg.connect(DSN)
        try:
            status = await conn.fetchval(
                "SELECT status FROM payments WHERE rail='onchain' AND provider_ref=$1", ref)
        finally:
            await conn.close()
        bal2 = await _balance(acct, 'USDC')
        r2 = await led.credit_payment(rail='onchain', provider_ref=ref, account_id=acct,
                                       order_id=None, asset='USDC', chain_id=84532,
                                       amount_base=7000, tx_hash=f'0x{tag}', block_number=610)
        bal3 = await _balance(acct, 'USDC')
        return r1['result'], bal1, status, bal2, r2['result'], bal3
    r1, bal1, status, bal2, r2, bal3 = asyncio.run(body())
    assert r1 == 'credited' and bal1 == 7000
    assert status == 'reorg_failed' and bal2 == 0
    assert r2 == 'credited' and bal3 == 7000
