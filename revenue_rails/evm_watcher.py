import asyncio
import json
import os
import aiohttp
from revenue_rails.ledger import Ledger

TRANSFER_TOPIC = '0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef'

USDC_CONTRACTS = {
    8453: '0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913',
    84532: '0x036CbD53842c5426634e7929541a23d323B6Ef0b',
}

class EvmWatcher:
    def __init__(self, ledger, rpc_urls, confirmations=12, poll_seconds=2.0, rescan_depth=64):
        self.ledger = ledger
        self.rpc_urls = rpc_urls
        self.confirmations = confirmations
        self.poll_seconds = poll_seconds
        self.rescan_depth = rescan_depth
        self.addresses = {}

    def register(self, address, account_id, asset, chain_id):
        self.addresses[address.lower()] = {
            'account_id': account_id, 'asset': asset, 'chain_id': chain_id}

    async def _rpc(self, session, url, method, params):
        async with session.post(url, json={
                'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}) as resp:
            data = await resp.json()
        if 'error' in data:
            raise RuntimeError(f'rpc error: {data["error"]}')
        return data['result']

    async def run_chain(self, chain_id, url, session):
        while True:
            try:
                latest = int(await self._rpc(session, url, 'eth_blockNumber', []), 16)
                safe_head = latest - self.confirmations
                cp = await self.ledger.checkpoint(chain_id)
                if cp:
                    last, last_hash = cp['last_block'], cp['block_hash']
                    block = await self._rpc(session, url, 'eth_getBlockByNumber', [hex(last), False])
                    if block and block['hash'] != last_hash:
                        await self.ledger.reorg(chain_id, last)
                        last = max(0, last - self.rescan_depth)
                else:
                    last = safe_head - 1
                for number in range(last + 1, safe_head + 1):
                    await self._scan_block(chain_id, url, session, number)
                await asyncio.sleep(self.poll_seconds)
            except Exception as exc:
                print(f'watcher chain {chain_id} error: {exc}')
                await asyncio.sleep(5)

    async def _scan_block(self, chain_id, url, session, number):
        block = await self._rpc(session, url, 'eth_getBlockByNumber', [hex(number), True])
        if block is None:
            return
        if chain_id in USDC_CONTRACTS:
            logs = await self._rpc(session, url, 'eth_getLogs', [{
                'fromBlock': hex(number), 'toBlock': hex(number),
                'address': USDC_CONTRACTS[chain_id],
                'topics': [TRANSFER_TOPIC, None, None]}])
            for log in logs:
                to_addr = '0x' + log['topics'][2][-40:]
                hit = self.addresses.get(to_addr.lower())
                if hit and hit['asset'] == 'USDC' and hit['chain_id'] == chain_id:
                    await self.ledger.credit_payment(
                        rail='onchain',
                        provider_ref=f"{log['transactionHash']}:{log['logIndex']}",
                        account_id=hit['account_id'], order_id=None,
                        asset='USDC', chain_id=chain_id,
                        amount_base=int(log['data'], 16),
                        tx_hash=log['transactionHash'], block_number=number)
        for tx in block.get('transactions') or []:
            to_addr = (tx.get('to') or '').lower()
            hit = self.addresses.get(to_addr)
            value = int(tx.get('value', '0x0'), 16)
            if hit and hit['asset'] == 'ETH' and hit['chain_id'] == chain_id and value > 0:
                await self.ledger.credit_payment(
                    rail='onchain',
                    provider_ref=f"{tx['hash']}:native",
                    account_id=hit['account_id'], order_id=None,
                    asset='ETH', chain_id=chain_id, amount_base=value,
                    tx_hash=tx['hash'], block_number=number)
        await self.ledger.set_checkpoint(chain_id, number, block['hash'])

async def main():
    ledger = Ledger(os.getenv('REVENUE_PG_DSN', ''), os.getenv('COMMERCEOS_DB') or None)
    await ledger.start()
    rpc_urls = {int(k): v for k, v in json.loads(os.getenv('EVM_RPC_URLS', '{}')).items()}
    watcher = EvmWatcher(ledger, rpc_urls,
                         confirmations=int(os.getenv('WATCHER_CONFIRMATIONS', '12')))
    for row in await ledger.load_deposit_addresses():
        watcher.register(row['address'], row['account_id'], row['asset'], row['chain_id'])
    async with aiohttp.ClientSession() as session:
        await asyncio.gather(*(watcher.run_chain(cid, url, session)
                               for cid, url in rpc_urls.items()))

if __name__ == '__main__':
    asyncio.run(main())
