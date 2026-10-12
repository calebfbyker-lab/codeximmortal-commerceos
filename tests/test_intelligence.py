import unittest,tempfile,json,hmac,hashlib
from pathlib import Path
from commerceos.intelligence import Store,X402Adapter
from commerceos.intelligence_engine import USDC,TRANSFER,EvidenceError,RPC
B='0x'+'11'*20;P='0x'+'22'*20;S='0x'+'33'*20;T='0x'+'aa'*32
class FakeRPC:
    def __init__(self):self.status='0x1';self.chain=8453;self.tip=120;self.block='h';self.amount=5000000;self.token=USDC
    def call(self,m,p):
        if m=='eth_chainId':return hex(self.chain)
        if m=='eth_blockNumber':return hex(self.tip)
        if m=='eth_getBlockByNumber':return {'hash':self.block}
        return {'transactionHash':T,'status':self.status,'blockHash':'h','blockNumber':'0x64','logs':[{'logIndex':'0x0','address':self.token,'topics':[TRANSFER,'0x'+'0'*24+S[2:],'0x'+'0'*24+P[2:]],'data':'0x'+format(self.amount,'064x')}]}
class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.db=Store(str(Path(self.tmp.name)/'research.db'));self.db.migrate();self.key=b'k'*32;self.rpc=FakeRPC()
        self.r={'job_id':'1','category':'research','buyer':B,'provider':P,'accepted_by':B,'external':True,'status':'buyer_accepted','payment_kind':'provider_service_release','fee_split':False,'principal_atomic':0,'service_atomic':5000000,'chain_id':8453,'tx_hash':T,'log_index':0,'sender':S,'artifact_sha256':'ab'*32,'order_ref':'o1','acceptance_ref':'a1','payment_ref':'p1'}
    def collect(self):
        raw=json.dumps({'schema':'commerceos-x402-fulfillment-v1','environment':'mainnet','records':[self.r]}).encode();sig=hmac.new(self.key,raw,hashlib.sha256).hexdigest()
        return X402Adapter(self.key).collect(raw,sig,self.rpc)
    def ingest(self):return self.db.save(*self.collect())
    def reject(self):self.assertEqual(len(self.collect()[1]),0)
    def test_complete(self):self.ingest();self.assertEqual(self.db.report()['categories'][0]['mean_job_usdc'],'5')
    def test_reopen(self):self.ingest();self.assertEqual(Store(self.db.path).report()['categories'][0]['completed_jobs'],1)
    def test_replay(self):self.ingest();self.assertTrue(self.ingest()['replayed']);self.assertEqual(self.db.report()['categories'][0]['completed_jobs'],1)
    def test_duplicate_settlement(self):self.ingest();self.r['job_id']='2';self.ingest();self.assertEqual(self.db.report()['quarantined'],1)
    def test_quarantine_persists(self):self.r['status']='submitted';self.ingest();self.assertEqual(self.db.report()['quarantined'],1);self.assertEqual(self.db.report()['categories'],[])
    def test_signature(self):
        with self.assertRaises(EvidenceError):X402Adapter(self.key).collect(b'{}','bad',self.rpc)
    def test_network(self):self.rpc.chain=84532;self.reject()
    def test_receipt(self):self.rpc.status='0x0';self.reject()
    def test_reorg(self):self.rpc.block='other';self.reject()
    def test_confirmations(self):self.rpc.tip=100;self.reject()
    def test_amount(self):self.rpc.amount=1;self.reject()
    def test_token(self):self.rpc.token=B;self.reject()
    def test_principal(self):self.r['principal_atomic']=1;self.reject()
    def test_fee_split(self):self.r['fee_split']=True;self.reject()
    def test_self_sale(self):self.r['buyer']=P;self.reject()
    def test_acceptor(self):self.r['accepted_by']=S;self.reject()
    def test_no_write_rpc(self):
        with self.assertRaises(EvidenceError):RPC('https://example.com').call('eth_sendRawTransaction',[])
if __name__=='__main__':unittest.main()
