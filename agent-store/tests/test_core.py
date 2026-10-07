import unittest
from agentstore.core import atomic_usdc,floor_price,validate_input,digest,receipt_payload
class Tests(unittest.TestCase):
 def test_units(self):self.assertEqual(atomic_usdc('0.01'),'10000')
 def test_precision(self):
  with self.assertRaises(ValueError):atomic_usdc('0.0000001')
 def test_bad_price(self):
  with self.assertRaises(ValueError):atomic_usdc('NaN')
 def test_floor(self):self.assertEqual(str(floor_price('0.002','0.001','0','0.5')),'0.006')
 def test_hash(self):self.assertEqual(digest({'b':2,'a':1}),digest({'a':1,'b':2}))
 def test_remote_ref(self):
  with self.assertRaises(ValueError):validate_input({'data':{},'schema':{'$ref':'https://example.com'}})
 def test_bound(self):
  with self.assertRaises(ValueError):validate_input({'data':'x'*17000,'schema':{}})
 def test_good(self):self.assertEqual(validate_input({'data':1,'schema':{'type':'integer'}})['data'],1)
 def test_receipt_honesty(self):self.assertEqual(receipt_payload({}, {},'k')['payment_evidence'],'not_attested_by_this_receipt')
if __name__=='__main__':unittest.main()
