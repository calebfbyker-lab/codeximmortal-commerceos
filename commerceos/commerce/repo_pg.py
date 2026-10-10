"""PostgreSQL repo: pooled connections, numbered migrations, same contract.

Every transaction first takes one global transaction-scoped advisory lock, so
writes are serialized across all connections and processes exactly as the
SQLite BEGIN IMMEDIATE does. This is correct but limits throughput; narrow the
lock to per-order keys only after concurrency tests justify it.
Rows are a generic JSONB document store; typed columns, CHECK constraints and
foreign keys between business tables are a later migration, not yet built.
"""
import re
from contextlib import contextmanager
from pathlib import Path

import psycopg
from psycopg.errors import UniqueViolation
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from .errors import Conflict, NotFound

MIGRATIONS = Path(__file__).with_name("migrations")
TX_LOCK = 7262001
MIGRATE_LOCK = 7262002
_SCHEMA = re.compile(r"^[a-z_][a-z0-9_]{0,62}$")


def _schema(name):
    if not _SCHEMA.match(name):
        raise ValueError("invalid schema name")
    return name


def _options(schema):
    return "-c search_path=%s" % _schema(schema)


def migrate(dsn, schema="public"):
    """Apply pending numbered migrations once; returns the versions applied."""
    _schema(schema)
    applied_now = []
    with psycopg.connect(dsn, options=_options(schema)) as conn:
        if schema != "public":
            conn.execute("CREATE SCHEMA IF NOT EXISTS %s" % schema)
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (MIGRATE_LOCK,))
        conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations(version TEXT PRIMARY KEY, applied_at TIMESTAMPTZ NOT NULL DEFAULT now())")
        done = {r[0] for r in conn.execute("SELECT version FROM schema_migrations")}
        for path in sorted(MIGRATIONS.glob("*.sql")):
            if path.stem in done:
                continue
            conn.execute(path.read_text())
            conn.execute("INSERT INTO schema_migrations(version) VALUES (%s)", (path.stem,))
            applied_now.append(path.stem)
    return applied_now


class _PgTx:
    def __init__(self, conn):
        self.c = conn

    def insert(self, table, id, row, uniques=None):
        try:
            with self.c.transaction():
                self.c.execute("INSERT INTO rec(tbl,id,body) VALUES (%s,%s,%s)", (table, id, Jsonb(row)))
                for n, v in (uniques or {}).items():
                    self.c.execute("INSERT INTO uniq(tbl,name,value,id) VALUES (%s,%s,%s,%s)", (table, n, v, id))
        except UniqueViolation as exc:
            raise Conflict("duplicate key") from exc

    def get(self, table, id):
        r = self.c.execute("SELECT body FROM rec WHERE tbl=%s AND id=%s", (table, id)).fetchone()
        return None if r is None else r[0]

    def update(self, table, id, row):
        cur = self.c.execute("UPDATE rec SET body=%s WHERE tbl=%s AND id=%s", (Jsonb(row), table, id))
        if cur.rowcount != 1:
            raise NotFound("missing row")

    def by_unique(self, table, name, value):
        r = self.c.execute(
            "SELECT r.body FROM uniq u JOIN rec r ON r.tbl=u.tbl AND r.id=u.id WHERE u.tbl=%s AND u.name=%s AND u.value=%s",
            (table, name, value)).fetchone()
        return None if r is None else r[0]

    def scan(self, table):
        return [r[0] for r in self.c.execute("SELECT body FROM rec WHERE tbl=%s ORDER BY seq", (table,))]


class PgRepo:
    def __init__(self, dsn, schema="public", max_size=10):
        self._pool = ConnectionPool(conninfo=dsn, min_size=1, max_size=max_size,
                                    kwargs={"options": _options(schema)}, open=False)
        self._pool.open(wait=True, timeout=30)

    def close(self):
        self._pool.close()

    @contextmanager
    def tx(self):
        with self._pool.connection() as conn:
            with conn.transaction():
                conn.execute("SELECT pg_advisory_xact_lock(%s)", (TX_LOCK,))
                yield _PgTx(conn)
