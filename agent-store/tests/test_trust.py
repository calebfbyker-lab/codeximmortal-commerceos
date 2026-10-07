import unittest
try:
 from agentstore.trust import sign,verify,public_hex
 AVAILABLE=True
except ImportError:AVAILABLE=False
@unittest.skipUnless(AVAILABLE,'cryptography not installed')
class TrustTests(unittest.TestCase):
 def test_signed_artifact(self):
  from agentstore.core import receipt_payload
  secret='11'*32;result={'valid':True}
  env=sign(receipt_payload({},result,'k'),secret)
  self.assertTrue(verify(env,result,public_hex(secret)))
  with self.assertRaises(ValueError):verify(env,{'valid':False},public_hex(secret))
 def test_wrong_signer(self):
  from agentstore.core import receipt_payload
  env=sign(receipt_payload({}, {},'k'),'11'*32)
  with self.assertRaises(Exception):verify(env,{},public_hex('22'*32))
