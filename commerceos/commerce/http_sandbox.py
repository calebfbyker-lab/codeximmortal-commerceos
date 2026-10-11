"""Authenticated sandbox ASGI adapter. Explicit construction, no default app.
No live payment, checkout-provider, token-minting or worker-dispatch HTTP route.
Serve behind HTTPS except local isolated tests; never put bearer tokens in URLs.
"""
import asyncio
import hashlib
import json
import math
import re
import secrets
from .errors import Conflict, Denied, Invalid, NotFound
from .service import _ident, canonical

class Unauthorized(Exception):pass
class SandboxAuth:
    def __init__(self,repo,clock):self.repo,self.clock=repo,clock
    def issue(self,subject,role='buyer',ttl=3600):
        _ident(subject,'subject')
        if role not in ('buyer','payment_ingest') or type(ttl) not in (int,float) or not math.isfinite(ttl) or not 0<ttl<=3600:raise Invalid('invalid grant')
        token=secrets.token_urlsafe(32);key=hashlib.sha256(token.encode()).hexdigest()
        with self.repo.tx() as tx:tx.insert('sandbox_access',key,{'subject':subject,'role':role,'expires_at':self.clock()+ttl,'revoked':False})
        return token
    def revoke(self,token):
        key=hashlib.sha256(token.encode()).hexdigest()
        with self.repo.tx() as tx:
            row=tx.get('sandbox_access',key)
            if row:row['revoked']=True;tx.update('sandbox_access',key,row)
    def verify(self,authorization):
        if not isinstance(authorization,str) or not authorization.startswith('Bearer '):raise Unauthorized()
        token=authorization[7:]
        if not 20<=len(token)<=256:raise Unauthorized()
        with self.repo.tx() as tx:row=tx.get('sandbox_access',hashlib.sha256(token.encode()).hexdigest())
        if not row or row['revoked'] or self.clock()>=row['expires_at']:raise Unauthorized()
        return row

def unique_object(pairs):
    obj={}
    for k,v in pairs:
        if k in obj:raise Invalid('duplicate JSON field')
        obj[k]=v
    return obj
class SandboxCommerceHTTP:
    def __init__(self,service,auth,max_body=2100000):
        service._sandbox();self.service,self.auth,self.max_body=service,auth,max_body
    def dispatch(self,principal,method,path,body,key):
        self.service._sandbox();role=principal['role'];buyer=principal['subject']
        if path=='/v1/sandbox/payment-events' and method=='POST':
            if role!='payment_ingest':raise Denied('payment ingest role required')
            return 200,self.service.apply_payment(body)
        if role!='buyer':raise Denied('buyer role required')
        if path=='/v1/quotes' and method=='POST':
            if set(body)!={'sku','input'}:raise Invalid('invalid quote fields')
            return 200,self.service.create_quote(buyer,body['sku'],body['input'],key)
        if path=='/v1/orders' and method=='POST':
            if set(body)!={'quote_id'}:raise Invalid('invalid order fields')
            return 200,self.service.create_order(buyer,body['quote_id'],key)
        match=re.fullmatch(r'/v1/orders/([A-Za-z0-9._:-]+)(/result)?',path)
        if match and method=='GET':
            return 200,self.service.get_result(buyer,match[1]) if match[2] else self.service.get_order(buyer,match[1])
        raise NotFound('route not found')
    async def __call__(self,scope,receive,send):
        if scope['type']=='lifespan':
            while True:
                event=await receive()
                if event['type']=='lifespan.startup':await send({'type':'lifespan.startup.complete'})
                elif event['type']=='lifespan.shutdown':await send({'type':'lifespan.shutdown.complete'});return
        if scope['type']!='http':return
        async def respond(status,data):
            raw=canonical(data).encode()
            headers=[(b'content-type',b'application/json'),(b'content-length',str(len(raw)).encode()),(b'cache-control',b'no-store'),(b'x-content-type-options',b'nosniff'),(b'referrer-policy',b'no-referrer')]
            if status==401:headers.append((b'www-authenticate',b'Bearer'))
            await send({'type':'http.response.start','status':status,'headers':headers});await send({'type':'http.response.body','body':raw})
        try:
            self.service._sandbox();headers={}
            for k,v in scope.get('headers',[]):
                name=k.decode('latin1').lower()
                if name in ('authorization','x-idempotency-key','content-length') and name in headers:raise Invalid('duplicate header')
                headers[name]=v.decode('latin1')
            principal=await asyncio.to_thread(self.auth.verify,headers.get('authorization',''))
            method=scope.get('method','GET');body={}
            if method=='POST':
                if headers.get('content-type','').split(';')[0].strip().lower()!='application/json':raise Invalid('JSON required')
                declared=headers.get('content-length')
                if declared is not None and (not declared.isdecimal() or len(declared)>20):raise Invalid('invalid length')
                if declared is not None and int(declared)>self.max_body:return await respond(413,{'error':'body_too_large'})
                raw=bytearray()
                while True:
                    event=await receive()
                    if event['type']=='http.disconnect':return
                    if event['type']!='http.request':raise Invalid('invalid stream')
                    chunk=event.get('body',b'')
                    if len(raw)+len(chunk)>self.max_body:return await respond(413,{'error':'body_too_large'})
                    raw.extend(chunk)
                    if not event.get('more_body',False):break
                if declared is not None and int(declared)!=len(raw):raise Invalid('length mismatch')
                try:body=json.loads(raw,object_pairs_hook=unique_object,parse_constant=lambda value:(_ for _ in ()).throw(Invalid('nonfinite JSON')))
                except (ValueError,UnicodeError,RecursionError):raise Invalid('malformed JSON')
                if not isinstance(body,dict):raise Invalid('object required')
            status,data=await asyncio.to_thread(self.dispatch,principal,method,scope.get('path',''),body,headers.get('x-idempotency-key',''))
            await respond(status,data)
        except Unauthorized:await respond(401,{'error':'authentication_required'})
        except NotFound:await respond(404,{'error':'not_found'})
        except Denied:await respond(403,{'error':'denied'})
        except Conflict:await respond(409,{'error':'conflict'})
        except Invalid:await respond(400,{'error':'invalid'})
        except Exception:await respond(500,{'error':'internal_error'})
