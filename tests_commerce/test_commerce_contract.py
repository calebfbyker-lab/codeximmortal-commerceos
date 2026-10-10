"""One contract, run against every repo implementation. Sandbox only."""
import os
import tempfile
import threading
import unittest
import uuid
from pathlib import Path

from commerceos.commerce import vendor_stub
from commerceos.commerce.errors import Conflict, Denied, Invalid, NotFound
from commerceos.commerce.repo import MemoryRepo, SqliteRepo
from commerceos.commerce.service import CommerceService, SandboxVerifier

KEY = b"sandbox-test-key-not-a-secret"
PAYLOAD = {"vendors": [{"name": "Acme", "content": "Pro $20/month\nTeam $200/year"},
                       {"name": "Globex", "content": "Starter $5/month\nEnterprise contact sales"}]}


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class Crash(BaseException):
    pass


class ContractMixin:
    def make_repo(self):
        raise NotImplementedError

    def reopen(self):
        return self.repo

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.clock, self.verifier = Clock(), SandboxVerifier(KEY)
        self.repo = self.make_repo()
        self.svc = CommerceService(self.repo, self.verifier, clock=self.clock)

    def tearDown(self):
        self.tmp.cleanup()

    def order(self, buyer="buyer1", idem="k1"):
        q = self.svc.create_quote(buyer, "vendor-comparison", PAYLOAD, "q" + idem)
        return self.svc.create_order(buyer, q["id"], "o" + idem)

    def evidence(self, order, event="evt1", **over):
        e = {"event_id": event, "order_id": order["id"], "amount_minor": order["amount_minor"], "currency": order["currency"],
             "environment": "sandbox", "fee_minor": 0, "provider": "sandbox"}
        e.update(over)
        e["signature"] = self.verifier.sign(e)
        return e

    def count(self, table):
        with self.repo.tx() as tx:
            return len(tx.scan(table))

    def test_01_quote_replay_and_conflict(self):
        a = self.svc.create_quote("b1", "vendor-comparison", PAYLOAD, "k")
        self.assertEqual(a["id"], self.svc.create_quote("b1", "vendor-comparison", PAYLOAD, "k")["id"])
        changed = {"vendors": [PAYLOAD["vendors"][0]]}
        with self.assertRaises(Conflict):
            self.svc.create_quote("b1", "vendor-comparison", changed, "k")
        self.assertEqual(self.count("quotes"), 1)

    def test_02_scoped_keys_do_not_collide_across_buyers(self):
        a = self.svc.create_quote("b1", "vendor-comparison", PAYLOAD, "k")
        b = self.svc.create_quote("b2", "vendor-comparison", PAYLOAD, "k")
        self.assertNotEqual(a["id"], b["id"])

    def test_03_input_limits(self):
        many = {"vendors": [{"name": "v%d" % i, "content": "x"} for i in range(11)]}
        for bad in (many, {"vendors": [], "extra": 1}, {"vendors": [{"name": "a", "content": "x" * 1_000_001}]}):
            with self.assertRaises(Invalid):
                self.svc.create_quote("b1", "vendor-comparison", bad, "k")
        with self.assertRaises(Invalid):
            self.svc.create_quote("b1", "nope", PAYLOAD, "k")

    def test_04_cross_buyer_quote_denied_as_not_found(self):
        q = self.svc.create_quote("b1", "vendor-comparison", PAYLOAD, "k")
        with self.assertRaises(NotFound):
            self.svc.create_order("b2", q["id"], "o")

    def test_05_expired_quote_and_single_order_per_quote(self):
        q = self.svc.create_quote("b1", "vendor-comparison", PAYLOAD, "k")
        o = self.svc.create_order("b1", q["id"], "o")
        self.assertEqual(o["id"], self.svc.create_order("b1", q["id"], "o")["id"])
        with self.assertRaises(Conflict):
            self.svc.create_order("b1", q["id"], "other")
        q2 = self.svc.create_quote("b1", "vendor-comparison", PAYLOAD, "k2")
        self.clock.t += 901
        with self.assertRaises(Invalid):
            self.svc.create_order("b1", q2["id"], "o2")

    def test_06_forged_or_tampered_evidence_denied(self):
        o = self.order()
        ev = self.evidence(o)
        ev["amount_minor"] = 1
        with self.assertRaises(Denied):
            self.svc.apply_payment(ev)
        with self.assertRaises(Denied):
            self.svc.apply_payment({**self.evidence(o), "signature": "0" * 64})
        self.assertEqual((self.count("payments"), self.count("entitlements")), (0, 0))

    def test_07_mismatch_recorded_not_fulfilled(self):
        o = self.order()
        with self.assertRaises(Invalid):
            self.svc.apply_payment(self.evidence(o, amount_minor=o["amount_minor"] - 1))
        self.assertEqual((self.count("exceptions"), self.count("entitlements"), self.count("jobs")), (1, 0, 0))
        again = self.svc.apply_payment(self.evidence(o, amount_minor=o["amount_minor"] - 1))
        self.assertTrue(again["duplicate"])
        self.assertEqual(self.svc.apply_payment(self.evidence(o, "evt2"))["status"], "applied")

    def test_08_duplicate_event_is_idempotent(self):
        o = self.order()
        self.assertFalse(self.svc.apply_payment(self.evidence(o))["duplicate"])
        self.assertTrue(self.svc.apply_payment(self.evidence(o))["duplicate"])
        self.assertEqual((self.count("entitlements"), self.count("jobs"), self.count("outbox")), (1, 1, 1))

    def test_09_second_payment_event_flagged_not_double_granted(self):
        o = self.order()
        self.svc.apply_payment(self.evidence(o, "evt1"))
        self.assertEqual(self.svc.apply_payment(self.evidence(o, "evt2"))["status"], "duplicate_payment")
        self.assertEqual((self.count("entitlements"), self.count("exceptions")), (1, 1))

    def test_10_live_mode_and_live_evidence_fail_closed(self):
        with self.assertRaises(Denied):
            CommerceService(self.repo, self.verifier, environment="live")
        o = self.order()
        with self.assertRaises(Denied):
            self.svc.apply_payment(self.evidence(o, environment="live"))

    def test_11_illegal_transition_rejected(self):
        o = self.order()
        with self.assertRaises(Conflict):
            with self.repo.tx() as tx:
                self.svc._move(tx, tx.get("orders", o["id"]), "delivered")

    def test_12_rollback_leaves_no_partial_state(self):
        o = self.order()
        def boom(point):
            if point == "after_entitlement":
                raise RuntimeError("injected")
        self.svc.fault = boom
        with self.assertRaises(RuntimeError):
            self.svc.apply_payment(self.evidence(o))
        self.assertEqual([self.count(t) for t in ("payments", "entitlements", "jobs", "outbox")], [0, 0, 0, 0])
        with self.repo.tx() as tx:
            self.assertEqual(tx.get("orders", o["id"])["state"], "pending_payment")
        self.svc.fault = lambda point: None
        self.assertEqual(self.svc.apply_payment(self.evidence(o))["status"], "applied")

    def test_13_concurrent_duplicate_events_apply_once(self):
        o = self.order()
        out, ev = [], self.evidence(o)
        def go():
            out.append(self.svc.apply_payment(ev))
        ts = [threading.Thread(target=go) for _ in range(8)]
        [t.start() for t in ts]; [t.join() for t in ts]
        self.assertEqual(sum(1 for r in out if not r["duplicate"]), 1)
        self.assertEqual((self.count("entitlements"), self.count("jobs")), (1, 1))

    def test_14_concurrent_distinct_events_grant_once(self):
        o = self.order()
        out = []
        def go(i):
            out.append(self.svc.apply_payment(self.evidence(o, "evt%d" % i))["status"])
        ts = [threading.Thread(target=go, args=(i,)) for i in range(6)]
        [t.start() for t in ts]; [t.join() for t in ts]
        self.assertEqual(sorted(out), ["applied"] + ["duplicate_payment"] * 5)
        self.assertEqual(self.count("entitlements"), 1)

    def test_15_end_to_end_delivery_and_reconciliation(self):
        o = self.order()
        self.assertEqual(self.svc.reconciliation()["vcm_minor"], None)
        self.svc.apply_payment(self.evidence(o))
        with self.assertRaises(Invalid):
            self.svc.get_result("buyer1", o["id"])
        self.assertEqual(self.svc.run_one("w1", vendor_stub.extract), "delivered")
        self.assertIsNone(self.svc.run_one("w1", vendor_stub.extract))
        r = self.svc.get_result("buyer1", o["id"])
        acme = r["result"]["vendors"][0]
        self.assertEqual([p["amount_minor"] for p in acme["plans"]], [2000, 20000])
        self.assertEqual(r["result"]["vendors"][1]["unknown_lines"], ["Enterprise contact sales"])
        with self.repo.tx() as tx:
            ent = tx.by_unique("entitlements", "order", o["id"])
            self.assertEqual((ent["jobs_consumed"], ent["jobs_reserved"]), (1, 0))
            self.assertEqual(tx.get("orders", o["id"])["state"], "delivered")
        rec = self.svc.reconciliation()
        self.assertEqual((rec["receipts_minor"], rec["vcm_minor"], rec["provisional"]), (100, 93, False))

    def test_16_unknown_cost_is_not_zero(self):
        o = self.order()
        self.svc.apply_payment(self.evidence(o))
        self.svc.run_one("w", lambda payload: (vendor_stub.extract(payload)[0], None))
        rec = self.svc.reconciliation()
        self.assertEqual((rec["receipts_minor"], rec["vcm_minor"], rec["provisional"]), (100, None, True))

    def test_17_private_result_requires_owning_buyer(self):
        o = self.order()
        self.svc.apply_payment(self.evidence(o))
        self.svc.run_one("w", vendor_stub.extract)
        with self.assertRaises(NotFound):
            self.svc.get_result("buyer2", o["id"])
        with self.assertRaises(NotFound):
            self.svc.get_result("buyer1", "o_missing")
        self.clock.t += 8 * 86400
        with self.assertRaises(Denied):
            self.svc.get_result("buyer1", o["id"])

    def test_18_worker_crash_lease_recovery_without_duplicate_delivery(self):
        o = self.order()
        self.svc.apply_payment(self.evidence(o))
        def crash(point):
            if point == "after_extract":
                raise Crash()
        self.svc.fault = crash
        with self.assertRaises(Crash):
            self.svc.run_one("w1", vendor_stub.extract)
        self.svc.fault = lambda point: None
        self.assertIsNone(self.svc.run_one("w2", vendor_stub.extract))
        self.clock.t += 61
        self.assertEqual(self.svc.run_one("w2", vendor_stub.extract), "delivered")
        self.assertEqual((self.count("artifacts"), self.count("costs")), (1, 1))
        with self.repo.tx() as tx:
            self.assertEqual(tx.get("jobs", "j_" + o["id"])["attempt"], 2)

    def test_19_retries_are_bounded_then_manual_review(self):
        o = self.order()
        self.svc.apply_payment(self.evidence(o))
        def bad(payload):
            raise ValueError("upstream")
        self.assertEqual([self.svc.run_one("w", bad) for _ in range(3)], ["retry", "retry", "failed"])
        self.assertIsNone(self.svc.run_one("w", bad))
        with self.repo.tx() as tx:
            self.assertEqual(tx.get("orders", o["id"])["state"], "manual_review")
        self.assertEqual(self.count("exceptions"), 1)
        self.assertEqual(self.count("artifacts"), 0)

    def test_20_state_survives_service_restart(self):
        o = self.order()
        self.svc.apply_payment(self.evidence(o))
        svc2 = CommerceService(self.reopen(), self.verifier, clock=self.clock)
        self.assertEqual(svc2.run_one("w", vendor_stub.extract), "delivered")
        self.assertEqual(svc2.get_result("buyer1", o["id"])["environment"], "sandbox")
        self.assertTrue(svc2.apply_payment(self.evidence(o))["duplicate"])


class MemoryContract(ContractMixin, unittest.TestCase):
    def make_repo(self):
        return MemoryRepo()


class SqliteContract(ContractMixin, unittest.TestCase):
    def make_repo(self):
        self.path = Path(self.tmp.name) / "commerce.db"
        return SqliteRepo(self.path)

    def reopen(self):
        return SqliteRepo(self.path)


class PostgresContract(ContractMixin, unittest.TestCase):
    """Runs only with COMMERCEOS_TEST_PG_DSN; REQUIRE_POSTGRES=1 turns a skip into a failure."""

    @classmethod
    def setUpClass(cls):
        cls.dsn = os.environ.get("COMMERCEOS_TEST_PG_DSN")
        if not cls.dsn:
            if os.environ.get("REQUIRE_POSTGRES") == "1":
                raise AssertionError("COMMERCEOS_TEST_PG_DSN is required when REQUIRE_POSTGRES=1")
            raise unittest.SkipTest("PostgreSQL DSN not set")

    def make_repo(self):
        from commerceos.commerce.repo_pg import PgRepo, migrate
        self.schema = "t_" + uuid.uuid4().hex[:16]
        self.pools = []
        migrate(self.dsn, self.schema)
        return self._open()

    def _open(self):
        from commerceos.commerce.repo_pg import PgRepo
        repo = PgRepo(self.dsn, self.schema)
        self.pools.append(repo)
        return repo

    def reopen(self):
        return self._open()

    def tearDown(self):
        import psycopg
        for repo in self.pools:
            repo.close()
        with psycopg.connect(self.dsn, autocommit=True) as conn:
            conn.execute("DROP SCHEMA IF EXISTS %s CASCADE" % self.schema)
        super().tearDown()

    def test_pg_01_migrations_apply_once(self):
        from commerceos.commerce.repo_pg import MIGRATIONS, migrate
        import psycopg
        self.assertEqual(migrate(self.dsn, self.schema), [])
        with psycopg.connect(self.dsn, options="-c search_path=%s" % self.schema) as conn:
            versions = [r[0] for r in conn.execute("SELECT version FROM schema_migrations ORDER BY version")]
        self.assertEqual(versions, sorted(p.stem for p in MIGRATIONS.glob("*.sql")))

    def test_pg_02_database_enforces_keys_without_the_repo(self):
        import psycopg
        with psycopg.connect(self.dsn, options="-c search_path=%s" % self.schema, autocommit=True) as c:
            c.execute("INSERT INTO rec(tbl,id,body) VALUES ('t','1','{}'::jsonb)")
            with self.assertRaises(psycopg.errors.UniqueViolation):
                c.execute("INSERT INTO rec(tbl,id,body) VALUES ('t','1','{}'::jsonb)")
            with self.assertRaises(psycopg.errors.ForeignKeyViolation):
                c.execute("INSERT INTO uniq(tbl,name,value,id) VALUES ('t','n','v','missing')")
            c.execute("INSERT INTO uniq(tbl,name,value,id) VALUES ('t','n','v','1')")
            with self.assertRaises(psycopg.errors.UniqueViolation):
                c.execute("INSERT INTO uniq(tbl,name,value,id) VALUES ('t','n','v','1')")

    def test_pg_03_separate_pools_apply_payment_once(self):
        o = self.order()
        svc2 = CommerceService(self._open(), self.verifier, clock=self.clock)
        ev, out = self.evidence(o), []
        def go(service):
            out.append(service.apply_payment(ev))
        ts = [threading.Thread(target=go, args=(s,)) for s in (self.svc, svc2) * 4]
        [t.start() for t in ts]; [t.join() for t in ts]
        self.assertEqual(sum(1 for r in out if not r["duplicate"]), 1)
        self.assertEqual((self.count("entitlements"), self.count("jobs")), (1, 1))


if __name__ == "__main__":
    unittest.main()
