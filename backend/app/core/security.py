"""
Authentication & project-scoped authorization foundation.

Uses Python standard library PBKDF2-HMAC-SHA256 (310k iterations, per-user salt)
for password hashing and HS256 signed JWT tokens without extra binary dependencies.

Never trusts client-supplied `author_id` or user IDs in request bodies.
"""
import base64
import datetime
import hashlib
import hmac
import json
import secrets
import time
import uuid
from typing import Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db

_PBKDF2_ITERATIONS = 310_000
_bearer_scheme = HTTPBearer(auto_error=False)
# Bounded in-memory JWT revocation store (jti -> exp timestamp) for single-worker logout invalidation.
_revoked_jtis: dict[str, int] = {}


def revoke_token_jti(jti: str, exp: int) -> None:
    now = int(time.time())
    # Prune expired entries opportunistically
    expired = [k for k, v in _revoked_jtis.items() if v <= now]
    for k in expired:
        _revoked_jtis.pop(k, None)
    if jti and exp > now:
        _revoked_jtis[jti] = exp


def is_token_revoked(jti: str) -> bool:
    if not jti:
        return False
    exp = _revoked_jtis.get(jti)
    if exp is None:
        return False
    if exp <= int(time.time()):
        _revoked_jtis.pop(jti, None)
        return False
    return True

# Role hierarchy for project-scoped authorization
ROLE_RANK = {
    "viewer": 1,
    "researcher": 2,
    "editor": 3,
    "admin": 4,
    "owner": 5,
}


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def hash_password(password: str) -> str:
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${_PBKDF2_ITERATIONS}${_b64url_encode(salt)}${_b64url_encode(digest)}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        scheme, iter_str, salt_b64, digest_b64 = stored_hash.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        iterations = int(iter_str)
        salt = _b64url_decode(salt_b64)
        expected = _b64url_decode(digest_b64)
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def create_access_token(user_id: str, email: str, display_name: str, expires_minutes: Optional[int] = None) -> str:
    now = int(time.time())
    ttl = (expires_minutes if expires_minutes is not None else settings.JWT_EXPIRE_MINUTES) * 60
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "sub": user_id,
        "email": email,
        "name": display_name,
        "iat": now,
        "exp": now + ttl,
        "jti": uuid.uuid4().hex[:16],
    }
    signing_input = f"{_b64url_encode(json.dumps(header, separators=(',', ':')).encode())}.{_b64url_encode(json.dumps(payload, separators=(',', ':')).encode())}"
    sig = hmac.new(settings.JWT_SECRET.encode("utf-8"), signing_input.encode("ascii"), hashlib.sha256).digest()
    return f"{signing_input}.{_b64url_encode(sig)}"


def decode_access_token(token: str) -> dict:
    try:
        parts = token.split(".")
        if len(parts) != 3:
            raise ValueError("Malformed token.")
        header_b64, payload_b64, sig_b64 = parts
        signing_input = f"{header_b64}.{payload_b64}"
        expected_sig = hmac.new(
            settings.JWT_SECRET.encode("utf-8"), signing_input.encode("ascii"), hashlib.sha256
        ).digest()
        actual_sig = _b64url_decode(sig_b64)
        if not hmac.compare_digest(actual_sig, expected_sig):
            raise ValueError("Invalid token signature.")
        header = json.loads(_b64url_decode(header_b64))
        if header.get("alg") != "HS256":
            raise ValueError("Unsupported algorithm.")
        payload = json.loads(_b64url_decode(payload_b64))
        exp = int(payload.get("exp", 0))
        if exp <= int(time.time()):
            raise ValueError("Token expired.")
        if not payload.get("sub"):
            raise ValueError("Missing subject.")
        if is_token_revoked(str(payload.get("jti", ""))):
            raise ValueError("Token has been revoked.")
        return payload
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid or expired authentication token: {exc}",
            headers={"WWW-Authenticate": "Bearer"},
        )


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
    db: AsyncSession = Depends(get_db),
):
    """Require a valid signed Bearer JWT and load the active UserRecord."""
    if not credentials or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Provide a valid Bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    payload = decode_access_token(credentials.credentials)
    from app.core.auth_store import is_token_revoked_db
    if await is_token_revoked_db(db, str(payload.get("jti", ""))):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token: Token has been revoked.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    from app.models.db_models import UserRecord

    user = await db.get(UserRecord, payload["sub"])
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authenticated user account not found or inactive.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


async def get_optional_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
    db: AsyncSession = Depends(get_db),
):
    """Return the authenticated UserRecord when a Bearer token is provided, or None if omitted.
    Invalid or expired tokens still raise 401.
    """
    if not credentials:
        return None
    if credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication scheme. Provide a Bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    payload = decode_access_token(credentials.credentials)
    from app.core.auth_store import is_token_revoked_db
    if await is_token_revoked_db(db, str(payload.get("jti", ""))):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token: Token has been revoked.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    from app.models.db_models import UserRecord

    user = await db.get(UserRecord, payload["sub"])
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authenticated user account not found or inactive.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


async def require_admin_user(current_user=Depends(get_current_user)):
    """Require an active authenticated user with server-side administrator privileges."""
    if not bool(getattr(current_user, "is_admin", False)):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator privileges are required to access this resource.",
        )
    return current_user


async def get_project_role(db: AsyncSession, user_id: str, project_id: str) -> Optional[str]:
    """Return user's role in a project, treating project.owner_id as owner."""
    from app.models.db_models import ProjectMemberRecord, ProjectRecord

    proj = await db.get(ProjectRecord, project_id)
    if not proj:
        return None
    if proj.owner_id == user_id:
        return "owner"
    member = (
        await db.execute(
            select(ProjectMemberRecord).where(
                ProjectMemberRecord.project_id == project_id,
                ProjectMemberRecord.user_id == user_id,
            )
        )
    ).scalar_one_or_none()
    return member.role if member else None


async def require_project_access(
    db: AsyncSession,
    user_id: str,
    project_id: str,
    min_role: str = "viewer",
) -> str:
    """Enforce project existence, membership, and minimum role rank server-side."""
    from app.models.db_models import ProjectRecord

    proj = await db.get(ProjectRecord, project_id)
    if not proj:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Project '{project_id}' not found.")
    role = await get_project_role(db, user_id, project_id)
    if role is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this project.",
        )
    if ROLE_RANK.get(role, 0) < ROLE_RANK.get(min_role, 1):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Insufficient permissions: '{min_role}' role or higher is required.",
        )
    return role


async def list_accessible_project_ids(db: AsyncSession, user_id: str) -> list[str]:
    """Return all project IDs where the user is owner or a member."""
    from app.models.db_models import ProjectMemberRecord, ProjectRecord

    owned = (
        await db.execute(select(ProjectRecord.id).where(ProjectRecord.owner_id == user_id))
    ).scalars().all()
    member_of = (
        await db.execute(
            select(ProjectMemberRecord.project_id).where(ProjectMemberRecord.user_id == user_id)
        )
    ).scalars().all()
    return sorted(set(owned) | set(member_of))


async def require_sequence_access(
    db: AsyncSession,
    user_id: str,
    sequence_id: str,
    min_role: str = "viewer",
):
    """Verify sequence exists and authenticated user holds min_role in its owning project."""
    from app.models.db_models import SequenceRecord

    seq = await db.get(SequenceRecord, sequence_id)
    if not seq:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Plasmid '{sequence_id}' not found.",
        )
    proj_id = seq.project_id or "default_project"
    await require_project_access(db, user_id, proj_id, min_role=min_role)
    return seq


def utcnow() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
