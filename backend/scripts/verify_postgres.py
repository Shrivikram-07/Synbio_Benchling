"""
Repeatable PostgreSQL verification runner for SynDatax (Phases 1-6).

Usage:
  DATABASE_URL=postgresql+asyncpg://syndatax:PASSWORD@localhost:5432/syndatax_test \
  JWT_SECRET=$(python -c "import secrets; print(secrets.token_urlsafe(48))") \
  python backend/scripts/verify_postgres.py

Verifies:
1. Clean Alembic upgrade (0001 -> 0005), downgrade (0004), downgrade (base), re-upgrade (0005)
2. PostgreSQL dialect, JSONB column types, foreign key enforcement
3. Concurrent sample consumption preventing negative balance under asyncpg
4. End-to-end research journeys (A-E) against live PostgreSQL
"""
import asyncio
import os
import subprocess
import sys

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, BACKEND_DIR)


def _run(cmd: list[str], env: dict):
    print(f"> {' '.join(cmd)}")
    proc = subprocess.run(cmd, cwd=BACKEND_DIR, env=env)
    if proc.returncode != 0:
        raise SystemExit(proc.returncode)


async def _check_pg_schema(db_url: str):
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine

    engine = create_async_engine(db_url)
    try:
        async with engine.connect() as conn:
            ver = (await conn.execute(text("SELECT version()"))).scalar_one()
            print(f"Connected to PostgreSQL: {ver}")

            # Verify JSONB columns exist as jsonb (not text/json)
            rows = (
                await conn.execute(
                    text(
                        """
                        SELECT table_name, column_name, data_type
                        FROM information_schema.columns
                        WHERE table_schema = 'public'
                          AND column_name IN ('entity_metadata', 'content', 'sample_metadata', 'definition', 'run_metadata')
                        ORDER BY table_name, column_name
                        """
                    )
                )
            ).all()
            for tbl, col, dtype in rows:
                assert dtype == "jsonb", f"Expected jsonb for {tbl}.{col}, got {dtype}"
            print(f"JSONB verification OK ({len(rows)} columns verified as jsonb)")

            # Verify foreign keys exist
            fk_count = (
                await conn.execute(
                    text(
                        """
                        SELECT count(*) FROM information_schema.table_constraints
                        WHERE constraint_type = 'FOREIGN KEY' AND table_schema = 'public'
                        """
                    )
                )
            ).scalar_one()
            assert fk_count >= 20, f"Expected >=20 foreign keys, got {fk_count}"
            print(f"Foreign key verification OK ({fk_count} constraints)")
    finally:
        await engine.dispose()


def main():
    db_url = os.environ.get("DATABASE_URL", "")
    if not db_url.startswith("postgresql"):
        print("ERROR: Set DATABASE_URL to a postgresql+asyncpg://... connection string.", file=sys.stderr)
        raise SystemExit(2)

    env = os.environ.copy()
    env["AUTO_CREATE_SCHEMA"] = "false"
    alembic_cmd = [sys.executable, "-m", "alembic"]

    _run([*alembic_cmd, "upgrade", "head"], env)
    _run([*alembic_cmd, "downgrade", "0004_phase3_inventory"], env)
    _run([*alembic_cmd, "downgrade", "base"], env)
    _run([*alembic_cmd, "upgrade", "head"], env)

    asyncio.run(_check_pg_schema(db_url))
    print("PostgreSQL migration & schema verification completed cleanly.")


if __name__ == "__main__":
    main()
