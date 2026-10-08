import unittest,tempfile,os,sqlite3
from commerceos.auth_core import AuthDB,AuthError,validate_claims,validate_origin,digest

class AuthTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.now=1000;self.db=AuthDB(os.path.join(self.tmp.name,'auth.db'),lambda:self.now)
 def tearDown(self):self.tmp.cleanup()
 def claims(self):return {'iss':'https://accounts.google.com','aud':'client','sub':'owner','exp':2000,'iat':900,'nonce':'n'}
 def error(self,status,fn):
  with self.assertRaises(AuthError) as e:fn()
  self.assertEqual(e.exception.status,status)
 def test_origin(self):self.assertEqual(validate_origin('https://owner.example/','https://owner.example/auth/google/callback'),'https://owner.example')
 def test_http_origin(self):self.error(503,lambda:validate_origin('http://x','http://x/auth/google/callback'))
 def test_callback(self):self.error(503,lambda:validate_origin('https://x','https://evil/auth/google/callback'))
 def test_origin_credentials(self):self.error(503,lambda:validate_origin('https://u:p@x','https://u:p@x/auth/google/callback'))
 def test_valid_claims(self):self.assertEqual(validate_claims(self.claims(),'client','owner','n',1000),'owner')
 def test_intruder(self):self.error(403,lambda:validate_claims({**self.claims(),'sub':'intruder'},'client','owner','n',1000))
 def test_bad_issuer(self):self.error(401,lambda:validate_claims({**self.claims(),'iss':'evil'},'client','owner','n',1000))
 def test_bad_audience(self):self.error(401,lambda:validate_claims(self.claims(),'other','owner','n',1000))
 def test_bad_nonce(self):self.error(401,lambda:validate_claims(self.claims(),'client','owner','other',1000))
 def test_expired(self):self.error(401,lambda:validate_claims({**self.claims(),'exp':1000},'client','owner','n',1000))
 def test_future(self):self.error(401,lambda:validate_claims({**self.claims(),'iat':2000},'client','owner','n',1000))
 def test_multi_audience(self):self.error(401,lambda:validate_claims({**self.claims(),'aud':['client','other']},'client','owner','n',1000))
 def test_azp(self):self.error(401,lambda:validate_claims({**self.claims(),'azp':'other'},'client','owner','n',1000))
 def test_attempt(self):
  s,b,n,v=self.db.issue_attempt();self.assertEqual(self.db.consume_attempt(s,b)['nonce'],n)
  self.error(400,lambda:self.db.consume_attempt(s,b))
 def test_wrong_browser(self):
  s,b,_,_=self.db.issue_attempt();self.error(400,lambda:self.db.consume_attempt(s,'other'))
  self.db.consume_attempt(s,b)
 def test_expired_attempt(self):
  s,b,_,_=self.db.issue_attempt();self.now+=301;self.error(400,lambda:self.db.consume_attempt(s,b))
 def test_replaced_attempt(self):
  s,b,_,_=self.db.issue_attempt();self.db.issue_attempt(b);self.error(400,lambda:self.db.consume_attempt(s,b))
 def test_session(self):
  sid,csrf=self.db.issue_session('owner');self.assertEqual(self.db.session(sid,'owner')['csrf'],csrf)
 def test_sid_hashed(self):
  sid,_=self.db.issue_session('owner')
  with self.db.connection() as c:self.assertEqual(c.execute('SELECT id_hash FROM auth_sessions').fetchone()[0],digest(sid))
 def test_wrong_owner_session(self):
  sid,_=self.db.issue_session('owner');self.error(401,lambda:self.db.session(sid,'other'))
 def test_rotation(self):
  sid,_=self.db.issue_session('owner');new,_=self.db.issue_session('owner',sid)
  self.error(401,lambda:self.db.session(sid,'owner'));self.db.session(new,'owner')
 def test_idle(self):
  sid,_=self.db.issue_session('owner');self.now+=900;self.error(401,lambda:self.db.session(sid,'owner'))
 def test_absolute(self):
  sid,_=self.db.issue_session('owner')
  for _ in range(7):self.now+=450;self.db.session(sid,'owner')
  self.now=4600;self.error(401,lambda:self.db.session(sid,'owner'))
 def test_csrf(self):
  sid,csrf=self.db.issue_session('owner');self.db.session(sid,'owner','POST','https://x','https://x',csrf)
  self.error(403,lambda:self.db.session(sid,'owner','PUT','https://x','https://x','bad'))
 def test_wrong_origin(self):
  sid,csrf=self.db.issue_session('owner');self.error(403,lambda:self.db.session(sid,'owner','POST','https://evil','https://x',csrf))
 def test_logout(self):
  sid,_=self.db.issue_session('owner');self.db.revoke(sid);self.error(401,lambda:self.db.session(sid,'owner'))
 def test_revoke_all(self):
  sid,_=self.db.issue_session('owner');s,b,_,_=self.db.issue_attempt();self.db.revoke_all()
  self.error(401,lambda:self.db.session(sid,'owner'));self.error(400,lambda:self.db.consume_attempt(s,b))
 def test_rate_limit(self):
  self.db.limit('x',1,10);self.error(429,lambda:self.db.limit('x',1,10));self.now+=11;self.db.limit('x',1,10)
 def test_audit(self):
  self.db.event('login_success','owner');self.assertEqual(self.db.events()[0]['event'],'login_success')
if __name__=='__main__':unittest.main()
