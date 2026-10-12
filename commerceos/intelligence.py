"""Authenticated CommerceOS x402 export adapter + durable sample projection."""
import hashlib,hmac,json,sqlite3
from datetime import datetime,timezone
from decimal import Decimal
from statistics import median
from .intelligence_engine import verify,addr,EvidenceError
SCHEMA='PRAGMA journal_mode=WAL;\nCREATE TABLE IF NOT EXISTS intelligence_runs(id INTEGER PRIMARY KEY, digest TEXT UNIQUE NOT NULL, created_at TEXT NOT NULL);\nCREATE TABLE IF NOT EXISTS intelligence_jobs(job_id TEXT PRIMARY KEY, category TEXT NOT NULL, amount_atomic TEXT NOT NULL, tx_hash TEXT NOT NULL, log_index INTEGER NOT NULL, block_hash TEXT NOT NULL, evidence TEXT NOT NULL, run_id INTEGER NOT NULL, UNIQUE(tx_hash,log_index));\nCREATE TABLE IF NOT EXISTS intelligence_quarantine(id INTEGER PRIMARY KEY,run_id INTEGER NOT NULL,reason TEXT NOT NULL,record_hash TEXT NOT NULL);\n'
class Store:
    def __init__(self,path):
        if not path or path==':memory:':raise EvidenceError('Durable research path required')
        self.path=path
    def connect(self):return sqlite3.connect(self.path,timeout=10)
    def migrate(self):
        with self.connect() as db:db.executescript(SCHEMA)
    def save(self,digest,good,bad):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute('SELECT 1 FROM intelligence_runs WHERE digest=?',(digest,)).fetchone():return {'replayed':True}
            run=db.execute('INSERT INTO intelligence_runs(digest,created_at) VALUES(?,?)',(digest,datetime.now(timezone.utc).isoformat())).lastrowid
            count=0
            for r,block in good:
                try:
                    db.execute('INSERT INTO intelligence_jobs VALUES(?,?,?,?,?,?,?,?)',(r['job_id'],r['category'],str(r['service_atomic']),r['tx_hash'].lower(),r['log_index'],block,json.dumps(r),run));count+=1
                except sqlite3.IntegrityError:bad.append(('Duplicate job or settlement',hashlib.sha256(json.dumps(r,sort_keys=True).encode()).hexdigest()))
            for reason,d in bad:db.execute('INSERT INTO intelligence_quarantine(run_id,reason,record_hash) VALUES(?,?,?)',(run,reason,d))
            return {'replayed':False,'verified':count,'quarantined':len(bad)}
    def report(self):
        with self.connect() as db:
            records=db.execute('SELECT category,amount_atomic FROM intelligence_jobs').fetchall()
            last=db.execute('SELECT created_at FROM intelligence_runs ORDER BY id DESC LIMIT 1').fetchone()
            rejected=db.execute('SELECT count(*) FROM intelligence_quarantine').fetchone()[0]
        groups={}
        for cat,amount in records:groups.setdefault(cat,[]).append(Decimal(amount)/1000000)
        return {'scope':'CommerceOS x402 authenticated export sample; NOT market-wide demand','last_run':last[0] if last else None,'quarantined':rejected,'categories':[{'category':k,'completed_jobs':len(v),'gross_service_usdc':str(sum(v)),'mean_job_usdc':str(sum(v)/len(v)),'median_job_usdc':str(median(v))} for k,v in sorted(groups.items())],'warnings':['Historical verification; scheduled reorg revalidation not implemented','Single-instance SQLite candidate','Trusted exporter must authenticate acceptance and exclude principal/fee splits']}
class X402Adapter:
    def __init__(self,key):
        if not isinstance(key,bytes) or len(key)<32:raise EvidenceError('32-byte exporter key required')
        self.key=key
    def collect(self,raw,signature,rpc):
        if len(raw)>2000000 or not hmac.compare_digest(hmac.new(self.key,raw,hashlib.sha256).hexdigest(),signature):raise EvidenceError('Export authentication failed')
        data=json.loads(raw)
        if data.get('schema')!='commerceos-x402-fulfillment-v1' or data.get('environment')!='mainnet':raise EvidenceError('Unsupported export')
        records=data.get('records')
        if not isinstance(records,list) or len(records)>1000:raise EvidenceError('Batch limit')
        good=[];bad=[]
        for r in records:
            digest=hashlib.sha256(json.dumps(r,sort_keys=True).encode()).hexdigest()
            try:
                if r['status']!='buyer_accepted' or r['payment_kind']!='provider_service_release' or r['fee_split'] is not False or r['principal_atomic']!=0:raise EvidenceError('Incomplete/unreconciled fulfillment')
                if r['external'] is not True or addr(r['buyer'])==addr(r['provider']) or addr(r['accepted_by'])!=addr(r['buyer']):raise EvidenceError('Invalid buyer acceptance')
                if type(r['service_atomic']) is not int or r['service_atomic']<=0 or type(r['log_index']) is not int or r['log_index']<0:raise EvidenceError('Invalid amount/log')
                if not all(isinstance(r[k],str) and r[k].strip() for k in ['job_id','category','order_ref','acceptance_ref','payment_ref']):raise EvidenceError('Missing metadata')
                if len(r['artifact_sha256'])!=64:raise EvidenceError('Invalid artifact hash')
                int(r['artifact_sha256'],16)
                good.append((r,verify(r,rpc)))
            except (ValueError,KeyError,TypeError) as e:bad.append((str(e),digest))
        return hashlib.sha256(raw).hexdigest(),good,bad
