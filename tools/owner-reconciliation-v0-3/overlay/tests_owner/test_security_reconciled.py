import unittest
from commerceos.owner_security import OwnerSecurityMiddleware,HEADERS
class SecurityTests(unittest.IsolatedAsyncioTestCase):
    async def invoke(self,chunks,headers=(),path='/api/admin/freeze',method='POST'):
        pending=[{'type':'http.request','body':b,'more_body':i<len(chunks)-1} for i,b in enumerate(chunks)]
        output=[];self.called=False;self.body=None
        async def receive():return pending.pop(0) if pending else {'type':'http.disconnect'}
        async def send(message):output.append(message)
        async def app(scope,receive,send):
            self.called=True;self.body=(await receive()).get('body')
            await send({'type':'http.response.start','status':200,'headers':[(b'cache-control',b'public')]})
            await send({'type':'http.response.body','body':b'ok'})
        await OwnerSecurityMiddleware(app,8)({'type':'http','path':path,'method':method,'headers':list(headers)},receive,send)
        return output
    async def test_unframed_oversize(self):
        r=await self.invoke([b'12345',b'6789']);self.assertEqual(r[0]['status'],413);self.assertFalse(self.called)
    async def test_chunked_small(self):
        r=await self.invoke([b'12',b'34']);self.assertEqual(r[0]['status'],200);self.assertEqual(self.body,b'1234')
    async def test_exact_limit(self):self.assertEqual((await self.invoke([b'12345678']))[0]['status'],200)
    async def test_declared_oversize(self):self.assertEqual((await self.invoke([b''],[(b'content-length',b'9')]))[0]['status'],413)
    async def test_invalid_length(self):self.assertEqual((await self.invoke([b''],[(b'content-length',b'-1')]))[0]['status'],400)
    async def test_duplicate_length(self):self.assertEqual((await self.invoke([b''],[(b'content-length',b'0'),(b'content-length',b'0')]))[0]['status'],400)
    async def test_mismatch(self):self.assertEqual((await self.invoke([b'12'],[(b'content-length',b'1')]))[0]['status'],400)
    async def test_error_headers(self):
        h=dict((await self.invoke([b'123456789']))[0]['headers'])
        for key,value in HEADERS.items():self.assertEqual(h[key],value)
    async def test_success_headers(self):self.assertEqual(dict((await self.invoke([b'12']))[0]['headers'])[b'cache-control'],b'no-store')
    async def test_logout_limit(self):self.assertEqual((await self.invoke([b'123456789'],path='/auth/logout'))[0]['status'],413)
    async def test_disconnect(self):self.assertEqual(await self.invoke([]),[]);self.assertFalse(self.called)
    async def test_get(self):self.assertEqual((await self.invoke([b'123456789'],method='GET'))[0]['status'],200)
