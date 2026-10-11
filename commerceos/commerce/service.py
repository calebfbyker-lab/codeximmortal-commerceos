"""Sandbox-only commerce domain service. No live/provider authority."""
import copy
import hashlib
import hmac
import json
import math
import re
import time
import uuid
from .errors import Conflict, Denied, Invalid, NotFound
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}")
OFFERS = {"vendor-comparison": {"version": 1, "amount_minor": 100, "currency": "USD", "max_vendors": 10, "max_vendor_bytes": 1000000, "max_batch_bytes": 2000000}}
ORDER_NEXT = {"pending_payment": {"paid", "canceled"}, "paid": {"fulfilling", "manual_review"}, "fulfilling": {"delivered", "manual_review"}, "delivered": set(), "canceled": set(), "manual_review": set()}
MAX_MINOR = 10**15

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()
def _ident(value, name):
    if not isinstance(value,str) or not _ID.fullmatch(value): raise Invalid("invalid "+name)
    return value
def _cost(value):
    if value is not None and (type(value) is not int or not 0<=value<=MAX_MINOR): raise Invalid("invalid cost")
    return value
class SandboxVerifier:
    live_capable=False
    def __init__(self,key):self._key=key
    def sign(self,evidence):return hmac.new(self._key,canonical({k:v for k,v in evidence.items() if k!='signature'}).encode(),hashlib.sha256).hexdigest()
    def verify(self,evidence):
        sig=evidence.get('signature')
        return isinstance(sig,str) and hmac.compare_digest(sig,self.sign(evidence))
def _validate_input(payload,offer):
    if not isinstance(payload,dict) or set(payload)!={'vendors'}:raise Invalid('invalid input')
    vendors=payload['vendors']
    if not isinstance(vendors,list) or not 1<=len(vendors)<=offer['max_vendors']:raise Invalid('vendor count')
    total=0
    for v in vendors:
        if not isinstance(v,dict) or set(v)!={'name','content'}:raise Invalid('invalid vendor')
        if not isinstance(v['name'],str) or not 1<=len(v['name'])<=100 or not isinstance(v['content'],str):raise Invalid('invalid vendor fields')
        size=len(v['content'].encode());total+=size
        if size>offer['max_vendor_bytes'] or total>offer['max_batch_bytes']:raise Invalid('content too large')
class CommerceService:
    def __init__(self,repo,verifier,*,environment='sandbox',clock=time.time,max_attempts=3,quote_ttl=900,result_ttl=7*86400,fault=None):
        if environment!='sandbox':raise Denied('sandbox only')
        if type(max_attempts) is not int or not 1<=max_attempts<=10:raise Invalid('invalid attempt limit')
        for ttl in (quote_ttl,result_ttl):
            if type(ttl) not in (int,float) or not math.isfinite(ttl) or ttl<=0:raise Invalid('invalid TTL')
        self.repo,self.verifier,self.environment,self.clock=repo,verifier,environment,clock
        self.max_attempts,self.quote_ttl,self.result_ttl=max_attempts,quote_ttl,result_ttl
        self.fault=fault or (lambda point:None)
    def _sandbox(self):
        if self.environment!='sandbox':raise Denied('sandbox only')
    @staticmethod
    def _move(tx,order,new):
        if new not in ORDER_NEXT[order['state']]:raise Conflict('illegal order transition')
        order['state']=new;tx.update('orders',order['id'],order)
    def create_quote(self,buyer_id,sku,payload,idempotency_key):
        self._sandbox();_ident(buyer_id,'buyer');_ident(idempotency_key,'key')
        offer=OFFERS.get(sku)
        if offer is None:raise Invalid('unknown sku')
        payload=copy.deepcopy(payload);_validate_input(payload,offer)
        fingerprint=digest({'sku':sku,'input':digest(payload)});now=self.clock();key=digest([buyer_id,idempotency_key])
        with self.repo.tx() as tx:
            prior=tx.by_unique('quotes','buyer_idem',key)
            if prior:
                if prior['fingerprint']!=fingerprint:raise Conflict('changed quote replay')
                return prior
            q={'id':'q_'+uuid.uuid4().hex,'buyer_id':buyer_id,'sku':sku,'offer_version':offer['version'],'amount_minor':offer['amount_minor'],'currency':offer['currency'],'environment':'sandbox','fingerprint':fingerprint,'input':payload,'created_at':now,'expires_at':now+self.quote_ttl}
            tx.insert('quotes',q['id'],q,{'buyer_idem':key});return copy.deepcopy(q)
    def create_order(self,buyer_id,quote_id,idempotency_key):
        self._sandbox();_ident(buyer_id,'buyer');_ident(idempotency_key,'key');key=digest([buyer_id,idempotency_key])
        with self.repo.tx() as tx:
            q=tx.get('quotes',quote_id)
            if q is None or q['buyer_id']!=buyer_id:raise NotFound('quote not found')
            prior=tx.by_unique('orders','buyer_idem',key)
            if prior:
                if prior['quote_id']!=quote_id:raise Conflict('changed order replay')
                return prior
            if tx.by_unique('orders','quote',quote_id):raise Conflict('quote already ordered')
            if self.clock()>=q['expires_at']:raise Invalid('quote expired')
            o={'id':'o_'+uuid.uuid4().hex,'buyer_id':buyer_id,'quote_id':quote_id,'state':'pending_payment','amount_minor':q['amount_minor'],'currency':q['currency'],'environment':'sandbox','created_at':self.clock()}
            tx.insert('orders',o['id'],o,{'buyer_idem':key,'quote':quote_id});return o
    def apply_payment(self,evidence):
        self._sandbox();evidence=copy.deepcopy(evidence)
        try:verified=isinstance(evidence,dict) and self.verifier.verify(evidence)
        except (TypeError,ValueError):verified=False
        if not verified:raise Denied('unverified evidence')
        required={'event_id','order_id','amount_minor','currency','environment'}
        if not required<=set(evidence):raise Invalid('incomplete evidence')
        event_id=_ident(evidence['event_id'],'event');order_id=_ident(evidence['order_id'],'order')
        amount=evidence['amount_minor'];fee=_cost(evidence.get('fee_minor'))
        if type(amount) is not int or not 0<=amount<=MAX_MINOR:raise Invalid('invalid amount')
        if evidence['environment']!='sandbox':raise Denied('evidence environment mismatch')
        fingerprint=digest({k:v for k,v in evidence.items() if k!='signature'})
        with self.repo.tx() as tx:
            seen=tx.by_unique('payments','event',event_id)
            if seen:
                if seen.get('evidence_sha256')!=fingerprint:raise Conflict('changed payment event replay')
                return {'status':seen['status'],'duplicate':True,'order_id':seen['order_id']}
            order=tx.get('orders',order_id)
            if order is None:raise NotFound('order not found')
            match=(order['amount_minor'],order['currency'],order['environment'])==(amount,evidence['currency'],evidence['environment'])
            status='rejected_mismatch' if not match else 'duplicate_payment' if order['state']!='pending_payment' else 'applied'
            tx.insert('payments','p_'+event_id,{'event_id':event_id,'order_id':order_id,'status':status,'amount_minor':amount,'currency':evidence['currency'],'environment':'sandbox','fee_minor':fee,'evidence_sha256':fingerprint,'recorded_at':self.clock()},{'event':event_id})
            if status!='applied':
                tx.insert('exceptions','x_'+uuid.uuid4().hex,{'kind':status,'order_id':order_id,'event_id':event_id,'at':self.clock()})
            else:
                q=tx.get('quotes',order['quote_id']);self._move(tx,order,'paid')
                tx.insert('entitlements','e_'+order_id,{'order_id':order_id,'buyer_id':order['buyer_id'],'jobs_granted':1,'jobs_reserved':1,'jobs_consumed':0,'status':'active'},{'order':order_id})
                self.fault('after_entitlement');job_id='j_'+order_id
                tx.insert('jobs',job_id,{'id':job_id,'order_id':order_id,'buyer_id':order['buyer_id'],'input':q['input'],'input_sha256':digest(q['input']),'status':'queued','attempt':0,'max_attempts':self.max_attempts},{'order':order_id})
                self.fault('after_job');ev_id='ob_'+order_id
                tx.insert('outbox',ev_id,{'id':ev_id,'kind':'job.dispatch','job_id':job_id,'order_id':order_id,'status':'pending','lease_expires':None,'lease_token':None,'worker':None,'claims':0},{'order_kind':order_id+':job.dispatch'})
        if status=='rejected_mismatch':raise Invalid('payment does not match order')
        return {'status':status,'duplicate':False,'order_id':order_id}
    def claim_next(self,worker_id,lease_seconds=60):
        self._sandbox();_ident(worker_id,'worker')
        if type(lease_seconds) not in (int,float) or not math.isfinite(lease_seconds) or not 0<lease_seconds<=3600:raise Invalid('invalid lease')
        now=self.clock()
        with self.repo.tx() as tx:
            for ev in tx.scan('outbox'):
                if ev['status'] in ('done','failed') or (ev['status']=='leased' and ev['lease_expires']>now):continue
                ev.update(status='leased',lease_expires=now+lease_seconds,worker=worker_id,claims=ev['claims']+1,lease_token=uuid.uuid4().hex)
                tx.update('outbox',ev['id'],ev);return ev
        return None
    def _load_claim(self,tx,event):
        if not isinstance(event,dict):raise Denied('invalid claim')
        ev=tx.get('outbox',event.get('id'))
        if ev is None:raise Denied('invalid claim')
        for key in ('id','job_id','order_id','worker','lease_token','claims'):
            if not ev.get(key) or ev.get(key)!=event.get(key):raise Denied('stale or changed claim')
        job=tx.get('jobs',ev['job_id'])
        if job is None:raise Conflict('missing job')
        if ev['status']=='done' and job['status']=='delivered':return job,ev,True
        if ev['status']!='leased' or self.clock()>=ev['lease_expires']:raise Denied('expired or inactive lease')
        return job,ev,False
    def _fail(self,tx,job,ev,reason):
        job['status']='failed';tx.update('jobs',job['id'],job);ev['status']='failed';tx.update('outbox',ev['id'],ev)
        o=tx.get('orders',job['order_id'])
        if o['state'] in ('paid','fulfilling'):self._move(tx,o,'manual_review')
        tx.insert('exceptions','x_'+uuid.uuid4().hex,{'kind':'job_failed','order_id':job['order_id'],'reason':reason,'at':self.clock()})
    def process(self,event,extractor):
        self._sandbox()
        with self.repo.tx() as tx:
            job,ev,done=self._load_claim(tx,event)
            if done:return 'already_delivered'
            if job.get('active_token')==ev['lease_token'] and job['status']=='running':raise Conflict('claim already processing')
            if job['attempt']>=job['max_attempts']:
                self._fail(tx,job,ev,'attempts exhausted');return 'failed'
            if digest(job['input'])!=job['input_sha256']:raise Conflict('input integrity failure')
            job.update(attempt=job['attempt']+1,status='running',active_token=ev['lease_token']);tx.update('jobs',job['id'],job)
            attempt_id=job['id']+':'+str(job['attempt'])
            tx.insert('attempt_costs',attempt_id,{'order_id':job['order_id'],'job_id':job['id'],'amount_minor':None,'status':'started'})
            o=tx.get('orders',job['order_id'])
            if o['state']=='paid':self._move(tx,o,'fulfilling')
            payload=copy.deepcopy(job['input'])
        try:
            result,cost=extractor(payload);_cost(cost)
            if not isinstance(result,dict):raise Invalid('invalid result')
            body=canonical(result)
            if len(body.encode())>2_000_000:raise Invalid('result too large')
            self.fault('after_extract')
        except Exception as exc:
            with self.repo.tx() as tx:
                job,ev,done=self._load_claim(tx,event)
                if done:return 'already_delivered'
                if job.get('active_token')!=ev['lease_token']:raise Denied('stale execution')
                if isinstance(exc,Invalid) or job['attempt']>=job['max_attempts']:
                    self._fail(tx,job,ev,type(exc).__name__);return 'failed'
                job['status']='queued';tx.update('jobs',job['id'],job);ev.update(status='pending',lease_expires=None);tx.update('outbox',ev['id'],ev);return 'retry'
        with self.repo.tx() as tx:
            job,ev,done=self._load_claim(tx,event)
            if done:return 'already_delivered'
            if job.get('active_token')!=ev['lease_token']:raise Denied('stale execution')
            now=self.clock();art={'id':'a_'+job['id'],'job_id':job['id'],'order_id':job['order_id'],'buyer_id':job['buyer_id'],'sha256':hashlib.sha256(body.encode()).hexdigest(),'size_bytes':len(body.encode()),'body':body,'media_type':'application/json','expires_at':now+self.result_ttl}
            tx.insert('artifacts',art['id'],art,{'job':job['id']})
            job.update(status='delivered',receipt={'artifact_id':art['id'],'sha256':art['sha256'],'delivered_at':now});tx.update('jobs',job['id'],job)
            o=tx.get('orders',job['order_id']);self._move(tx,o,'delivered')
            ent=tx.by_unique('entitlements','order',job['order_id']);ent.update(jobs_consumed=1,jobs_reserved=0,status='exhausted');tx.update('entitlements','e_'+job['order_id'],ent)
            tx.update('attempt_costs',attempt_id,{'order_id':job['order_id'],'job_id':job['id'],'amount_minor':cost,'status':'completed'})
            tx.insert('costs','c_'+job['id'],{'job_id':job['id'],'order_id':job['order_id'],'amount_minor':cost,'environment':'sandbox'},{'job':job['id']})
            ev['status']='done';tx.update('outbox',ev['id'],ev)
        return 'delivered'
    def run_one(self,worker_id,extractor):
        ev=self.claim_next(worker_id);return None if ev is None else self.process(ev,extractor)
    def get_order(self,buyer_id,order_id):
        self._sandbox();_ident(buyer_id,'buyer')
        with self.repo.tx() as tx:o=tx.get('orders',order_id)
        if o is None or o['buyer_id']!=buyer_id:raise NotFound('order not found')
        return o
    def get_result(self,buyer_id,order_id):
        o=self.get_order(buyer_id,order_id)
        if o['state']!='delivered':raise Invalid('result not ready')
        with self.repo.tx() as tx:
            job=tx.get('jobs','j_'+order_id);art=tx.get('artifacts',job['receipt']['artifact_id'])
        if art is None or art['buyer_id']!=buyer_id:raise NotFound('result not found')
        if self.clock()>=art['expires_at']:raise Denied('result expired')
        if hashlib.sha256(art['body'].encode()).hexdigest()!=art['sha256']:raise Conflict('artifact integrity failure')
        return {'result':json.loads(art['body']),'receipt':job['receipt'],'environment':'sandbox'}
    def reconciliation(self):
        self._sandbox()
        with self.repo.tx() as tx:
            payments=tx.scan('payments');costs=tx.scan('attempt_costs');orders={o['id']:o for o in tx.scan('orders')};exceptions=tx.scan('exceptions')
        applied=[p for p in payments if p['status']=='applied'];receipts=sum(p['amount_minor'] for p in applied)
        eligible={p['order_id'] for p in applied};attempts=[c for c in costs if c['order_id'] in eligible]
        def valid(v):return type(v) is int and 0<=v<=MAX_MINOR
        known=bool(applied) and all(orders[p['order_id']]['state']=='delivered' and valid(p['fee_minor']) for p in applied) and all(any(c['order_id']==p['order_id'] for c in attempts) for p in applied) and all(c['status']=='completed' and valid(c['amount_minor']) for c in attempts) and not exceptions
        vcm=receipts-sum(p['fee_minor'] for p in applied)-sum(c['amount_minor'] for c in attempts) if known else None
        return {'environment':'sandbox','receipts_minor':receipts,'vcm_minor':vcm,'provisional':not known,'exceptions':len(exceptions),'note':'fixture contribution only; not verified revenue or operating profit'}
