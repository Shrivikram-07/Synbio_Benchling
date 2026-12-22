"""Phase 10 shared database-backed authentication state for multi-worker deployments."""
import datetime
from sqlalchemy import Column, DateTime, Index, Integer, String
from app.database import Base


def _utcnow():
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)


class RevokedTokenRecord(Base):
    """Shared JWT revocation list keyed by `jti` (survives restarts & multiple workers)."""

    __tablename__ = "revoked_tokens"

    jti = Column(String(64), primary_key=True)
    expires_at = Column(Integer, nullable=False)
    revoked_at = Column(DateTime, nullable=False, default=_utcnow)

    __table_args__ = (
        Index("ix_revoked_tokens_expires_at", "expires_at"),
    )


class AuthRateEventRecord(Base):
    """Shared sliding-window rate-limit and failed-login events across workers."""

    __tablename__ = "auth_rate_events"

    id = Column(String(64), primary_key=True)
    bucket_key = Column(String(255), nullable=False)
    occurred_at = Column(Integer, nullable=False)

    __table_args__ = (
        Index("ix_auth_rate_events_bucket_time", "bucket_key", "occurred_at"),
        Index("ix_auth_rate_events_occurred_at", "occurred_at"),
    )
