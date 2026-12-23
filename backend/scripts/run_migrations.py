"""
Cluster-safe Alembic migration runner for container deployments (e.g. Render free tier).

Acquires a PostgreSQL session advisory lock before running `alembic upgrade head`,
so concurrent container starts can never race on schema migrations. Logs the
resulting Alembic revision without ever printing database credentials.
"""
import asyncio
import os
import subprocess
import sys

# Ensure backend root is importable when invoked as `python scripts/run_migrations.py`
BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from app.config import get_database_connect_args, settings

_LOCK_KEY = 420_918_771  # Stable positive bigint key for SynDatax Alembic migrations


def _run_alembic(*args: str) -> int:
    proc = subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=BACKEND_DIR,
        check=False,
    )
    return proc.returncode


async def main() -> int:
    url = settings.DATABASE_URL
    if url.startswith("sqlite"):
        print("SQLite detected; running alembic upgrade head directly.")
        rc = _run_alembic("upgrade", "head")
        if rc == 0:
            _run_alembic("current")
        return rc

    print("Acquiring PostgreSQL migration advisory lock...")
    engine = create_async_engine(
        url,
        poolclass=NullPool,
        connect_args=get_database_connect_args(),
    )
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT pg_advisory_lock(:k)"), {"k": _LOCK_KEY})
            try:
                print("Advisory lock acquired; running alembic upgrade head...")
                rc = _run_alembic("upgrade", "head")
                if rc != 0:
                    print(f"ERROR: alembic upgrade head failed with exit code {rc}", file=sys.stderr)
                    return rc
                print("Checking current Alembic revision...")
                rc_cur = _run_alembic("current")
                if rc_cur != 0:
                    return rc_cur
                print("Alembic migrations verified successfully.")
                return 0
            finally:
                await conn.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": _LOCK_KEY})
    finally:
        await engine.dispose()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
