import sqlite3, json, hashlib, time
from contextlib import contextmanager
from dataclasses import asdict
from .policy import Policy, Action, evaluate, Decision

SCHEMA = """
CREATE TABLE IF NOT EXISTS state(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY, body TEXT NOT NULL, previous TEXT NOT NULL, digest TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS proposals(id INTEGER PRIMARY KEY, actor TEXT NOT NULL, idem TEXT NOT NULL, request TEXT NOT NULL, decision TEXT NOT NULL, reason TEXT NOT NULL, status TEXT NOT NULL, version INTEGER NOT NULL, created REAL NOT NULL, UNIQUE(actor,idem));
"""

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"))

class Store:
    def __init__(self, path):
        self.path = path
        with self.tx() as c:
            c.executescript(SCHEMA)
            c.execute("INSERT OR IGNORE INTO state VALUES('policy',?)", (canonical(asdict(Policy())),))
            c.execute("INSERT OR IGNORE INTO state VALUES('frozen','false')")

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

    def propose(self, actor, idem, action, balance_minor, spent_minor):
        if not idem or len(idem) > 128:
            raise ValueError("invalid idempotency key")
        request = canonical({"action": asdict(action), "balance": balance_minor, "spent": spent_minor})
        with self.tx() as c:
            prior = c.execute("SELECT * FROM proposals WHERE actor=? AND idem=?", (actor, idem)).fetchone()
            if prior:
                if prior['request'] != request:
                    raise ValueError("idempotency payload conflict")
                return dict(prior)
            conf = {r['key']: json.loads(r['value']) for r in c.execute("SELECT * FROM state")}
            policy = Policy(**conf['policy'])
            decision, reason = evaluate(policy, action, balance_minor=balance_minor, spent_minor=spent_minor, frozen=conf['frozen'])
            status = "pending" if decision == Decision.APPROVAL else "simulation_only" if decision == Decision.SIMULATE else "denied"
            cur = c.execute("INSERT INTO proposals(actor,idem,request,decision,reason,status,version,created) VALUES(?,?,?,?,?,?,?,?)", (actor,idem,request,decision.value,reason,status,policy.version,time.time()))
            self._audit(c, actor, "proposal.create", {"id":cur.lastrowid,"request":json.loads(request),"decision":decision.value})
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
            c.execute("UPDATE proposals SET status=? WHERE id=?", (status,proposal_id))
            self._audit(c, actor, "proposal.decision", {"id":proposal_id,"approved":approved,"request":json.loads(row['request'])})
            return {"id":proposal_id,"status":status,"executed":False}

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
