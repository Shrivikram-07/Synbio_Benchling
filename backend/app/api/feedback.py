"""User feedback submission APIs and admin-only feedback management endpoints."""
import csv
import io
import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import asc, desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth_store import check_rate_limit_db
from app.core.security import get_current_user, require_admin_user, utcnow
from app.database import get_db
from app.models.db_models import UserRecord
from app.models.feedback import (
    FEEDBACK_CATEGORIES,
    FEEDBACK_STATUSES,
    AdminAuditLogRecord,
    FeedbackRecord,
)
from app.schemas.feedback import (
    FeedbackAdminListResponse,
    FeedbackAdminOut,
    FeedbackAdminUpdateRequest,
    FeedbackAnalyticsResponse,
    FeedbackCategory,
    FeedbackCreateRequest,
    FeedbackStatus,
    FeedbackUserListResponse,
    FeedbackUserOut,
)

router = APIRouter(prefix="/feedback", tags=["Feedback"])
admin_router = APIRouter(prefix="/admin/feedback", tags=["Admin Feedback"])

_ALLOWED_SORTS = {
    "created_at": FeedbackRecord.created_at,
    "updated_at": FeedbackRecord.updated_at,
    "rating": FeedbackRecord.rating,
    "status": FeedbackRecord.status,
    "category": FeedbackRecord.category,
}

_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _csv_safe(value: Optional[object]) -> str:
    """Neutralize spreadsheet formula injection when exporting untrusted text to CSV."""
    if value is None:
        return ""
    text = str(value)
    if text and text[0] in _CSV_FORMULA_PREFIXES:
        return "'" + text
    return text


def _to_user_out(rec: FeedbackRecord) -> FeedbackUserOut:
    return FeedbackUserOut(
        id=rec.id,
        category=rec.category,  # type: ignore[arg-type]
        subject=rec.subject,
        message=rec.message,
        rating=rec.rating,
        module=rec.module,
        status=rec.status,  # type: ignore[arg-type]
        created_at=rec.created_at,
        updated_at=rec.updated_at,
        resolved_at=rec.resolved_at,
    )


def _to_admin_out(rec: FeedbackRecord) -> FeedbackAdminOut:
    return FeedbackAdminOut(
        id=rec.id,
        user_id=rec.user_id,
        category=rec.category,  # type: ignore[arg-type]
        subject=rec.subject,
        message=rec.message,
        name=rec.name,
        submitter_display=rec.name if rec.name else "Anonymous",
        email=rec.email,
        rating=rec.rating,
        module=rec.module,
        device_category=rec.device_category,
        status=rec.status,  # type: ignore[arg-type]
        admin_notes=rec.admin_notes,
        created_at=rec.created_at,
        updated_at=rec.updated_at,
        resolved_at=rec.resolved_at,
    )


def _parse_iso_date(raw: Optional[str], end_of_day: bool = False) -> Optional[datetime]:
    if not raw or not raw.strip():
        return None
    s = raw.strip()
    try:
        if len(s) == 10:
            dt = datetime.strptime(s, "%Y-%m-%d")
            if end_of_day:
                dt = dt.replace(hour=23, minute=59, second=59, microsecond=999999)
            return dt
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is not None:
            dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
        return dt
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid date filter '{s}'. Use YYYY-MM-DD or ISO-8601 format.",
        )


def _build_admin_filters(
    q: Optional[str],
    status_filter: Optional[FeedbackStatus],
    category: Optional[FeedbackCategory],
    rating: Optional[int],
    module: Optional[str],
    date_from: Optional[str],
    date_to: Optional[str],
):
    conditions = []
    if status_filter:
        conditions.append(FeedbackRecord.status == status_filter)
    if category:
        conditions.append(FeedbackRecord.category == category)
    if rating is not None:
        conditions.append(FeedbackRecord.rating == rating)
    if module and module.strip():
        conditions.append(FeedbackRecord.module == module.strip().lower())
    dt_from = _parse_iso_date(date_from, end_of_day=False)
    if dt_from:
        conditions.append(FeedbackRecord.created_at >= dt_from)
    dt_to = _parse_iso_date(date_to, end_of_day=True)
    if dt_to:
        conditions.append(FeedbackRecord.created_at <= dt_to)
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        conditions.append(
            or_(
                FeedbackRecord.subject.ilike(pattern),
                FeedbackRecord.message.ilike(pattern),
                FeedbackRecord.name.ilike(pattern),
                FeedbackRecord.email.ilike(pattern),
            )
        )
    return conditions


async def _record_audit(
    db: AsyncSession,
    admin_user_id: str,
    action: str,
    target_id: Optional[str],
    details: dict,
) -> None:
    db.add(
        AdminAuditLogRecord(
            id=f"aud_{uuid.uuid4().hex[:16]}",
            admin_user_id=admin_user_id,
            action=action,
            target_id=target_id,
            details=details,
            created_at=utcnow(),
        )
    )


# ---------------------------------------------------------------------------
# Authenticated User Endpoints
# ---------------------------------------------------------------------------


@router.post("", response_model=FeedbackUserOut, status_code=status.HTTP_201_CREATED)
async def submit_feedback(
    payload: FeedbackCreateRequest,
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Submit user feedback securely (status and admin_notes are strictly server-controlled)."""
    allowed, retry_after = await check_rate_limit_db(
        db,
        f"feedback_submit:{current_user.id}",
        max_requests=10,
        window_seconds=600,
    )
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Feedback submission limit reached. Please wait before submitting again.",
            headers={"Retry-After": str(retry_after)},
        )

    now = utcnow()
    rec = FeedbackRecord(
        id=f"fb_{uuid.uuid4().hex[:16]}",
        user_id=current_user.id,
        category=payload.category,
        subject=payload.subject,
        message=payload.message,
        name=payload.name,
        email=payload.email,
        rating=payload.rating,
        module=payload.module,
        device_category=payload.device_category,
        status="new",
        admin_notes=None,
        created_at=now,
        updated_at=now,
        resolved_at=None,
    )
    db.add(rec)
    await db.commit()
    await db.refresh(rec)
    return _to_user_out(rec)


@router.get("/mine", response_model=FeedbackUserListResponse)
async def list_my_feedback(
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: UserRecord = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return only the authenticated user's own feedback (never exposes admin notes)."""
    total = (
        await db.execute(
            select(func.count(FeedbackRecord.id)).where(FeedbackRecord.user_id == current_user.id)
        )
    ).scalar_one()
    rows = (
        await db.execute(
            select(FeedbackRecord)
            .where(FeedbackRecord.user_id == current_user.id)
            .order_by(desc(FeedbackRecord.created_at))
            .limit(limit)
            .offset(offset)
        )
    ).scalars().all()
    return FeedbackUserListResponse(
        total=int(total or 0),
        limit=limit,
        offset=offset,
        items=[_to_user_out(r) for r in rows],
    )


# ---------------------------------------------------------------------------
# Admin-Only Endpoints (server-side is_admin check on every request)
# ---------------------------------------------------------------------------


@admin_router.get("/analytics", response_model=FeedbackAnalyticsResponse)
async def get_feedback_analytics(
    _admin: UserRecord = Depends(require_admin_user),
    db: AsyncSession = Depends(get_db),
):
    """Compute real-time feedback counts and average rating from PostgreSQL."""
    total = (await db.execute(select(func.count(FeedbackRecord.id)))).scalar_one()

    status_rows = (
        await db.execute(
            select(FeedbackRecord.status, func.count(FeedbackRecord.id)).group_by(FeedbackRecord.status)
        )
    ).all()
    by_status = {s: 0 for s in FEEDBACK_STATUSES}
    for st, cnt in status_rows:
        if st in by_status:
            by_status[st] = int(cnt)

    cat_rows = (
        await db.execute(
            select(FeedbackRecord.category, func.count(FeedbackRecord.id)).group_by(FeedbackRecord.category)
        )
    ).all()
    by_category = {c: 0 for c in FEEDBACK_CATEGORIES}
    for cat, cnt in cat_rows:
        if cat in by_category:
            by_category[cat] = int(cnt)

    avg_row = (
        await db.execute(
            select(func.avg(FeedbackRecord.rating), func.count(FeedbackRecord.rating)).where(
                FeedbackRecord.rating.is_not(None)
            )
        )
    ).one()
    avg_rating = round(float(avg_row[0]), 2) if avg_row[0] is not None else None
    rated_count = int(avg_row[1] or 0)

    return FeedbackAnalyticsResponse(
        total=int(total or 0),
        by_status=by_status,
        by_category=by_category,
        average_rating=avg_rating,
        rated_count=rated_count,
    )


@admin_router.get("/export")
async def export_feedback_csv(
    q: Optional[str] = Query(default=None, max_length=200),
    status_filter: Optional[FeedbackStatus] = Query(default=None, alias="status"),
    category: Optional[FeedbackCategory] = Query(default=None),
    rating: Optional[int] = Query(default=None, ge=1, le=5),
    module: Optional[str] = Query(default=None, max_length=64),
    date_from: Optional[str] = Query(default=None, max_length=32),
    date_to: Optional[str] = Query(default=None, max_length=32),
    admin: UserRecord = Depends(require_admin_user),
    db: AsyncSession = Depends(get_db),
):
    """Export filtered feedback records as a formula-safe UTF-8 CSV file."""
    conditions = _build_admin_filters(q, status_filter, category, rating, module, date_from, date_to)
    stmt = select(FeedbackRecord).order_by(desc(FeedbackRecord.created_at)).limit(5000)
    if conditions:
        stmt = stmt.where(*conditions)
    rows = (await db.execute(stmt)).scalars().all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "id",
            "created_at",
            "updated_at",
            "resolved_at",
            "status",
            "category",
            "rating",
            "module",
            "device_category",
            "submitter",
            "email",
            "user_id",
            "subject",
            "message",
            "admin_notes",
        ]
    )
    for r in rows:
        writer.writerow(
            [
                _csv_safe(r.id),
                _csv_safe(r.created_at.isoformat() if r.created_at else ""),
                _csv_safe(r.updated_at.isoformat() if r.updated_at else ""),
                _csv_safe(r.resolved_at.isoformat() if r.resolved_at else ""),
                _csv_safe(r.status),
                _csv_safe(r.category),
                _csv_safe(r.rating if r.rating is not None else ""),
                _csv_safe(r.module),
                _csv_safe(r.device_category),
                _csv_safe(r.name or "Anonymous"),
                _csv_safe(r.email),
                _csv_safe(r.user_id),
                _csv_safe(r.subject),
                _csv_safe(r.message),
                _csv_safe(r.admin_notes),
            ]
        )

    await _record_audit(
        db,
        admin.id,
        "feedback.export",
        None,
        {"row_count": len(rows), "filtered_status": status_filter, "filtered_category": category},
    )
    await db.commit()

    return Response(
        content=buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="syndatax_feedback.csv"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


@admin_router.get("", response_model=FeedbackAdminListResponse)
async def list_admin_feedback(
    q: Optional[str] = Query(default=None, max_length=200),
    status_filter: Optional[FeedbackStatus] = Query(default=None, alias="status"),
    category: Optional[FeedbackCategory] = Query(default=None),
    rating: Optional[int] = Query(default=None, ge=1, le=5),
    module: Optional[str] = Query(default=None, max_length=64),
    date_from: Optional[str] = Query(default=None, max_length=32),
    date_to: Optional[str] = Query(default=None, max_length=32),
    sort_by: str = Query(default="created_at"),
    sort_dir: str = Query(default="desc"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _admin: UserRecord = Depends(require_admin_user),
    db: AsyncSession = Depends(get_db),
):
    """Search, filter, sort, and paginate all feedback records for administrators."""
    conditions = _build_admin_filters(q, status_filter, category, rating, module, date_from, date_to)

    count_stmt = select(func.count(FeedbackRecord.id))
    data_stmt = select(FeedbackRecord)
    if conditions:
        count_stmt = count_stmt.where(*conditions)
        data_stmt = data_stmt.where(*conditions)

    sort_col = _ALLOWED_SORTS.get(sort_by, FeedbackRecord.created_at)
    order_fn = asc if sort_dir.lower() == "asc" else desc

    total = (await db.execute(count_stmt)).scalar_one()
    rows = (
        await db.execute(data_stmt.order_by(order_fn(sort_col), desc(FeedbackRecord.id)).limit(limit).offset(offset))
    ).scalars().all()

    return FeedbackAdminListResponse(
        total=int(total or 0),
        limit=limit,
        offset=offset,
        items=[_to_admin_out(r) for r in rows],
    )


@admin_router.get("/{feedback_id}", response_model=FeedbackAdminOut)
async def get_admin_feedback(
    feedback_id: str,
    _admin: UserRecord = Depends(require_admin_user),
    db: AsyncSession = Depends(get_db),
):
    rec = await db.get(FeedbackRecord, feedback_id)
    if not rec:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Feedback record not found.")
    return _to_admin_out(rec)


@admin_router.patch("/{feedback_id}", response_model=FeedbackAdminOut)
async def update_admin_feedback(
    feedback_id: str,
    payload: FeedbackAdminUpdateRequest,
    admin: UserRecord = Depends(require_admin_user),
    db: AsyncSession = Depends(get_db),
):
    rec = await db.get(FeedbackRecord, feedback_id)
    if not rec:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Feedback record not found.")

    audit_details: dict = {}
    fields_set = payload.model_fields_set

    if "status" in fields_set and payload.status is not None and payload.status != rec.status:
        audit_details["old_status"] = rec.status
        audit_details["new_status"] = payload.status
        rec.status = payload.status
        if payload.status == "resolved":
            rec.resolved_at = utcnow()
        else:
            rec.resolved_at = None

    if "admin_notes" in fields_set:
        audit_details["notes_updated"] = True
        rec.admin_notes = payload.admin_notes

    rec.updated_at = utcnow()
    if audit_details:
        await _record_audit(db, admin.id, "feedback.update", rec.id, audit_details)

    await db.commit()
    await db.refresh(rec)
    return _to_admin_out(rec)


@admin_router.delete("/{feedback_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_admin_feedback(
    feedback_id: str,
    admin: UserRecord = Depends(require_admin_user),
    db: AsyncSession = Depends(get_db),
):
    rec = await db.get(FeedbackRecord, feedback_id)
    if not rec:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Feedback record not found.")
    await _record_audit(
        db,
        admin.id,
        "feedback.delete",
        rec.id,
        {"category": rec.category, "status": rec.status},
    )
    await db.delete(rec)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
