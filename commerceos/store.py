import sqlite3, json, hashlib, time
from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime, timezone
from .policy import Policy, Action, evaluate, Decision

SCHEMA = """
CREATE TABLE IF NOT EXISTS state(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY, body TEXT NOT NULL, previous TEXT NOT NULL, digest TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS proposals(id INTEGER PRIMARY KEY, actor TEXT NOT NULL, idem TEXT NOT NULL, request TEXT NOT NULL, decision TEXT NOT NULL, reason TEXT NOT NULL, status TEXT NOT NULL, version INTEGER NOT NULL, created REAL NOT NULL, UNIQUE(actor,idem));
"""

MIGRATIONS = [
    ("001_treasury_authority", [
        """CREATE TABLE IF NOT EXISTS balance_events(
             id INTEGER PRIMARY KEY,
             kind TEXT NOT NULL CHECK(kind IN ('attestation','credit')),
             actor TEXT NOT NULL,
             source TEXT NOT NULL DEFAULT 'owner_attestation',
             asset TEXT NOT NULL,
             chain_id INTEGER NOT NULL,
             balance_minor INTEGER NOT NULL CHECK(balance_minor >= 0),
             ref TEXT,
             note TEXT NOT NULL DEFAULT '',
             created REAL NOT NULL)""",
        """CREATE UNIQUE INDEX IF NOT EXISTS balance_events_ref
             ON balance_events(ref) WHERE ref IS NOT NULL""",
    ]),
    ("002_daily_spend", [
        """CREATE TABLE IF NOT EXISTS daily_spend(
             day TEXT NOT NULL,
             asset TEXT NOT NULL,
             chain_id INTEGER NOT NULL,
             kind TEXT NOT NULL DEFAULT 'approved',
             spent_minor INTEGER NOT NULL DEFAULT 0 CHECK(spent_minor >= 0),
             PRIMARY KEY(day, asset, chain_id, kind))""",
    ]),
]

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"))

class Store:
    def __init__(self, path):
        self.path = path
        with self.tx() as c:
            c.executescript(SCHEMA)
            self._migrate(c)
            c.execute("INSERT OR IGNORE INTO state VALUES('policy',?)", (canonical(asdict(Policy())),))
            c.execute("INSERT OR IGNORE INTO state VALUES('frozen','false')")

    def _migrate(self, c):
        version = c.execute("PRAGMA user_version").fetchone()[0]
        for i, (name, statements) in enumerate(MIGRATIONS, start=1):
            if i > version:
                for s in statements:
                    c.execute(s)
                c.execute(f"PRAGMA user_version = {i}")

    @contextmanager
    def tx(self):
        c = sqlite3.connect(self.path, timeout=15)
        c.row_factory = sqlite3.Row
        try:
            c.execute("BEGIN IMMEDIATE")
            yield c
            c.commit()
        except Exception:
            c.rollback()
            raise
        finally:
            c.close()

    def _audit(self, c, actor, event, payload):
        last = c.execute("SELECT digest FROM audit ORDER BY id DESC LIMIT 1").fetchone()
        previous = last[0] if last else "0" * 64
        body = canonical({"actor": actor, "event": event, "payload": payload, "timestamp": time.time()})
        digest = hashlib.sha256((previous + body).encode()).hexdigest()
        c.execute("INSERT INTO audit(body,previous,digest) VALUES(?,?,?)", (body, previous, digest))

    def config(self):
        with self.tx() as c:
            return {r['key']: json.loads(r['value']) for r in c.execute("SELECT * FROM state")}

    def configure(self, actor, policy, expected_version):
        policy.validate()
        with self.tx() as c:
            current = json.loads(c.execute("SELECT value FROM state WHERE key='policy'").fetchone()[0])
            if current['version'] != expected_version or policy.version != expected_version + 1:
                raise ValueError("policy version conflict")
            value = asdict(policy)
            c.execute("UPDATE state SET value=? WHERE key='policy'", (canonical(value),))
            self._audit(c, actor, "policy.change", value)

    def freeze(self, actor, frozen):
        with self.tx() as c:
            c.execute("UPDATE state SET value=? WHERE key='frozen'", (canonical(frozen),))
            self._audit(c, actor, "freeze", {"frozen": frozen})

    def attest(self, actor, asset, chain_id, balance_minor, note=''):
        if type(balance_minor) is not int or balance_minor < 0:
            raise ValueError("invalid balance")
        with self.tx() as c:
            c.execute("INSERT INTO balance_events(kind,actor,source,asset,chain_id,balance_minor,created) VALUES('attestation',?,'owner_attestation',?,?,?,?)",
                      (actor, asset, chain_id, balance_minor, time.time()))
            self._audit(c, actor, "balance.attest", {"asset": asset, "chain_id": chain_id, "balance_minor": balance_minor})

    def record_rail_credit(self, source, asset, chain_id, amount_minor, ref):
        if type(amount_minor) is not int or amount_minor <= 0 or not ref:
            raise ValueError("invalid rail credit")
        with self.tx() as c:
            if c.execute("SELECT 1 FROM balance_events WHERE ref=?", (ref,)).fetchone():
                return "duplicate"
            c.execute("INSERT INTO balance_events(kind,actor,source,asset,chain_id,balance_minor,ref,created) VALUES('credit',?,?,?,?,?,?,?)",
                      (source, source, asset, chain_id, amount_minor, ref, time.time()))
            self._audit(c, source, "balance.credit", {"asset": asset, "chain_id": chain_id, "amount_minor": amount_minor, "ref": ref})
            return "credited"

    def treasury(self, asset, chain_id, c=None):
        if c is None:
            with self.tx() as conn:
                return self._treasury(conn, asset, chain_id)
        return self._treasury(c, asset, chain_id)

    def _treasury(self, c, asset, chain_id):
        base = c.execute("SELECT id,balance_minor FROM balance_events WHERE asset=? AND chain_id=? AND kind='attestation' ORDER BY id DESC LIMIT 1", (asset, chain_id)).fetchone()
        if not base:
            return None
        delta = c.execute("SELECT COALESCE(SUM(balance_minor),0) FROM balance_events WHERE asset=? AND chain_id=? AND kind='credit' AND id>?", (asset, chain_id, base['id'])).fetchone()[0]
        return base['balance_minor'] + delta

    def _spent_today(self, c, asset, chain_id):
        day = datetime.now(timezone.utc).date().isoformat()
        return c.execute("SELECT COALESCE(SUM(spent_minor),0) FROM daily_spend WHERE day=? AND asset=? AND chain_id=?",
                         (day, asset, chain_id)).fetchone()[0]

    def propose(self, actor, idem, action):
        if not idem or len(idem) > 128:
            raise ValueError("invalid idempotency key")
        request = canonical({"action": asdict(action)})
        with self.tx() as c:
            prior = c.execute("SELECT * FROM proposals WHERE actor=? AND idem=?", (actor, idem)).fetchone()
            if prior:
                if prior['request'] != request:
                    raise ValueError("idempotency payload conflict")
                return dict(prior)
            conf = {r['key']: json.loads(r['value']) for r in c.execute("SELECT * FROM state")}
            policy = Policy(**conf['policy'])
            balance = self._treasury(c, action.asset, action.chain_id)
            if balance is None:
                decision, reason = Decision.DENY, "no server-attested balance"
            else:
                decision, reason = evaluate(policy, action,
                                             balance_minor=balance,
                                             spent_minor=self._spent_today(c, action.asset, action.chain_id),
                                             frozen=conf['frozen'])
            status = "pending" if decision == Decision.APPROVAL else "simulation_only" if decision == Decision.SIMULATE else "denied"
            cur = c.execute("INSERT INTO proposals(actor,idem,request,decision,reason,status,version,created) VALUES(?,?,?,?,?,?,?,?)",
                            (actor, idem, request, decision.value, reason, status, policy.version, time.time()))
            self._audit(c, actor, "proposal.create", {"id": cur.lastrowid, "request": json.loads(request), "decision": decision.value, "treasury_balance": balance})
            return dict(c.execute("SELECT * FROM proposals WHERE id=?", (cur.lastrowid,)).fetchone())

    def decide(self, actor, proposal_id, approved):
        with self.tx() as c:
            row = c.execute("SELECT * FROM proposals WHERE id=?", (proposal_id,)).fetchone()
            if not row or row['status'] != 'pending':
                raise ValueError("proposal not pending")
            conf = {r['key']: json.loads(r['value']) for r in c.execute("SELECT * FROM state")}
            if approved and (conf['frozen'] or row['version'] != conf['policy']['version']):
                raise ValueError("frozen or obsolete proposal")
            status = 'approved_not_executed' if approved else 'rejected'
            c.execute("UPDATE proposals SET status=? WHERE id=?", (status, proposal_id))
            if approved:
                action = json.loads(row['request'])['action']
                day = datetime.now(timezone.utc).date().isoformat()
                c.execute("""INSERT INTO daily_spend(day,asset,chain_id,kind,spent_minor) VALUES(?,?,?,'approved',?)
                             ON CONFLICT(day,asset,chain_id,kind)
                             DO UPDATE SET spent_minor=spent_minor+excluded.spent_minor""",
                          (day, action['asset'], action['chain_id'], action['amount_minor']))
            self._audit(c, actor, "proposal.decision", {"id": proposal_id, "approved": approved, "request": json.loads(row['request'])})
            return {"id": proposal_id, "status": status, "executed": False}

    def records(self, table):
        if table not in {'proposals','audit'}:
            raise ValueError("invalid table")
        with self.tx() as c:
            return [dict(r) for r in c.execute(f"SELECT * FROM {table} ORDER BY id DESC LIMIT 100")]

    def integrity(self):
        previous = '0' * 64
        with self.tx() as c:
            for row in c.execute("SELECT * FROM audit ORDER BY id"):
                if row['previous'] != previous or row['digest'] != hashlib.sha256((previous + row['body']).encode()).hexdigest():
                    return False
                previous = row['digest']
        return True
