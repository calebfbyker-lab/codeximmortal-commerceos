"""Sandbox commerce service: quote -> order -> verified payment -> entitlement
-> outbox -> bounded job -> private result -> reconciliation.

Scope: SANDBOX ONLY. Live mode fails closed. Authentication of the calling
principal is external; methods receive an already-authenticated buyer_id.
Delivery from the outbox is at-least-once; effects are idempotent.
"""
import hashlib
import hmac
import json
import re
import time
import uuid

from .errors import Conflict, Denied, Invalid, NotFound

_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
OFFERS = {"vendor-comparison": {"version": 1, "amount_minor": 100, "currency": "USD",
                                "max_vendors": 10, "max_vendor_bytes": 1_000_000, "max_batch_bytes": 2_000_000}}
ORDER_NEXT = {"pending_payment": {"paid", "canceled"}, "paid": {"fulfilling", "manual_review"},
              "fulfilling": {"delivered", "manual_review"}, "delivered": set(),
              "canceled": set(), "manual_review": set()}


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def _ident(value, name):
    if not isinstance(value, str) or not _ID.match(value):
        raise Invalid("invalid " + name)
    return value


class SandboxVerifier:
    """HMAC-signed evidence for tests. Never a live payment verifier."""
    live_capable = False

    def __init__(self, key):
        self._key = key

    def sign(self, evidence):
        body = {k: v for k, v in evidence.items() if k != "signature"}
        return hmac.new(self._key, canonical(body).encode(), hashlib.sha256).hexdigest()

    def verify(self, evidence):
        sig = evidence.get("signature")
        return isinstance(sig, str) and hmac.compare_digest(sig, self.sign(evidence))


def _validate_input(payload, offer):
    if not isinstance(payload, dict) or set(payload) != {"vendors"}:
        raise Invalid("input must contain only vendors")
    vendors = payload["vendors"]
    if not isinstance(vendors, list) or not 1 <= len(vendors) <= offer["max_vendors"]:
        raise Invalid("vendor count out of range")
    total = 0
    for v in vendors:
        if not isinstance(v, dict) or set(v) != {"name", "content"}:
            raise Invalid("invalid vendor record")
        if not isinstance(v["name"], str) or not 1 <= len(v["name"]) <= 100 or not isinstance(v["content"], str):
            raise Invalid("invalid vendor fields")
        size = len(v["content"].encode())
        total += size
        if size > offer["max_vendor_bytes"] or total > offer["max_batch_bytes"]:
            raise Invalid("content too large")


class CommerceService:
    def __init__(self, repo, verifier, *, environment="sandbox", clock=time.time, max_attempts=3,
                 quote_ttl=900, result_ttl=7 * 86400, fault=None):
        if environment != "sandbox" and not getattr(verifier, "live_capable", False):
            raise Denied("live commerce is not enabled in this build")
        self.repo, self.verifier, self.environment, self.clock = repo, verifier, environment, clock
        self.max_attempts, self.quote_ttl, self.result_ttl = max_attempts, quote_ttl, result_ttl
        self.fault = fault or (lambda point: None)

    @staticmethod
    def _move(tx, order, new):
        if new not in ORDER_NEXT[order["state"]]:
            raise Conflict("illegal order transition %s -> %s" % (order["state"], new))
        order["state"] = new
        tx.update("orders", order["id"], order)

    def create_quote(self, buyer_id, sku, payload, idempotency_key):
        _ident(buyer_id, "buyer_id"); _ident(idempotency_key, "idempotency key")
        offer = OFFERS.get(sku)
        if offer is None:
            raise Invalid("unknown sku")
        _validate_input(payload, offer)
        fingerprint = digest({"sku": sku, "input": digest(payload)})
        now = self.clock()
        with self.repo.tx() as tx:
            prior = tx.by_unique("quotes", "buyer_idem", digest([buyer_id, idempotency_key]))
            if prior:
                if prior["fingerprint"] != fingerprint:
                    raise Conflict("idempotency key reused with different input")
                return prior
            quote = {"id": "q_" + uuid.uuid4().hex, "buyer_id": buyer_id, "sku": sku, "offer_version": offer["version"],
                     "amount_minor": offer["amount_minor"], "currency": offer["currency"], "environment": self.environment,
                     "fingerprint": fingerprint, "input": payload, "created_at": now, "expires_at": now + self.quote_ttl}
            tx.insert("quotes", quote["id"], quote, {"buyer_idem": digest([buyer_id, idempotency_key])})
            return quote

    def create_order(self, buyer_id, quote_id, idempotency_key):
        _ident(buyer_id, "buyer_id"); _ident(idempotency_key, "idempotency key")
        now = self.clock()
        with self.repo.tx() as tx:
            quote = tx.get("quotes", quote_id)
            if quote is None or quote["buyer_id"] != buyer_id:
                raise NotFound("quote not found")
            prior = tx.by_unique("orders", "buyer_idem", digest([buyer_id, idempotency_key]))
            if prior:
                if prior["quote_id"] != quote_id:
                    raise Conflict("idempotency key reused for another quote")
                return prior
            if tx.by_unique("orders", "quote", quote_id):
                raise Conflict("quote already ordered")
            if now >= quote["expires_at"]:
                raise Invalid("quote expired")
            order = {"id": "o_" + uuid.uuid4().hex, "buyer_id": buyer_id, "quote_id": quote_id, "state": "pending_payment",
                     "amount_minor": quote["amount_minor"], "currency": quote["currency"],
                     "environment": quote["environment"], "created_at": now}
            tx.insert("orders", order["id"], order, {"buyer_idem": digest([buyer_id, idempotency_key]), "quote": quote_id})
            return order

    def apply_payment(self, evidence):
        if not isinstance(evidence, dict) or not self.verifier.verify(evidence):
            raise Denied("unverified payment evidence")
        try:
            event_id, order_id = _ident(evidence["event_id"], "event_id"), _ident(evidence["order_id"], "order_id")
            amount, currency, env = evidence["amount_minor"], evidence["currency"], evidence["environment"]
        except KeyError as exc:
            raise Invalid("incomplete payment evidence") from exc
        fee = evidence.get("fee_minor")
        if type(amount) is not int or amount < 0 or (fee is not None and (type(fee) is not int or fee < 0)):
            raise Invalid("invalid amounts")
        if env != self.environment:
            raise Denied("evidence environment mismatch")
        now, status = self.clock(), None
        with self.repo.tx() as tx:
            seen = tx.by_unique("payments", "event", event_id)
            if seen:
                return {"status": seen["status"], "duplicate": True, "order_id": seen["order_id"]}
            order = tx.get("orders", order_id)
            if order is None:
                raise NotFound("order not found")
            if (order["amount_minor"], order["currency"], order["environment"]) != (amount, currency, env):
                status = "rejected_mismatch"
            elif order["state"] != "pending_payment":
                status = "duplicate_payment"
            else:
                status = "applied"
            tx.insert("payments", "p_" + event_id, {"event_id": event_id, "order_id": order_id, "status": status,
                      "amount_minor": amount, "currency": currency, "environment": env, "fee_minor": fee, "recorded_at": now},
                      {"event": event_id})
            if status != "applied":
                tx.insert("exceptions", "x_" + uuid.uuid4().hex, {"kind": status, "order_id": order_id, "event_id": event_id, "at": now})
            else:
                quote = tx.get("quotes", order["quote_id"])
                self._move(tx, order, "paid")
                tx.insert("entitlements", "e_" + order_id, {"order_id": order_id, "buyer_id": order["buyer_id"], "jobs_granted": 1,
                          "jobs_reserved": 1, "jobs_consumed": 0, "status": "active"}, {"order": order_id})
                self.fault("after_entitlement")
                job_id = "j_" + order_id
                tx.insert("jobs", job_id, {"id": job_id, "order_id": order_id, "buyer_id": order["buyer_id"], "input": quote["input"],
                          "input_sha256": digest(quote["input"]), "status": "queued", "attempt": 0, "max_attempts": self.max_attempts},
                          {"order": order_id})
                self.fault("after_job")
                tx.insert("outbox", "ob_" + order_id, {"id": "ob_" + order_id, "kind": "job.dispatch", "job_id": job_id, "order_id": order_id,
                          "status": "pending", "lease_expires": None, "worker": None, "claims": 0}, {"order_kind": order_id + ":job.dispatch"})
        if status == "rejected_mismatch":
            raise Invalid("payment does not match order")
        return {"status": status, "duplicate": False, "order_id": order_id}

    def claim_next(self, worker_id, lease_seconds=60):
        now = self.clock()
        with self.repo.tx() as tx:
            for ev in tx.scan("outbox"):
                live = ev["status"] == "leased" and ev["lease_expires"] > now
                if ev["status"] in ("done", "failed") or live:
                    continue
                ev.update(status="leased", lease_expires=now + lease_seconds, worker=worker_id, claims=ev["claims"] + 1)
                tx.update("outbox", ev["id"], ev)
                return ev
        return None

    def _fail(self, tx, job, ev, reason):
        job["status"] = "failed"; tx.update("jobs", job["id"], job)
        ev["status"] = "failed"; tx.update("outbox", ev["id"], ev)
        order = tx.get("orders", job["order_id"])
        if order["state"] in ("paid", "fulfilling"):
            self._move(tx, order, "manual_review")
        tx.insert("exceptions", "x_" + uuid.uuid4().hex, {"kind": "job_failed", "order_id": job["order_id"], "reason": reason, "at": self.clock()})

    def process(self, event, extractor):
        with self.repo.tx() as tx:
            job, ev = tx.get("jobs", event["job_id"]), tx.get("outbox", event["id"])
            if job["status"] == "delivered":
                ev["status"] = "done"; tx.update("outbox", ev["id"], ev)
                return "already_delivered"
            if job["attempt"] >= job["max_attempts"]:
                self._fail(tx, job, ev, "attempts exhausted")
                return "failed"
            job["attempt"] += 1; job["status"] = "running"; tx.update("jobs", job["id"], job)
            order = tx.get("orders", job["order_id"])
            if order["state"] == "paid":
                self._move(tx, order, "fulfilling")
            payload = job["input"]
        try:
            result, cost = extractor(payload)
            body = canonical(result)
            self.fault("after_extract")
        except Exception as exc:
            with self.repo.tx() as tx:
                job, ev = tx.get("jobs", event["job_id"]), tx.get("outbox", event["id"])
                if job["attempt"] >= job["max_attempts"]:
                    self._fail(tx, job, ev, type(exc).__name__)
                    return "failed"
                job["status"] = "queued"; tx.update("jobs", job["id"], job)
                ev.update(status="pending", lease_expires=None); tx.update("outbox", ev["id"], ev)
                return "retry"
        now = self.clock()
        with self.repo.tx() as tx:
            job, ev = tx.get("jobs", event["job_id"]), tx.get("outbox", event["id"])
            if job["status"] == "delivered":
                ev["status"] = "done"; tx.update("outbox", ev["id"], ev)
                return "already_delivered"
            art = {"id": "a_" + job["id"], "job_id": job["id"], "order_id": job["order_id"], "buyer_id": job["buyer_id"],
                   "sha256": hashlib.sha256(body.encode()).hexdigest(), "size_bytes": len(body.encode()), "body": body,
                   "media_type": "application/json", "expires_at": now + self.result_ttl}
            tx.insert("artifacts", art["id"], art, {"job": job["id"]})
            job.update(status="delivered", receipt={"artifact_id": art["id"], "sha256": art["sha256"], "delivered_at": now})
            tx.update("jobs", job["id"], job)
            order = tx.get("orders", job["order_id"]); self._move(tx, order, "delivered")
            ent = tx.by_unique("entitlements", "order", job["order_id"]); ent.update(jobs_consumed=1, jobs_reserved=0, status="exhausted")
            tx.update("entitlements", "e_" + job["order_id"], ent)
            tx.insert("costs", "c_" + job["id"], {"job_id": job["id"], "order_id": job["order_id"], "amount_minor": cost,
                      "environment": self.environment}, {"job": job["id"]})
            ev["status"] = "done"; tx.update("outbox", ev["id"], ev)
        return "delivered"

    def run_one(self, worker_id, extractor):
        ev = self.claim_next(worker_id)
        return None if ev is None else self.process(ev, extractor)

    def get_result(self, buyer_id, order_id):
        now = self.clock()
        with self.repo.tx() as tx:
            order = tx.get("orders", order_id)
            if order is None or order["buyer_id"] != buyer_id:
                raise NotFound("order not found")
            if order["state"] != "delivered":
                raise Invalid("result not ready")
            job = tx.get("jobs", "j_" + order_id)
            art = tx.get("artifacts", job["receipt"]["artifact_id"])
        if now >= art["expires_at"]:
            raise Denied("result expired")
        if hashlib.sha256(art["body"].encode()).hexdigest() != art["sha256"]:
            raise Conflict("artifact integrity failure")
        return {"result": json.loads(art["body"]), "receipt": job["receipt"], "environment": self.environment}

    def reconciliation(self):
        with self.repo.tx() as tx:
            pays, costs, ex = tx.scan("payments"), tx.scan("costs"), tx.scan("exceptions")
        applied = [p for p in pays if p["status"] == "applied"]
        cost_by_order = {c["order_id"]: c["amount_minor"] for c in costs}
        known = bool(applied) and all(cost_by_order.get(p["order_id"]) is not None for p in applied) \
            and all(p["fee_minor"] is not None for p in applied)
        receipts = sum(p["amount_minor"] for p in applied)
        vcm = receipts - sum(p["fee_minor"] for p in applied) - sum(cost_by_order[p["order_id"]] for p in applied) if known else None
        return {"environment": self.environment, "receipts_minor": receipts, "vcm_minor": vcm, "provisional": vcm is None,
                "exceptions": len(ex), "note": "sandbox fixture data; not verified revenue or profit"}
