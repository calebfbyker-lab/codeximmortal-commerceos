"""Framework-independent bounded body/security-header middleware."""
import json
HEADERS={b'cache-control':b'no-store',b'x-content-type-options':b'nosniff',b'referrer-policy':b'no-referrer',b'content-security-policy':b"default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'"}
class OwnerSecurityMiddleware:
    def __init__(self,app,max_bytes=32768):
        self.app,self.max_bytes=app,max_bytes
    async def __call__(self,scope,receive,send):
        if scope['type']!='http':return await self.app(scope,receive,send)
        async def secured(message):
            if message['type']=='http.response.start':
                message=dict(message)
                message['headers']=[(k,v) for k,v in message.get('headers',[]) if k.lower() not in HEADERS]+list(HEADERS.items())
            await send(message)
        async def reject(status,detail):
            body=json.dumps({'detail':detail}).encode()
            await secured({'type':'http.response.start','status':status,'headers':[(b'content-type',b'application/json'),(b'content-length',str(len(body)).encode())]})
            await secured({'type':'http.response.body','body':body})
        protected=scope.get('path','').startswith('/api/admin/') or scope.get('path')=='/auth/logout'
        unsafe=scope.get('method','GET') not in ('GET','HEAD','OPTIONS')
        if not (protected and unsafe):return await self.app(scope,receive,secured)
        lengths=[v for k,v in scope.get('headers',[]) if k.lower()==b'content-length']
        if len(lengths)>1 or (lengths and (not lengths[0].isdigit() or len(lengths[0])>20)):
            return await reject(400,'Invalid Content-Length')
        declared=int(lengths[0]) if lengths else None
        if declared is not None and declared>self.max_bytes:return await reject(413,'Request too large')
        body=bytearray()
        while True:
            message=await receive()
            if message['type']=='http.disconnect':return
            if message['type']!='http.request':return await reject(400,'Invalid request stream')
            chunk=message.get('body',b'')
            if len(body)+len(chunk)>self.max_bytes:return await reject(413,'Request too large')
            body.extend(chunk)
            if not message.get('more_body',False):break
        if declared is not None and declared!=len(body):return await reject(400,'Content-Length mismatch')
        delivered=False
        async def replay():
            nonlocal delivered
            if not delivered:
                delivered=True
                return {'type':'http.request','body':bytes(body),'more_body':False}
            return await receive()
        await self.app(scope,replay,secured)
