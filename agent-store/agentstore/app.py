import os, json
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from jsonschema import Draft202012Validator
from .core import OFFERS,validate_input,receipt_payload,digest
from .trust import sign,public_hex

app=FastAPI(title='CommerceOS Agent Store starter',version='0.1.0')
enabled=os.getenv('X402_TESTNET_ENABLED')=='1'
if enabled:
    from .payments import install
    install(app)

# Added after payment middleware so malformed/oversized requests are rejected first.
@app.middleware('http')
async def preflight(request:Request,call_next):
    if request.url.path=='/api/validate' and request.method=='POST':
        if not enabled:return JSONResponse({'detail':'testnet payment configuration disabled'},status_code=503)
        raw=bytearray()
        async for chunk in request.stream():
            raw.extend(chunk)
            if len(raw)>16384:return JSONResponse({'detail':'input too large'},status_code=413)
        try:
            value=validate_input(json.loads(raw))
            Draft202012Validator.check_schema(value['schema'])
        except Exception:
            return JSONResponse({'detail':'invalid or unsupported bounded schema input'},status_code=422)
        request._body=bytes(raw)
    return await call_next(request)

@app.get('/health')
def health():return {'mode':'testnet' if enabled else 'disabled','production_ready':False}

@app.get('/api/offers')
def offers():return {'version':'0.1.0','offers':OFFERS,'network':'eip155:84532','testnet_enabled':enabled}

@app.get('/api/trust')
def trust():
    secret=os.getenv('RECEIPT_KEY_HEX','')
    return {'key_id':os.getenv('RECEIPT_KEY_ID','receipt-v1'),'public_key_hex':public_hex(secret) if secret else None,'algorithm':'Ed25519','trust':'Pin independently; a key from this endpoint alone is not independent trust.'}

@app.get('/.well-known/agent-card.json')
def card():
    if os.getenv('A2A_CONFORMANCE_APPROVED')!='1':
        raise HTTPException(503,'A2A transport not implemented; draft template only')
    raise HTTPException(503,'Implement SDK A2A transport and conformance validation before publishing')

@app.post('/api/validate')
async def validate(request:Request):
    body=validate_input(await request.json())
    validator=Draft202012Validator(body['schema'])
    errors=[]
    for e in validator.iter_errors(body['data']):
        errors.append({'path':list(e.absolute_path),'rule':e.validator})
        if len(errors)>=50:break
    result={'valid':not errors,'errors':errors,'error_limit':50,'engine':'jsonschema-draft-2020-12'}
    payload=receipt_payload(body,result,os.getenv('RECEIPT_KEY_ID','receipt-v1'))
    return {'result':result,'receipt':sign(payload,os.environ['RECEIPT_KEY_HEX'])}
