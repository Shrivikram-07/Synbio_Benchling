"""
Shared database-backed authentication state helpers (multi-worker safe).

Uses the existing async SQLAlchemy database (PostgreSQL in production, SQLite in dev/tests)
so JWT revocation, login failure lockouts, and rate limits are shared across workers and
survive process restarts without requiring an extra Redis service.
"""
import datetime
import time
import uuid
from typing import Tuple

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.auth_state import AuthRateEventRecord, RevokedTokenRecord


async def revoke_token_jti_db(db: AsyncSession, jti: str, exp: int) -> None:
    """Persist a revoked JWT `jti` until its expiration timestamp."""
    if not jti:
        return
    now = int(time.time())
    # Opportunistic cleanup of already-expired revocations
    await db.execute(delete(RevokedTokenRecord).where(RevokedTokenRecord.expires_at <= now))
    if exp <= now:
        await db.commit()
        return
    existing = await db.get(RevokedTokenRecord, jti)
    if not existing:
        db.add(
            RevokedTokenRecord(
                jti=jti,
                expires_at=int(exp),
                revoked_at=datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None),
            )
        )
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()


async def is_token_revoked_db(db: AsyncSession, jti: str) -> bool:
    """Check whether a JWT `jti` has been revoked across any worker."""
    if not jti:
        return False
    now = int(time.time())
    row = await db.get(RevokedTokenRecord, jti)
    if not row:
        return False
    if row.expires_at <= now:
        await db.execute(delete(RevokedTokenRecord).where(RevokedTokenRecord.jti == jti))
        await db.commit()
        return False
    return True


async def count_rate_events_db(db: AsyncSession, key: str, window_seconds: int) -> int:
    """Count events inside the sliding window `[now - window_seconds, now]`."""
    cutoff = int(time.time()) - window_seconds
    count = (
        await db.execute(
            select(func.count(AuthRateEventRecord.id)).where(
                AuthRateEventRecord.bucket_key == key,
                AuthRateEventRecord.occurred_at > cutoff,
            )
        )
    ).scalar_one()
    return int(count or 0)


async def record_rate_event_db(db: AsyncSession, key: str, window_seconds: int) -> None:
    """Record a rate-limit or failed-login event and prune stale rows for this bucket."""
    now = int(time.time())
    cutoff = now - max(window_seconds, 60)
    await db.execute(
        delete(AuthRateEventRecord).where(
            AuthRateEventRecord.bucket_key == key,
            AuthRateEventRecord.occurred_at <= cutoff,
        )
    )
    db.add(
        AuthRateEventRecord(
            id=f"rev_{uuid.uuid4().hex[:16]}",
            bucket_key=key,
            occurred_at=now,
        )
    )
    await db.commit()


async def check_rate_limit_db(db: AsyncSession, key: str, max_requests: int, window_seconds: int) -> Tuple[bool, int]:
    """Sliding-window rate limit check shared across workers. Returns (allowed, retry_after_s)."""
    now = int(time.time())
    cutoff = now - window_seconds
    await db.execute(
        delete(AuthRateEventRecord).where(
            AuthRateEventRecord.bucket_key == key,
            AuthRateEventRecord.occurred_at <= cutoff,
        )
    )
    rows = (
        await db.execute(
            select(AuthRateEventRecord.occurred_at)
            .where(AuthRateEventRecord.bucket_key == key)
            .order_by(AuthRateEventRecord.occurred_at.asc())
        )
    ).scalars().all()
    if len(rows) >= max_requests:
        oldest = int(rows[0])
        retry_after = max(1, (oldest + window_seconds) - now + 1)
        await db.commit()
        return False, retry_after
    db.add(
        AuthRateEventRecord(
            id=f"rev_{uuid.uuid4().hex[:16]}",
            bucket_key=key,
            occurred_at=now,
        )
    )
    await db.commit()
    return True, 0


async def clear_rate_events_db(db: AsyncSession, key: str) -> None:
    await db.execute(delete(AuthRateEventRecord).where(AuthRateEventRecord.bucket_key == key))
    await db.commit()
