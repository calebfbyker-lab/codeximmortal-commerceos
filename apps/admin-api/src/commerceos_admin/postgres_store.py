"""Postgres Store backend for the CommerceOS Admin API.

Async SQLAlchemy 2.0 + asyncpg. Public method set mirrors the SQLite Store
(config/configure/freeze/propose/decide/records/integrity) but every method
is `async`; the Admin API endpoints await them.

Schema is owned by Alembic (`alembic upgrade head` at deploy). No runtime
DDL, no seeding here — migration 0001_initial seeds state('policy') and
state('frozen') inside the migration transaction.
"""
import hashlib
import json
import os
import time
from dataclasses import asdict

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from .models import AuditRow, ProposalRow, StateRow
from .policy import Action, Decision, Policy, evaluate
from .store import canonical

DATABASE_URL = os.getenv(
    "COMMERCEOS_DB",
    "postgresql+asyncpg://postgres:postgres@localhost:5432/commerceos",
)


def row_to_dict(row):
    return {c.name: getattr(row, c.name) for c in row.__table__.columns}


class PostgresStore:
    """Async Postgres-backed Store. Mirrors the SQLite Store semantics."""

    def __init__(self, dsn: str = DATABASE_URL):
        self.dsn = dsn
        self.engine = create_async_engine(dsn, echo=False, future=True)
        self.Session = async_sessionmaker(
            self.engine, class_=AsyncSession, expire_on_commit=False
        )

    async def _config(self, session):
        rows = (await session.execute(select(StateRow))).scalars().all()
        return {r.key: json.loads(r.value) for r in rows}

    async def _audit(self, session, actor, event, payload):
        last = (
            await session.execute(select(AuditRow).order_by(AuditRow.id.desc()).limit(1))
        ).scalar_one_or_none()
        previous = last.digest if last else "0" * 64
        body = canonical(
            {"actor": actor, "event": event, "payload": payload, "timestamp": time.time()}
        )
        digest = hashlib.sha256((previous + body).encode()).hexdigest()
        session.add(AuditRow(body=body, previous=previous, digest=digest))

    async def config(self):
        async with self.Session() as session:
            return await self._config(session)

    async def configure(self, actor, policy: Policy, expected_version: int):
        policy.validate()
        value = canonical(asdict(policy))
        async with self.Session() as session:
            async with session.begin():
                conf = await self._config(session)
                if conf["policy"]["version"] != expected_version or policy.version != expected_version + 1:
                    raise ValueError("policy version conflict")
                stmt = (
                    pg_insert(StateRow)
                    .values(key="policy", value=value)
                    .on_conflict_do_update(index_elements=["key"], set_={"value": value})
                )
                await session.execute(stmt)
                await self._audit(session, actor, "policy.change", asdict(policy))

    async def freeze(self, actor, frozen: bool):
        value = canonical(bool(frozen))
        async with self.Session() as session:
            async with session.begin():
                stmt = (
                    pg_insert(StateRow)
                    .values(key="frozen", value=value)
                    .on_conflict_do_update(index_elements=["key"], set_={"value": value})
                )
                await session.execute(stmt)
                await self._audit(session, actor, "freeze", {"frozen": frozen})

    async def propose(self, actor, idem, action: Action, balance_minor: int, spent_minor: int):
        if not idem or len(idem) > 128:
            raise ValueError("invalid idempotency key")
        request = canonical(
            {"action": asdict(action), "balance": balance_minor, "spent": spent_minor}
        )
        async with self.Session() as session:
            async with session.begin():
                conf = await self._config(session)
                policy = Policy(**conf["policy"])
                frozen = conf.get("frozen", False)
                decision, reason = evaluate(
                    policy,
                    action,
                    balance_minor=balance_minor,
                    spent_minor=spent_minor,
                    frozen=frozen,
                )
                status = (
                    "pending"
                    if decision == Decision.APPROVAL
                    else "simulation_only"
                    if decision == Decision.SIMULATE
                    else "denied"
                )
                stmt = (
                    pg_insert(ProposalRow)
                    .values(
                        actor=actor,
                        idem=idem,
                        request=request,
                        decision=decision.value,
                        reason=reason,
                        status=status,
                        version=policy.version,
                        created=time.time(),
                    )
                    .on_conflict_do_nothing(index_elements=["actor", "idem"])
                    .returning(ProposalRow.id)
                )
                pid = (await session.execute(stmt)).scalar_one_or_none()
                if pid is not None:
                    await self._audit(
                        session,
                        actor,
                        "proposal.create",
                        {"id": pid, "request": json.loads(request), "decision": decision.value},
                    )
                row = (
                    await session.execute(
                        select(ProposalRow).where(
                            ProposalRow.actor == actor, ProposalRow.idem == idem
                        )
                    )
                ).scalar_one()
                if row.request != request:
                    raise ValueError("idempotency payload conflict")
                return row_to_dict(row)

    async def decide(self, actor, proposal_id: int, approved: bool):
        async with self.Session() as session:
            async with session.begin():
                row = (
                    await session.execute(
                        select(ProposalRow)
                        .where(ProposalRow.id == proposal_id)
                        .with_for_update()
                    )
                ).scalar_one_or_none()
                if not row or row.status != "pending":
                    raise ValueError("proposal not pending")
                conf = await self._config(session)
                if approved and (conf.get("frozen") is True or row.version != conf["policy"]["version"]):
                    raise ValueError("frozen or obsolete proposal")
                status = "approved_not_executed" if approved else "rejected"
                row.status = status
                await self._audit(
                    session,
                    actor,
                    "proposal.decision",
                    {"id": proposal_id, "approved": approved, "request": json.loads(row.request)},
                )
                return {"id": proposal_id, "status": status, "executed": False}

    async def records(self, table: str):
        if table == "proposals":
            model = ProposalRow
        elif table == "audit":
            model = AuditRow
        else:
            raise ValueError("invalid table")
        async with self.Session() as session:
            rows = (
                await session.execute(select(model).order_by(model.id.desc()).limit(100))
            ).scalars().all()
            return [row_to_dict(r) for r in rows]

    async def integrity(self):
        previous = "0" * 64
        async with self.Session() as session:
            rows = (
                await session.execute(select(AuditRow).order_by(AuditRow.id))
            ).scalars().all()
        for row in rows:
            if row.previous != previous:
                return False
            if row.digest != hashlib.sha256((previous + row.body).encode()).hexdigest():
                return False
            previous = row.digest
        return True
