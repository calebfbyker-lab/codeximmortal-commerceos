import asyncpg
from commerceos.store import Store

SYSTEM_INCOMING = '00000000-0000-0000-0000-000000000000'

class Ledger:
    """Postgres double-entry ledger with payment-level idempotency.

    Optionally mirrors every confirmed rail credit into the commerceos
    SQLite governance store (balance_events, kind='credit', keyed by
    rail:provider_ref) so the treasury view and this ledger stay
    reconciled. Mirror failures are reported, never silent."""

    def __init__(self, dsn, governance_db=None):
        self.dsn = dsn
        self.pool = None
        self.governance = Store(governance_db) if governance_db else None

    async def start(self):
        self.pool = await asyncpg.create_pool(self.dsn, min_size=1, max_size=5)

    async def stop(self):
        if self.pool:
            await self.pool.close()

    async def credit_payment(self, *, rail, provider_ref, account_id, order_id,
                              asset, chain_id, amount_base, tx_hash=None, block_number=None):
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                row = await conn.fetchrow(
                    "SELECT id, status FROM payments WHERE rail=$1 AND provider_ref=$2 FOR UPDATE",
                    rail, provider_ref)
                if row:
                    if row['status'] == 'credited':
                        return {'result': 'duplicate', 'payment_id': str(row['id'])}
                    payment_id = row['id']
                    await conn.execute("UPDATE payments SET status='credited' WHERE id=$1", payment_id)
                else:
                    payment_id = await conn.fetchval(
                        """INSERT INTO payments(rail,provider_ref,account_id,order_id,asset,
                                                chain_id,amount_base,status,tx_hash,block_number)
                           VALUES($1,$2,$3,$4,$5,$6,$7,'credited',$8,$9) RETURNING id""",
                        rail, provider_ref, account_id, order_id, asset, chain_id,
                        amount_base, tx_hash, block_number)
                if order_id:
                    await conn.execute(
                        "UPDATE orders SET status='paid', paid_at=now() WHERE id=$1 AND status <> 'paid'", order_id)
                await self._post_entries(conn, payment_id, f'credit {rail} {provider_ref}',
                                         account_id, asset, amount_base)
                result = {'result': 'credited', 'payment_id': str(payment_id)}
        if result['result'] == 'credited' and self.governance:
            try:
                result['mirror'] = self.governance.record_rail_credit(
                    rail, asset, chain_id, amount_base, f'{rail}:{provider_ref}')
            except Exception as exc:
                result['mirror'] = f'failed: {exc}'
        return result

    async def _post_entries(self, conn, payment_id, memo, account_id, asset, amount_base):
        tx_id = await conn.fetchval(
            "INSERT INTO ledger_tx(memo,payment_id) VALUES($1,$2) RETURNING id", memo, payment_id)
        await conn.execute(
            """INSERT INTO ledger_entries(tx_id,account_id,asset,amount_base)
               VALUES($1,$2,$3,$4),($1,$5,$3,$6)""",
            tx_id, account_id, asset, amount_base, SYSTEM_INCOMING, -amount_base)

    async def reorg(self, chain_id, from_block):
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                rows = await conn.fetch(
                    """SELECT id, account_id, asset, amount_base FROM payments
                       WHERE chain_id=$1 AND block_number >= $2 AND status='credited'""",
                    chain_id, from_block)
                for r in rows:
                    await self._post_entries(conn, r['id'], f'reorg reversal chain {chain_id}',
                                             r['account_id'], r['asset'], -r['amount_base'])
                    await conn.execute("UPDATE payments SET status='reorg_failed' WHERE id=$1", r['id'])

    async def checkpoint(self, chain_id):
        return await self.pool.fetchrow(
            "SELECT last_block, block_hash FROM watcher_checkpoints WHERE chain_id=$1", chain_id)

    async def set_checkpoint(self, chain_id, block, block_hash):
        await self.pool.execute(
            """INSERT INTO watcher_checkpoints(chain_id,last_block,block_hash) VALUES($1,$2,$3)
               ON CONFLICT (chain_id) DO UPDATE SET last_block=$2, block_hash=$3, updated_at=now()""",
            chain_id, block, block_hash)

    async def load_deposit_addresses(self):
        rows = await self.pool.fetch(
            "SELECT address, account_id, asset, chain_id FROM deposit_addresses")
        return [dict(r) for r in rows]

    async def balances(self, account_id):
        rows = await self.pool.fetch(
            "SELECT asset, SUM(amount_base) AS balance FROM ledger_entries WHERE account_id=$1 GROUP BY asset",
            account_id)
        return {r['asset']: r['balance'] for r in rows}
