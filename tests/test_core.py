import unittest, tempfile, os
from dataclasses import replace
from commerceos.policy import Policy, Action, Decision, evaluate, distributable
from commerceos.store import Store

class CoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.db=Store(os.path.join(self.tmp.name,'db.sqlite'))
    def tearDown(self): self.tmp.cleanup()
    def test_default_no_execution(self):
        d,_=evaluate(Policy(),Action('treasury_sweep',1000,'x'),balance_minor=200000,spent_minor=0,frozen=False)
        self.assertEqual(d,Decision.APPROVAL)
    def test_envelope(self):
        p=replace(Policy(),automation_enabled=True,recipients=('x',))
        d,_=evaluate(p,Action('treasury_sweep',1000,'x'),balance_minor=200000,spent_minor=0,frozen=False)
        self.assertEqual(d,Decision.SIMULATE)
    def test_reserve(self):
        p=replace(Policy(),automation_enabled=True,recipients=('x',))
        self.assertEqual(evaluate(p,Action('treasury_sweep',1000,'x'),balance_minor=100000,spent_minor=0,frozen=False)[0],Decision.DENY)
    def test_caps(self):
        p=replace(Policy(),automation_enabled=True,recipients=('x',))
        self.assertEqual(evaluate(p,Action('conversion',10001,'x'),balance_minor=200000,spent_minor=0,frozen=False)[0],Decision.APPROVAL)
    def test_bad_chain(self):
        self.assertEqual(evaluate(Policy(),Action('conversion',100,'x',chain_id=1),balance_minor=200000,spent_minor=0,frozen=False)[0],Decision.DENY)
    def test_unknown(self):
        self.assertEqual(evaluate(Policy(),Action('trade'),balance_minor=0,spent_minor=0,frozen=False)[0],Decision.DENY)
    def test_freeze(self):
        self.assertEqual(evaluate(Policy(),Action('payout'),balance_minor=0,spent_minor=0,frozen=True)[0],Decision.DENY)
    def test_idempotency(self):
        self.db.attest('owner','USDC',84532,200000)
        a=Action('payout',100,'x');one=self.db.propose('owner','key',a)
        self.assertEqual(one,self.db.propose('owner','key',a))
        with self.assertRaises(ValueError):self.db.propose('owner','key',Action('payout',101,'x'))
    def test_approval_no_execution(self):
        self.db.attest('owner','USDC',84532,200000)
        p=self.db.propose('owner','k',Action('payout',100,'x'))
        self.assertFalse(self.db.decide('owner',p['id'],True)['executed'])
        with self.assertRaises(ValueError):self.db.decide('owner',p['id'],True)
    def test_policy_conflict(self):
        with self.assertRaises(ValueError):self.db.configure('owner',Policy(version=3),1)
        self.db.configure('owner',Policy(version=2),1)
        with self.assertRaises(ValueError):self.db.configure('owner',Policy(version=2),1)
    def test_stale_approval(self):
        self.db.attest('owner','USDC',84532,200000)
        p=self.db.propose('owner','k',Action('payout',100,'x'))
        self.db.configure('owner',Policy(version=2),1)
        with self.assertRaises(ValueError):self.db.decide('owner',p['id'],True)
    def test_audit(self):
        self.db.freeze('owner',True);self.assertTrue(self.db.integrity())
        with self.db.tx() as c:c.execute("UPDATE audit SET body='tampered' WHERE id=1")
        self.assertFalse(self.db.integrity())
    def test_distribution(self):self.assertEqual(distributable(10000,1000,2000,3000),4000)
    def test_negative(self):
        with self.assertRaises(ValueError):distributable(-1,0,0,0)
    def test_treasury_mirror(self):
        self.db.attest('owner','USDC',8453,100000)
        self.assertEqual(self.db.treasury('USDC',8453),100000)
        self.db.attest('owner','USD',0,0)
        self.assertEqual(self.db.record_rail_credit('stripe','USD',0,5000,'stripe:pi_1'),'credited')
        self.assertEqual(self.db.record_rail_credit('stripe','USD',0,5000,'stripe:pi_1'),'duplicate')
        self.assertEqual(self.db.treasury('USD',0),5000)
        self.assertIsNone(self.db.treasury('ETH',8453))
        self.assertTrue(self.db.integrity())
    def test_no_attestation_denied(self):
        p=self.db.propose('owner','k',Action('treasury_sweep',1000,'x'))
        self.assertEqual(p['status'],'denied');self.assertEqual(p['reason'],'no server-attested balance')
    def test_server_balance_envelope(self):
        self.db.attest('owner','USDC',84532,200000)
        self.db.configure('owner',Policy(version=2,automation_enabled=True,recipients=('x',)),1)
        self.assertEqual(self.db.propose('owner','k',Action('treasury_sweep',1000,'x'))['status'],'simulation_only')
    def test_daily_cap_accrual(self):
        self.db.attest('owner','USDC',84532,200000)
        self.db.configure('owner',Policy(version=2,automation_enabled=True,per_transaction_minor=20000,daily_minor=25000,recipients=('x',)),1)
        self.assertEqual(self.db.propose('owner','a',Action('treasury_sweep',20000,'x'))['status'],'simulation_only')
        q=self.db.propose('owner','b',Action('payout',20000,'y'))
        self.assertEqual(q['status'],'pending')
        self.db.decide('owner',q['id'],True)
        self.assertEqual(self.db.propose('owner','c',Action('treasury_sweep',10000,'x'))['status'],'pending')
    def test_rail_credit_raises_balance(self):
        self.db.attest('owner','USDC',84532,100000)
        self.db.configure('owner',Policy(version=2,automation_enabled=True,recipients=('x',)),1)
        self.assertEqual(self.db.propose('owner','a',Action('treasury_sweep',5000,'x'))['status'],'denied')
        self.db.record_rail_credit('onchain','USDC',84532,50000,'onchain:tx1:0')
        self.assertEqual(self.db.propose('owner','b',Action('treasury_sweep',5000,'x'))['status'],'simulation_only')
if __name__=='__main__':unittest.main()
