"""Read-only receipt checks. No signing or payment submission."""
import json,urllib.request
from urllib.parse import urlsplit
USDC='0x833589fcd6edb6e08f4c7c32d4f71b54bda02913'
TRANSFER='0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef'
class EvidenceError(ValueError):pass
class RPC:
    def __init__(self,url):
        u=urlsplit(url)
        if u.scheme!='https' or not u.hostname or u.username or u.password:raise EvidenceError('HTTPS operator RPC required')
        self.url=url
    def call(self,m,params):
        if m not in {'eth_chainId','eth_getTransactionReceipt','eth_getBlockByNumber','eth_blockNumber'}:raise EvidenceError('Read method required')
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self,*a,**kw):raise EvidenceError('Redirect forbidden')
        req=urllib.request.Request(self.url,json.dumps({'jsonrpc':'2.0','id':1,'method':m,'params':params}).encode(),{'Content-Type':'application/json'})
        with urllib.request.build_opener(NoRedirect).open(req,timeout=10) as response:raw=response.read(2000001)
        if len(raw)>2000000:raise EvidenceError('Response limit')
        data=json.loads(raw)
        if data.get('error') or data.get('id')!=1 or 'result' not in data:raise EvidenceError('Invalid RPC response')
        return data['result']
def addr(s):
    if not isinstance(s,str) or len(s)!=42 or not s.startswith('0x'):raise EvidenceError('Invalid address')
    int(s[2:],16);return s.lower()
def verify(r,rpc):
    if int(rpc.call('eth_chainId',[]),16)!=8453 or r['chain_id']!=8453:raise EvidenceError('Wrong chain')
    receipt=rpc.call('eth_getTransactionReceipt',[r['tx_hash']])
    if not receipt or receipt.get('transactionHash','').lower()!=r['tx_hash'].lower() or int(receipt['status'],16)!=1:raise EvidenceError('Receipt failed/missing')
    block=rpc.call('eth_getBlockByNumber',[receipt['blockNumber'],False])
    if not block or block['hash']!=receipt['blockHash']:raise EvidenceError('Noncanonical receipt')
    if int(rpc.call('eth_blockNumber',[]),16)-int(receipt['blockNumber'],16)+1<20:raise EvidenceError('Insufficient confirmations')
    logs=[x for x in receipt['logs'] if int(x['logIndex'],16)==r['log_index']]
    if len(logs)!=1:raise EvidenceError('Ambiguous log')
    log=logs[0];t=log['topics']
    if log.get('removed') or log['address'].lower()!=USDC or len(t)!=3 or t[0].lower()!=TRANSFER:raise EvidenceError('Not USDC Transfer')
    if any(len(x)!=66 or not x.startswith('0x'+'0'*24) for x in t[1:]) or len(log['data'])!=66:raise EvidenceError('Malformed transfer')
    if addr('0x'+t[1][-40:])!=addr(r['sender']) or addr('0x'+t[2][-40:])!=addr(r['provider']) or int(log['data'],16)!=r['service_atomic']:raise EvidenceError('Transfer mismatch')
    return receipt['blockHash']
