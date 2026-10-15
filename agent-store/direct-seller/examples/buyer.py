"""No-spend REST smoke test; does not verify JWS or submit payment credentials."""
import json, os, secrets, urllib.request, urllib.error
origin=os.environ.get('SELLER_ORIGIN','http://localhost:4242').rstrip('/')
if origin not in ('http://localhost:4242','http://127.0.0.1:4242'): raise SystemExit('Use local default sandbox')
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a,**k): return None
client=urllib.request.build_opener(NoRedirect)
def call(path,body=None,headers=None):
    req=urllib.request.Request(origin+path,data=None if body is None else json.dumps(body).encode(),headers={'Content-Type':'application/json',**(headers or {})})
    try:
        with client.open(req,timeout=15) as r: return r.status,r.read()
    except urllib.error.HTTPError as e: return e.code,e.read()
token=secrets.token_urlsafe(32); key=secrets.token_urlsafe(24)
h={'Authorization':'Bearer '+token,'Idempotency-Key':key}
x={'input':{'schema':{'type':'object','properties':{'name':{'type':'string'}},'required':['name'],'additionalProperties':False},'sample':{'name':'CommerceOS'}},'max_amount_minor':100}
status,raw=call('/.well-known/agent.json');assert status==200 and json.loads(raw)['environment']=='sandbox'
status,raw=call('/v1/quotes',x,h);assert status==200
quote=json.loads(raw);id=quote['quote']['order_id'];path='/v1/orders/'+id
assert quote['quote']['amount_minor']==100 and quote['quote']['environment']=='sandbox'
status,raw=call('/v1/quotes',x,h);assert status==200 and json.loads(raw)==quote
status,_=call(path+'/artifact',headers=h);assert status==409
status,_=call(path,headers={'Authorization':'Bearer '+secrets.token_urlsafe(32)});assert status==400
status,_=call('/v1/quotes',{**x,'max_amount_minor':99},{**h,'Idempotency-Key':secrets.token_urlsafe(24)});assert status==400
status,_=call(path+'/pay',{}, {'X-Order-Token':token});assert status==402
fd=os.open('buyer-state.json',os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
with os.fdopen(fd,'w') as f: json.dump({'order_token':token,'quote':quote,'request_key':key},f,indent=2)
print(json.dumps({'discovery_quote_replay_access_budget_and_402':'passed','payment_submitted':False,'order_id':id}))
