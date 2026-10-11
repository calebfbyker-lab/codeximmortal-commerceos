import asyncio
import copy
import json
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from commerceos.commerce.errors import Conflict,Denied,Invalid,NotFound
from commerceos.commerce.repo import MemoryRepo,SqliteRepo
from commerceos.commerce.service import CommerceService,SandboxVerifier
from commerceos.commerce.http_sandbox import SandboxAuth,SandboxCommerceHTTP
PAYLOAD={'vendors':[{'name':'Acme','content':'Pro $20/month'}]}
def extract(payload):return {'vendors':payload['vendors']},7
class Clock:
    def __init__(self):self.t=1000
    def __call__(self):return self.t
class CoreMixin:
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.clock=Clock();self.repo=self.make_repo();self.verifier=SandboxVerifier(b'synthetic-only');self.svc=CommerceService(self.repo,self.verifier,clock=self.clock)
    def tearDown(self):self.tmp.cleanup()
    def order(self,buyer='b1',key='one'):
        q=self.svc.create_quote(buyer,'vendor-comparison',PAYLOAD,'q'+key);return self.svc.create_order(buyer,q['id'],'o'+key)
    def evidence(self,o,event='evt',**change):
        e={'event_id':event,'order_id':o['id'],'amount_minor':100,'currency':'USD','environment':'sandbox','fee_minor':0,'provider':'sandbox',**change};e['signature']=self.verifier.sign(e);return e
    def paid(self):
        o=self.order();self.svc.apply_payment(self.evidence(o));return o
    def count(self,table):
        with self.repo.tx() as tx:return len(tx.scan(table))
    def test_01_changed_signed_event_rejected(self):
        o=self.paid()
        for change in ({'amount_minor':1},{'fee_minor':1},{'provider':'different'},{'currency':'EUR'}):
            with self.subTest(change=change),self.assertRaises(Conflict):self.svc.apply_payment(self.evidence(o,**change))
        self.assertEqual(self.count('entitlements'),1)
    def test_02_changed_order_binding_rejected(self):
        o=self.paid();other=self.order('b2','two')
        with self.assertRaises(Conflict):self.svc.apply_payment(self.evidence(other))
    def test_03_identical_replay_returns_same(self):
        o=self.paid();self.assertTrue(self.svc.apply_payment(self.evidence(o))['duplicate'])
    def test_04_old_event_without_fingerprint_fails_closed(self):
        o=self.paid()
        with self.repo.tx() as tx:
            p=tx.get('payments','p_evt');p.pop('evidence_sha256');tx.update('payments','p_evt',p)
        with self.assertRaises(Conflict):self.svc.apply_payment(self.evidence(o))
    def test_05_expired_lease_cannot_start(self):
        self.paid();ev=self.svc.claim_next('w');self.clock.t+=60
        with self.assertRaises(Denied):self.svc.process(ev,extract)
        self.assertEqual(self.count('artifacts'),0)
    def test_06_reclaimed_old_worker_denied(self):
        self.paid();old=self.svc.claim_next('w');self.clock.t+=61;new=self.svc.claim_next('w2')
        self.assertNotEqual(old['lease_token'],new['lease_token'])
        with self.assertRaises(Denied):self.svc.process(old,extract)
        self.assertEqual(self.svc.process(new,extract),'delivered')
    def test_07_forged_claim_denied(self):
        self.paid();ev=self.svc.claim_next('w')
        for key,value in [('lease_token','fake'),('worker','other'),('job_id','missing'),('claims',999)]:
            with self.subTest(key=key),self.assertRaises(Denied):self.svc.process({**ev,key:value},extract)
    def test_08_duplicate_processing_one_effect(self):
        self.paid();ev=self.svc.claim_next('w');calls=[]
        def work(p):calls.append(1);return extract(p)
        self.assertEqual(self.svc.process(ev,work),'delivered');self.assertEqual(self.svc.process(ev,work),'already_delivered')
        self.assertEqual((len(calls),self.count('artifacts'),self.count('costs')),(1,1,1))
    def test_09_same_claim_concurrent_processing_blocked(self):
        self.paid();ev=self.svc.claim_next('w');calls=[]
        def nested(p):
            calls.append(1)
            with self.assertRaises(Conflict):self.svc.process(ev,extract)
            return extract(p)
        self.svc.process(ev,nested);self.assertEqual(len(calls),1)
    def test_10_expiry_during_extract_fences_completion(self):
        self.paid();ev=self.svc.claim_next('w')
        def slow(p):self.clock.t+=61;return extract(p)
        with self.assertRaises(Denied):self.svc.process(ev,slow)
        self.assertEqual(self.count('artifacts'),0)
        self.assertEqual(self.svc.run_one('w2',extract),'delivered');self.assertTrue(self.svc.reconciliation()['provisional'])
    def test_11_old_completion_after_new_delivery_denied(self):
        self.paid();ev=self.svc.claim_next('w')
        def old(p):
            self.clock.t+=61;self.assertEqual(self.svc.run_one('w2',extract),'delivered');return extract(p)
        with self.assertRaises(Denied):self.svc.process(ev,old)
        self.assertEqual(self.count('artifacts'),1)
    def test_12_live_capable_flag_cannot_enable_live(self):
        self.verifier.live_capable=True
        for env in ('live','production','test',''):
            with self.subTest(env=env),self.assertRaises(Denied):CommerceService(self.repo,self.verifier,environment=env)
    def test_13_mutated_environment_denied(self):
        self.svc.environment='live'
        with self.assertRaises(Denied):self.svc.create_quote('b','vendor-comparison',PAYLOAD,'k')
    def test_14_invalid_costs_terminal_no_delivery(self):
        for i,cost in enumerate((-1,True,1.5,'7',float('nan'),float('inf'),10**15+1)):
            o=self.order(key='cost'+str(i));self.svc.apply_payment(self.evidence(o,'costevt'+str(i)))
            self.assertEqual(self.svc.run_one('w',lambda p:(extract(p)[0],cost)),'failed')
            self.assertEqual(self.svc.get_order('b1',o['id'])['state'],'manual_review')
        self.assertEqual(self.count('artifacts'),0);self.assertIsNone(self.svc.reconciliation()['vcm_minor'])
    def test_15_unknown_and_zero_cost_distinct(self):
        o=self.paid();self.svc.run_one('w',lambda p:(extract(p)[0],None));self.assertTrue(self.svc.reconciliation()['provisional'])
    def test_16_known_zero_cost_accepted(self):
        self.paid();self.svc.run_one('w',lambda p:(extract(p)[0],0));self.assertEqual(self.svc.reconciliation()['vcm_minor'],100)
    def test_17_retry_cost_coverage_provisional(self):
        self.paid()
        def fail(p):raise RuntimeError('fixture failure')
        self.assertEqual(self.svc.run_one('w',fail),'retry');self.svc.run_one('w',extract)
        self.assertEqual(self.count('attempt_costs'),2);self.assertIsNone(self.svc.reconciliation()['vcm_minor'])
    def test_18_parallel_payment_replays(self):
        o=self.order();e=self.evidence(o)
        with ThreadPoolExecutor(max_workers=8) as pool:out=list(pool.map(lambda _:self.svc.apply_payment(e),range(8)))
        self.assertEqual(sum(not x['duplicate'] for x in out),1);self.assertEqual(self.count('jobs'),1)
    def test_19_mid_payment_rollback(self):
        o=self.order()
        def fail(point):
            if point=='after_entitlement':raise RuntimeError('fixture')
        self.svc.fault=fail
        with self.assertRaises(RuntimeError):self.svc.apply_payment(self.evidence(o))
        self.assertEqual((self.count('payments'),self.count('entitlements')),(0,0))
    def test_20_quote_input_copy_and_strict_id(self):
        payload=copy.deepcopy(PAYLOAD);q=self.svc.create_quote('b','vendor-comparison',payload,'k');payload['vendors'][0]['content']='changed';q['input']['vendors'][0]['content']='also changed'
        with self.repo.tx() as tx:self.assertEqual(tx.get('quotes',q['id'])['input'],PAYLOAD)
        with self.assertRaises(Invalid):self.svc.create_quote('b\n','vendor-comparison',PAYLOAD,'k2')
class MemoryHardening(CoreMixin,unittest.TestCase):
    def make_repo(self):return MemoryRepo()
class SQLiteHardening(CoreMixin,unittest.TestCase):
    def make_repo(self):return SqliteRepo(Path(self.tmp.name)/'test.db')
class PostgresHardening(CoreMixin,unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dsn=os.getenv('COMMERCEOS_TEST_PG_DSN')
        if not cls.dsn:
            if os.getenv('REQUIRE_POSTGRES')=='1':raise AssertionError('PostgreSQL DSN required')
            raise unittest.SkipTest('PostgreSQL unavailable; not verified')
    def make_repo(self):
        import uuid
        from commerceos.commerce.repo_pg import migrate,PgRepo
        self.schema='t_'+uuid.uuid4().hex[:16];migrate(self.dsn,self.schema);return PgRepo(self.dsn,self.schema)
    def tearDown(self):
        import psycopg
        self.repo.close()
        with psycopg.connect(self.dsn,autocommit=True) as c:c.execute('DROP SCHEMA '+self.schema+' CASCADE')
        super().tearDown()
class HTTPMixin:
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.clock=Clock();self.repo=self.make_repo();self.verifier=SandboxVerifier(b'fixture-only');self.svc=CommerceService(self.repo,self.verifier,clock=self.clock);self.auth=SandboxAuth(self.repo,self.clock);self.buyer=self.auth.issue('buyer');self.other=self.auth.issue('other');self.provider=self.auth.issue('provider','payment_ingest');self.app=SandboxCommerceHTTP(self.svc,self.auth)
    def tearDown(self):self.tmp.cleanup()
    def request(self,path,method='GET',token=None,body=None,raw=None):
        data=raw if raw is not None else json.dumps(body).encode() if body is not None else b'';headers=[(b'content-type',b'application/json'),(b'x-idempotency-key',b'one')]
        if token is not None:headers.append((b'authorization',('Bearer '+token).encode()))
        async def run():
            sent=[];used=False
            async def receive():
                nonlocal used
                if used:return {'type':'http.disconnect'}
                used=True;return {'type':'http.request','body':data,'more_body':False}
            async def send(m):sent.append(m)
            await self.app({'type':'http','path':path,'method':method,'headers':headers},receive,send)
            return sent[0]['status'],json.loads(sent[1]['body'])
        return asyncio.run(run())
    def quote_order(self):
        code,q=self.request('/v1/quotes','POST',self.buyer,{'sku':'vendor-comparison','input':PAYLOAD});self.assertEqual(code,200)
        code,o=self.request('/v1/orders','POST',self.buyer,{'quote_id':q['id']});self.assertEqual(code,200);return o
    def test_http_01_anonymous_and_invalid_denied(self):
        for token in (None,'invalid-token-value-xxxxxxxxxx'):self.assertEqual(self.request('/v1/orders/missing',token=token)[0],401)
    def test_http_02_revoked_and_expired_denied(self):
        self.auth.revoke(self.buyer);self.assertEqual(self.request('/v1/orders/missing',token=self.buyer)[0],401)
        self.clock.t+=3600;self.assertEqual(self.request('/v1/orders/missing',token=self.other)[0],401)
    def test_http_03_body_identity_cannot_override(self):
        self.assertEqual(self.request('/v1/quotes','POST',self.buyer,{'sku':'vendor-comparison','input':PAYLOAD,'buyer_id':'other'})[0],400)
    def test_http_04_cross_buyer_order_denied(self):
        o=self.quote_order();self.assertEqual(self.request('/v1/orders/'+o['id'],token=self.other)[0],404)
    def test_http_05_buyer_cannot_mark_paid(self):
        self.assertEqual(self.request('/v1/sandbox/payment-events','POST',self.buyer,{})[0],403)
    def test_http_06_flow_to_private_result(self):
        o=self.quote_order();e={'event_id':'evt','order_id':o['id'],'amount_minor':100,'currency':'USD','environment':'sandbox','fee_minor':0};e['signature']=self.verifier.sign(e)
        self.assertEqual(self.request('/v1/sandbox/payment-events','POST',self.provider,e)[0],200)
        self.assertEqual(self.request('/v1/orders/'+o['id']+'/result',token=self.buyer)[0],400)
        self.assertEqual(self.svc.run_one('worker',extract),'delivered')
        code,result=self.request('/v1/orders/'+o['id']+'/result',token=self.buyer);self.assertEqual(code,200);self.assertEqual(result['environment'],'sandbox')
        self.assertEqual(self.request('/v1/orders/'+o['id']+'/result',token=self.other)[0],404)
    def test_http_07_malformed_and_duplicate_json_denied(self):
        for raw in (b'{bad',b'{"sku":"a","sku":"b"}',b'{"sku":NaN}',b'[]'):
            self.assertEqual(self.request('/v1/quotes','POST',self.buyer,raw=raw)[0],400)
    def test_http_08_unframed_body_limit(self):
        self.assertEqual(self.request('/v1/quotes','POST',self.buyer,raw=b'x'*2100001)[0],413)
    def test_http_09_provider_no_buyer_access(self):
        self.assertEqual(self.request('/v1/orders/missing',token=self.provider)[0],403)
class MemoryHTTP(HTTPMixin,unittest.TestCase):
    def make_repo(self):return MemoryRepo()
class SQLiteHTTP(HTTPMixin,unittest.TestCase):
    def make_repo(self):return SqliteRepo(Path(self.tmp.name)/'http.db')

class PostgresHTTP(HTTPMixin,unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dsn=os.getenv('COMMERCEOS_TEST_PG_DSN')
        if not cls.dsn:
            if os.getenv('REQUIRE_POSTGRES')=='1':raise AssertionError('PostgreSQL DSN required')
            raise unittest.SkipTest('PostgreSQL HTTP integration unavailable; not verified')
    def make_repo(self):
        import uuid
        from commerceos.commerce.repo_pg import migrate,PgRepo
        self.schema='t_'+uuid.uuid4().hex[:16];migrate(self.dsn,self.schema);return PgRepo(self.dsn,self.schema)
    def tearDown(self):
        import psycopg
        self.repo.close()
        with psycopg.connect(self.dsn,autocommit=True) as c:c.execute('DROP SCHEMA '+self.schema+' CASCADE')
        super().tearDown()
