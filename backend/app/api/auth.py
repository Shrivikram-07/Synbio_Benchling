import uuid
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.auth_store import (
    check_rate_limit_db,
    clear_rate_events_db,
    count_rate_events_db,
    record_rate_event_db,
    revoke_token_jti_db,
)
from app.core.security import (
    create_access_token,
    decode_access_token,
    get_current_user,
    hash_password,
    revoke_token_jti,
    utcnow,
    verify_password,
)
from app.database import get_db
from app.models.db_models import ProjectMemberRecord, ProjectRecord, UserRecord
from app.schemas.auth import AuthTokenResponse, UserDTO, UserLoginRequest, UserRegisterRequest
from app.services.db_service import DbService

router = APIRouter(prefix="/auth", tags=["Authentication"])
_logout_bearer = HTTPBearer(auto_error=False)


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _to_dto(u: UserRecord) -> UserDTO:
    return UserDTO(
        id=u.id,
        email=u.email,
        display_name=u.display_name,
        is_active=u.is_active,
        is_admin=bool(getattr(u, "is_admin", False)),
        created_at=u.created_at,
    )


@router.post("/register", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
async def register(payload: UserRegisterRequest, request: Request, db: AsyncSession = Depends(get_db)):
    """Register a local researcher account and return a signed HS256 JWT access token."""
    allowed, retry_after = await check_rate_limit_db(db, f"reg_ip:{_client_ip(request)}", max_requests=25, window_seconds=60)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many registration attempts. Please try again shortly.",
            headers={"Retry-After": str(retry_after)},
        )
    clean_email = payload.email.strip().lower()
    existing = (
        await db.execute(select(UserRecord).where(func.lower(UserRecord.email) == clean_email))
    ).scalar_one_or_none()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    try:
        pw_hash = hash_password(payload.password)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    now = utcnow()
    user = UserRecord(
        id=f"usr_{uuid.uuid4().hex[:12]}",
        email=clean_email,
        display_name=payload.display_name.strip(),
        password_hash=pw_hash,
        is_active=True,
        is_admin=False,  # Public registration can never grant admin privileges.
        created_at=now,
        updated_at=now,
    )
    db.add(user)
    await db.flush()

    # In dev mode only, optionally grant researcher membership on default_project
    if settings.ALLOW_SELF_REGISTER_DEFAULT_PROJECT:
        default_proj = await DbService.ensure_default_project(db)
        if default_proj:
            existing_mem = (
                await db.execute(
                    select(ProjectMemberRecord).where(
                        ProjectMemberRecord.project_id == default_proj.id,
                        ProjectMemberRecord.user_id == user.id,
                    )
                )
            ).scalar_one_or_none()
            if not existing_mem:
                db.add(
                    ProjectMemberRecord(
                        id=f"mem_{uuid.uuid4().hex[:12]}",
                        project_id=default_proj.id,
                        user_id=user.id,
                        email=user.email,
                        display_name=user.display_name,
                        role="researcher",
                        created_at=now,
                    )
                )

    await db.commit()
    await db.refresh(user)
    token = create_access_token(user.id, user.email, user.display_name)
    return AuthTokenResponse(access_token=token, user=_to_dto(user))


@router.post("/login", response_model=AuthTokenResponse)
async def login(payload: UserLoginRequest, request: Request, db: AsyncSession = Depends(get_db)):
    """Authenticate with email/password and receive a signed HS256 JWT."""
    ip = _client_ip(request)
    allowed, retry_after = await check_rate_limit_db(db, f"login_ip:{ip}", max_requests=25, window_seconds=60)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many sign-in attempts. Please wait and try again.",
            headers={"Retry-After": str(retry_after)},
        )

    clean_email = payload.email.strip().lower()
    fail_key = f"login_fail:{clean_email}"
    if await count_rate_events_db(db, fail_key, window_seconds=60) >= 5:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Account temporarily locked after repeated failed sign-in attempts. Try again in 60 seconds.",
            headers={"Retry-After": "60"},
        )

    user = (
        await db.execute(select(UserRecord).where(func.lower(UserRecord.email) == clean_email))
    ).scalar_one_or_none()
    if not user or not user.is_active or not verify_password(payload.password, user.password_hash):
        await record_rate_event_db(db, fail_key, window_seconds=60)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    await clear_rate_events_db(db, fail_key)
    token = create_access_token(user.id, user.email, user.display_name)
    return AuthTokenResponse(access_token=token, user=_to_dto(user))


@router.post("/logout")
async def logout(
    credentials: HTTPAuthorizationCredentials = Depends(_logout_bearer),
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Revoke the current Bearer JWT token immediately across all workers."""
    if credentials and credentials.credentials:
        payload = decode_access_token(credentials.credentials)
        jti = str(payload.get("jti", ""))
        exp = int(payload.get("exp", 0))
        revoke_token_jti(jti, exp)
        await revoke_token_jti_db(db, jti, exp)
    return {"status": "logged_out"}


@router.get("/me", response_model=UserDTO)
async def get_me(current_user: UserRecord = Depends(get_current_user)):
    """Return the currently authenticated user profile."""
    return _to_dto(current_user)
