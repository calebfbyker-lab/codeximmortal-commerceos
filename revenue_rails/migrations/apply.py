import asyncio
from pathlib import Path
import asyncpg

MIGRATIONS_DIR = Path(__file__).parent

async def apply(dsn):
    conn = await asyncpg.connect(dsn)
    try:
        await conn.execute("""CREATE TABLE IF NOT EXISTS schema_migrations(
            name TEXT PRIMARY KEY,
            applied_at TIMESTAMPTZ NOT NULL DEFAULT now())""")
        applied = {r['name'] for r in await conn.fetch("SELECT name FROM schema_migrations")}
        for path in sorted(MIGRATIONS_DIR.glob('[0-9][0-9][0-9]_*.sql')):
            if path.name in applied:
                continue
            async with conn.transaction():
                await conn.execute(path.read_text())
                await conn.execute("INSERT INTO schema_migrations(name) VALUES($1)", path.name)
            print(f'applied {path.name}')
    finally:
        await conn.close()

if __name__ == '__main__':
    import os
    asyncio.run(apply(os.environ['REVENUE_PG_DSN']))
