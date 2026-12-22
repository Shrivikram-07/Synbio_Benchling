"""
PostgreSQL transactional advisory lock helper for race-free human-readable ID generation.

On PostgreSQL, `pg_advisory_xact_lock(hashtext(:ns))` serializes code assignment per
namespace within the current transaction and releases automatically on COMMIT/ROLLBACK.
On SQLite (single-writer), this is a clean no-op.
"""
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


async def acquire_code_lock(db: AsyncSession, namespace: str) -> None:
    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        await db.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:ns))"),
            {"ns": f"syndatax_code:{namespace}"},
        )
