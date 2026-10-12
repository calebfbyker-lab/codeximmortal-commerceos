"""SQLAlchemy tables for the Postgres store.

The Postgres backend mirrors the SQLite store 1:1: a key/value `state` table
holds policy + frozen as canonical JSON, `audit` is the SHA-256 hash chain,
and `proposals` carries UNIQUE(actor, idem) for idempotency. Identical
invariants on both backends keeps the Admin API behavior identical too.
"""
from sqlalchemy import BigInteger, Column, Float, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import declarative_base

Base = declarative_base()


class StateRow(Base):
    __tablename__ = "state"
    key = Column(String(64), primary_key=True)
    value = Column(Text, nullable=False)


class AuditRow(Base):
    __tablename__ = "audit"
    id = Column(BigInteger, primary_key=True, autoincrement=True)
    body = Column(Text, nullable=False)
    previous = Column(String(64), nullable=False)
    digest = Column(String(64), nullable=False)


class ProposalRow(Base):
    __tablename__ = "proposals"
    id = Column(BigInteger, primary_key=True, autoincrement=True)
    actor = Column(String(128), nullable=False)
    idem = Column(String(128), nullable=False)
    request = Column(Text, nullable=False)
    decision = Column(String(40), nullable=False)
    reason = Column(Text, nullable=False)
    status = Column(String(40), nullable=False)
    version = Column(Integer, nullable=False)
    created = Column(Float, nullable=False)
    __table_args__ = (UniqueConstraint("actor", "idem", name="uq_proposals_actor_idem"),)
