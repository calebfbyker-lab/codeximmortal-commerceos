import csv
import io
import os
from pathlib import Path
from fastapi import FastAPI,Depends,Request,HTTPException,Query,Header
from fastapi.responses import FileResponse,JSONResponse,RedirectResponse,Response
from pydantic import BaseModel,Field,ConfigDict
from .auth import owner,router,database
from .auth_core import AuthError
from .store import Store
from .policy import Policy,Action

app=FastAPI(title='CommerceOS owner console',version='0.2.0-local')
app.include_router(router)
web=Path(__file__).resolve().parent.parent/'admin'

@app.exception_handler(AuthError)
async def auth_error(request,error):
    if error.status==401 and (request.url.path=='/admin' or request.url.path.startswith('/assets/')):
        return RedirectResponse('/login',303)
    return JSONResponse({'detail':error.message},status_code=error.status)

@app.middleware('http')
async def security(request,call_next):
    if request.method not in ('GET','HEAD','OPTIONS') and request.url.path.startswith('/api/admin/'):
        length=request.headers.get('content-length','')
        if length and (not length.isdigit() or int(length)>32768):return JSONResponse({'detail':'Request too large'},413)
    r=await call_next(request)
    r.headers['Cache-Control']='no-store';r.headers['X-Content-Type-Options']='nosniff'
    r.headers['Referrer-Policy']='no-referrer'
    r.headers['Content-Security-Policy']="default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'"
    return r

def store():return Store(os.getenv('COMMERCEOS_DB','./commerceos.db'))

class Strict(BaseModel):model_config=ConfigDict(extra='forbid',strict=True)
class Freeze(Strict):frozen:bool
class Decision(Strict):approved:bool
class Proposal(Strict):
    kind:str=Field(min_length=1,max_length=40)
    amount_minor:int=Field(default=0,ge=0,le=10**15)
    recipient:str=Field(default='',max_length=128)
    asset:str=Field(default='USDC',max_length=32)
    chain_id:int=Field(default=84532,gt=0)
    balance_minor:int=Field(default=0,ge=0,le=10**15)
    spent_minor:int=Field(default=0,ge=0,le=10**15)
class PolicyIn(Strict):
    version:int=Field(ge=1)
    expected_version:int=Field(ge=1)
    automation_enabled:bool
    per_transaction_minor:int=Field(ge=0,le=10**15)
    daily_minor:int=Field(ge=0,le=10**15)
    reserve_minor:int=Field(ge=0,le=10**15)
    recipients:list[str]=Field(max_length=50)
    assets:list[str]=Field(min_length=1,max_length=20)
    chains:list[int]=Field(min_length=1,max_length=20)

@app.get('/health')
def health():return {'status':'owner-console-prototype','live_execution':False}
@app.get('/login')
def login():return FileResponse(web/'login.html')
@app.get('/login.css')
def login_style():return FileResponse(web/'login.css')
@app.get('/admin')
def shell(actor=Depends(owner)):return FileResponse(web/'index.html')
@app.get('/assets/{filename}')
def asset(filename:str,actor=Depends(owner)):
    if filename not in ('app.js','style.css'):raise HTTPException(404,'Not found')
    return FileResponse(web/filename)

@app.get('/api/admin/state')
def state(actor=Depends(owner),db=Depends(store)):
    return {'configuration':db.config(),'audit_integrity':db.integrity(),'live_execution':False,'proposals':db.records('proposals'),'financial_integration':'not_connected','agent_store_control':'not_connected'}
@app.get('/api/admin/setup')
def setup(actor=Depends(owner)):
    return {'configured':{k:bool(os.getenv(k)) for k in ('GOOGLE_CLIENT_ID','GOOGLE_CLIENT_SECRET','GOOGLE_REDIRECT_URI','OWNER_GOOGLE_SUB','PUBLIC_ORIGIN','COMMERCEOS_DB')},'mfa_enforced':False,'live_financial_execution':False,'single_instance':True}
@app.put('/api/admin/policy')
def policy(body:PolicyIn,actor=Depends(owner),db=Depends(store)):
    data=body.model_dump();expected=data.pop('expected_version')
    try:db.configure(actor,Policy(**data),expected)
    except ValueError as e:raise HTTPException(409,str(e))
    return db.config()
@app.post('/api/admin/freeze')
def freeze(body:Freeze,actor=Depends(owner),db=Depends(store)):
    db.freeze(actor,body.frozen);return db.config()
@app.post('/api/admin/proposals')
def propose(body:Proposal,x_idempotency_key:str=Header(min_length=1,max_length=128),actor=Depends(owner),db=Depends(store)):
    data=body.model_dump();balance=data.pop('balance_minor');spent=data.pop('spent_minor')
    try:return db.propose(actor,x_idempotency_key,Action(**data),balance,spent)
    except ValueError as e:raise HTTPException(409,str(e))
@app.post('/api/admin/proposals/{pid}/decision')
def decide(pid:int,body:Decision,actor=Depends(owner),db=Depends(store)):
    try:return db.decide(actor,pid,body.approved)
    except ValueError as e:raise HTTPException(409,str(e))

@app.get('/api/admin/audit')
def audit(limit:int=Query(50,ge=1,le=100),offset:int=Query(0,ge=0),actor=Depends(owner),db=Depends(store)):
    with db.tx() as c:
        rows=[dict(r) for r in c.execute('SELECT * FROM audit ORDER BY id DESC LIMIT ? OFFSET ?',(limit,offset))]
    return rows

@app.get('/api/admin/audit/export')
def export(limit:int=Query(100,ge=1,le=1000),offset:int=Query(0,ge=0),actor=Depends(owner),db=Depends(store)):
    with db.tx() as c:rows=[dict(r) for r in c.execute('SELECT * FROM audit ORDER BY id DESC LIMIT ? OFFSET ?',(limit,offset))]
    out=io.StringIO();writer=csv.writer(out);writer.writerow(['id','body','previous','digest'])
    for row in rows:
        values=[]
        for key in ('id','body','previous','digest'):
            value=str(row[key])
            if value.lstrip().startswith(('=','+','-','@','\t','\r','\n')):value="'"+value
            values.append(value)
        writer.writerow(values)
    return Response(out.getvalue(),media_type='text/csv',headers={'Content-Disposition':'attachment; filename="commerceos-audit.csv"'})
@app.get('/api/admin/auth-events')
def auth_events(limit:int=Query(50,ge=1,le=100),offset:int=Query(0,ge=0),actor=Depends(owner)):
    return database().events(limit,offset)
