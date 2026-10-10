"""Transactional record stores sharing one contract.

Rows are JSON documents addressed by (table, id) with named unique keys.
MemoryRepo and SqliteRepo are sandbox implementations; repo_pg.PgRepo is the
PostgreSQL implementation. All must pass tests_commerce.
Callers must not catch Conflict inside a transaction and continue, and must
not open a nested transaction.
"""
import copy
import json
import sqlite3
import threading
from contextlib import contextmanager
from .errors import Conflict, NotFound


class _MemoryTx:
    def __init__(self, repo):
        self.r = repo

    def insert(self, table, id, row, uniques=None):
        uniques = uniques or {}
        if (table, id) in self.r._rows:
            raise Conflict("duplicate id")
        if any((table, n, v) in self.r._uniq for n, v in uniques.items()):
            raise Conflict("duplicate unique key")
        self.r._rows[(table, id)] = copy.deepcopy(row)
        for n, v in uniques.items():
            self.r._uniq[(table, n, v)] = id

    def get(self, table, id):
        return copy.deepcopy(self.r._rows.get((table, id)))

    def update(self, table, id, row):
        if (table, id) not in self.r._rows:
            raise NotFound("missing row")
        self.r._rows[(table, id)] = copy.deepcopy(row)

    def by_unique(self, table, name, value):
        id = self.r._uniq.get((table, name, value))
        return None if id is None else self.get(table, id)

    def scan(self, table):
        return [copy.deepcopy(v) for (t, _), v in self.r._rows.items() if t == table]


class MemoryRepo:
    def __init__(self):
        self._rows, self._uniq = {}, {}
        self._lock = threading.RLock()

    @contextmanager
    def tx(self):
        with self._lock:
            snapshot = (copy.deepcopy(self._rows), copy.deepcopy(self._uniq))
            try:
                yield _MemoryTx(self)
            except BaseException:
                self._rows, self._uniq = snapshot
                raise


class _SqlTx:
    def __init__(self, conn):
        self.c = conn

    def insert(self, table, id, row, uniques=None):
        self.c.execute("SAVEPOINT ins")
        try:
            self.c.execute("INSERT INTO rec(tbl,id,body) VALUES(?,?,?)", (table, id, json.dumps(row, sort_keys=True)))
            for n, v in (uniques or {}).items():
                self.c.execute("INSERT INTO uniq(tbl,name,value,id) VALUES(?,?,?,?)", (table, n, v, id))
        except sqlite3.IntegrityError as exc:
            self.c.execute("ROLLBACK TO ins")
            self.c.execute("RELEASE ins")
            raise Conflict("duplicate key") from exc
        self.c.execute("RELEASE ins")

    def get(self, table, id):
        r = self.c.execute("SELECT body FROM rec WHERE tbl=? AND id=?", (table, id)).fetchone()
        return None if r is None else json.loads(r[0])

    def update(self, table, id, row):
        n = self.c.execute("UPDATE rec SET body=? WHERE tbl=? AND id=?", (json.dumps(row, sort_keys=True), table, id)).rowcount
        if n != 1:
            raise NotFound("missing row")

    def by_unique(self, table, name, value):
        r = self.c.execute("SELECT id FROM uniq WHERE tbl=? AND name=? AND value=?", (table, name, value)).fetchone()
        return None if r is None else self.get(table, r[0])

    def scan(self, table):
        return [json.loads(r[0]) for r in self.c.execute("SELECT body FROM rec WHERE tbl=? ORDER BY rowid", (table,))]


class SqliteRepo:
    def __init__(self, path):
        self.path = str(path)
        c = sqlite3.connect(self.path, timeout=30, isolation_level=None)
        try:
            c.execute("CREATE TABLE IF NOT EXISTS rec(tbl TEXT NOT NULL,id TEXT NOT NULL,body TEXT NOT NULL,PRIMARY KEY(tbl,id))")
            c.execute("CREATE TABLE IF NOT EXISTS uniq(tbl TEXT NOT NULL,name TEXT NOT NULL,value TEXT NOT NULL,id TEXT NOT NULL,PRIMARY KEY(tbl,name,value))")
        finally:
            c.close()

    @contextmanager
    def tx(self):
        c = sqlite3.connect(self.path, timeout=30, isolation_level=None)
        try:
            c.execute("BEGIN IMMEDIATE")
            try:
                yield _SqlTx(c)
                c.execute("COMMIT")
            except BaseException:
                c.execute("ROLLBACK")
                raise
        finally:
            c.close()
