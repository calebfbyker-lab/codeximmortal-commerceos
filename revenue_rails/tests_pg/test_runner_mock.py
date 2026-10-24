import asyncio
import importlib
import sys
import types
import pytest


def test_migration_runner_contract():
    """Runs apply() against a fake asyncpg connection: verifies ordering,
    transactional boundaries, and idempotency without any database."""
    executed = []

    class FakeTransaction:
        def __init__(self, conn):
            self.conn = conn

        async def __aenter__(self):
            assert not self.conn.in_tx, 'nested transaction attempted'
            self.conn.in_tx = True
            executed.append('<BEGIN>')

        async def __aexit__(self, *exc):
            self.conn.in_tx = False
            executed.append('<ROLLBACK>' if exc[0] else '<COMMIT>')
            return False

    class FakeConn:
        def __init__(self, migrated):
            self.migrated = migrated
            self.in_tx = False

        async def execute(self, sql, *args):
            if sql.startswith('CREATE TABLE IF NOT EXISTS schema_migrations'):
                assert not self.in_tx, 'bootstrap must run outside migration transaction'
                executed.append('[bootstrap]')
                return 'OK'
            if sql.startswith('INSERT INTO schema_migrations'):
                assert self.in_tx, 'ledger insert must be transactional'
                executed.append(f'[ledger {args[0]}]')
                return 'OK'
            assert self.in_tx, 'migration DDL must run inside a transaction'
            executed.append('[ddl-batch]')
            return 'OK'

        async def fetch(self, sql, *args):
            assert sql.startswith('SELECT name FROM schema_migrations')
            return [{'name': n} for n in self.migrated]

        def transaction(self):
            return FakeTransaction(self)

        async def close(self):
            pass

    state = {'migrated': []}

    async def connect(dsn):
        return FakeConn(state['migrated'])

    fake = types.ModuleType('asyncpg')
    fake.connect = connect
    saved = sys.modules.get('asyncpg')
    sys.modules['asyncpg'] = fake
    try:
        import revenue_rails.migrations.apply as apply_mod
        importlib.reload(apply_mod)
        asyncio.run(apply_mod.apply('mock-dsn'))
    finally:
        if saved is not None:
            sys.modules['asyncpg'] = saved
        else:
            sys.modules.pop('asyncpg', None)

    run1 = list(executed)
    assert run1[0] == '[bootstrap]'
    assert run1[1] == '<BEGIN>'
    assert run1.index('[ledger 001_init.sql]') < run1.index('<COMMIT>')
    assert run1.index('[ledger 001_init.sql]') < run1.index('[ledger 002_offers_quotes.sql]')
    assert run1.count('<BEGIN>') == 2 and run1.count('<COMMIT>') == 2
    assert run1.count('[ddl-batch]') == 2

    executed.clear()
    state['migrated'] = ['001_init.sql', '002_offers_quotes.sql']
    sys.modules['asyncpg'] = fake
    try:
        importlib.reload(apply_mod)
        asyncio.run(apply_mod.apply('mock-dsn'))
    finally:
        if saved is not None:
            sys.modules['asyncpg'] = saved
        else:
            sys.modules.pop('asyncpg', None)

    assert executed == ['[bootstrap]'], \
        f're-run must be a no-op (bootstrap only), got {executed}'
