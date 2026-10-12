import os
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from .auth import owner
from .policy import Action, Policy
from .postgres_store import PostgresStore

app = FastAPI(title='CommerceOS Admin API', version='0.2.0')


@app.middleware('http')
async def headers(request, call_next):
    response = await call_next(request)
    response.headers['Cache-Control'] = 'no-store'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Referrer-Policy'] = 'no-referrer'
    response.headers['Content-Security-Policy'] = "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'"
    return response


_store = PostgresStore(os.getenv('COMMERCEOS_DB', 'postgresql+asyncpg://postgres:postgres@localhost:5432/commerceos'))


def store():
    # Async PostgresStore is the production backend. The SQLite Store in store.py
    # remains for the dependency-free local test suite only.
    return _store


class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)


class ProposalIn(Strict):
    kind: str = Field(min_length=1, max_length=40)
    amount_minor: int = Field(default=0, ge=0, le=10**15)
    recipient: str = Field(default='', max_length=128)
    asset: str = Field(default='USDC', max_length=32)
    chain_id: int = Field(default=84532, gt=0)
    balance_minor: int = Field(default=0, ge=0, le=10**15)
    spent_minor: int = Field(default=0, ge=0, le=10**15)


class PolicyIn(Strict):
    version: int = Field(ge=1)
    expected_version: int = Field(ge=1)
    automation_enabled: bool
    per_transaction_minor: int = Field(ge=0, le=10**15)
    daily_minor: int = Field(ge=0, le=10**15)
    reserve_minor: int = Field(ge=0, le=10**15)
    recipients: list[str] = Field(max_length=50)
    assets: list[str] = Field(max_length=20)
    chains: list[int] = Field(max_length=20)


class DecisionIn(Strict):
    approved: bool


class FreezeIn(Strict):
    frozen: bool


@app.get('/health')
def health():
    return {'status': 'prototype', 'live_execution': False}


@app.get('/api/admin/state')
async def state(actor=Depends(owner), db=Depends(store)):
    return {
        'configuration': await db.config(),
        'audit_integrity': await db.integrity(),
        'live_execution': False,
        'proposals': await db.records('proposals'),
    }


@app.get('/api/admin/audit')
async def audit(actor=Depends(owner), db=Depends(store)):
    return await db.records('audit')


@app.put('/api/admin/policy')
async def policy(body: PolicyIn, actor=Depends(owner), db=Depends(store)):
    data = body.model_dump()
    expected = data.pop('expected_version')
    try:
        await db.configure(actor, Policy(**data), expected)
    except ValueError as e:
        raise HTTPException(409, str(e))
    return await db.config()


@app.post('/api/admin/freeze')
async def freeze(body: FreezeIn, actor=Depends(owner), db=Depends(store)):
    await db.freeze(actor, body.frozen)
    return await db.config()


@app.post('/api/admin/proposals')
async def propose(
    body: ProposalIn,
    x_idempotency_key: str = Header(min_length=1, max_length=128),
    actor=Depends(owner),
    db=Depends(store),
):
    data = body.model_dump()
    balance = data.pop('balance_minor')
    spent = data.pop('spent_minor')
    try:
        return await db.propose(actor, x_idempotency_key, Action(**data), balance, spent)
    except ValueError as e:
        raise HTTPException(409, str(e))


@app.post('/api/admin/proposals/{pid}/decision')
async def decide(pid: int, body: DecisionIn, actor=Depends(owner), db=Depends(store)):
    try:
        return await db.decide(actor, pid, body.approved)
    except ValueError as e:
        raise HTTPException(409, str(e))


web = Path(__file__).resolve().parent.parent.parent.parent.parent / 'admin'
if web.exists():
    app.mount('/assets', StaticFiles(directory=web), name='assets')


@app.get('/admin')
def admin_shell():
    if web.exists():
        return FileResponse(web / 'index.html')
    return {'error': 'admin ui not built'}
