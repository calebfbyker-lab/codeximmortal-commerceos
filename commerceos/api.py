import os
import time
from pathlib import Path
from fastapi import FastAPI, Depends, HTTPException, Header
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ConfigDict
from .auth import owner
from .store import Store
from .policy import Policy, Action

app = FastAPI(title='CommerceOS prototype', version='0.1.0')

RATE_LIMIT_PER_MINUTE = int(os.getenv('COMMERCEOS_RATE_LIMIT', '300'))
RATE_WINDOW_SECONDS = 60.0
_hits: dict[str, tuple[float, int]] = {}

@app.middleware('http')
async def rate_limit(request, call_next):
    if request.url.path != '/health':
        client_ip = request.client.host if request.client else 'unknown'
        now = time.monotonic()
        window_start, count = _hits.get(client_ip, (now, 0))
        if now - window_start >= RATE_WINDOW_SECONDS:
            window_start, count = now, 0
        if count >= RATE_LIMIT_PER_MINUTE:
            return JSONResponse({'detail': 'rate limit exceeded'}, status_code=429, headers={'Retry-After': '60'})
        _hits[client_ip] = (window_start, count + 1)
    return await call_next(request)

@app.middleware('http')
async def headers(request, call_next):
    response = await call_next(request)
    response.headers['Cache-Control'] = 'no-store'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Referrer-Policy'] = 'no-referrer'
    response.headers['Content-Security-Policy'] = "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'"
    return response

_store = None

def store():
    global _store
    if _store is None:
        _store = Store(os.getenv('COMMERCEOS_DB', './commerceos.db'))
    return _store

class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)

class ProposalIn(Strict):
    kind: str = Field(min_length=1,max_length=40)
    amount_minor: int = Field(default=0,ge=0,le=10**15)
    recipient: str = Field(default='',max_length=128)
    asset: str = Field(default='USDC',max_length=32)
    chain_id: int = Field(default=84532,gt=0)
    balance_minor: int = Field(default=0,ge=0,le=10**15)
    spent_minor: int = Field(default=0,ge=0,le=10**15)

class PolicyIn(Strict):
    version: int = Field(ge=1)
    expected_version: int = Field(ge=1)
    automation_enabled: bool
    per_transaction_minor: int = Field(ge=0,le=10**15)
    daily_minor: int = Field(ge=0,le=10**15)
    reserve_minor: int = Field(ge=0,le=10**15)
    recipients: list[str] = Field(max_length=50)
    assets: list[str] = Field(max_length=20)
    chains: list[int] = Field(max_length=20)

class DecisionIn(Strict):
    approved: bool

class FreezeIn(Strict):
    frozen: bool

@app.get('/health')
def health():
    return {'status':'prototype','live_execution':False}

@app.get('/api/admin/state')
def state(actor=Depends(owner), db=Depends(store)):
    return {'configuration':db.config(),'audit_integrity':db.integrity(),'live_execution':False,'proposals':db.records('proposals')}

@app.get('/api/admin/audit')
def audit(actor=Depends(owner), db=Depends(store)):
    return db.records('audit')

@app.put('/api/admin/policy')
def policy(body:PolicyIn, actor=Depends(owner), db=Depends(store)):
    data=body.model_dump(); expected=data.pop('expected_version')
    try:
        db.configure(actor,Policy(**data),expected)
    except ValueError as e:
        raise HTTPException(409,str(e))
    return db.config()

@app.post('/api/admin/freeze')
def freeze(body:FreezeIn, actor=Depends(owner), db=Depends(store)):
    db.freeze(actor,body.frozen)
    return db.config()

@app.post('/api/admin/proposals')
def propose(body:ProposalIn, x_idempotency_key:str=Header(min_length=1,max_length=128), actor=Depends(owner), db=Depends(store)):
    data=body.model_dump(); balance=data.pop('balance_minor'); spent=data.pop('spent_minor')
    try:
        return db.propose(actor,x_idempotency_key,Action(**data),balance,spent)
    except ValueError as e:
        raise HTTPException(409,str(e))

@app.post('/api/admin/proposals/{pid}/decision')
def decide(pid:int, body:DecisionIn, actor=Depends(owner), db=Depends(store)):
    try:
        return db.decide(actor,pid,body.approved)
    except ValueError as e:
        raise HTTPException(409,str(e))

web=Path(__file__).resolve().parent.parent/'admin'
app.mount('/assets',StaticFiles(directory=web),name='assets')
@app.get('/admin')
def admin_shell():
    # Only the non-sensitive shell is public. Every API route checks verified owner identity.
    return FileResponse(web/'index.html')
