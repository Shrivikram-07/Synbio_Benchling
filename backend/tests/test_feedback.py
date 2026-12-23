"""Comprehensive tests for Feedback Management System and Admin RBAC."""
import secrets
import uuid

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.security import hash_password, utcnow
from app.database import Base, get_db
from app.main import app
from app.models.db_models import UserRecord
from app.models.feedback import AdminAuditLogRecord
from scripts.provision_admin import provision_admin


@pytest_asyncio.fixture
async def feedback_client():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async def override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            yield client, session_factory
    finally:
        app.dependency_overrides.pop(get_db, None)
        await engine.dispose()


async def _register_user(client: AsyncClient, label: str) -> tuple[str, dict]:
    email = f"{label}_{uuid.uuid4().hex[:8]}@syndatax.test"
    password = f"Pw!{secrets.token_urlsafe(12)}"
    res = await client.post(
        "/api/auth/register",
        json={"email": email, "display_name": f"User {label}", "password": password, "is_admin": True},
    )
    assert res.status_code == 201, res.text
    body = res.json()
    # Public registration must NEVER grant admin privileges even if caller injects is_admin=True
    assert body["user"]["is_admin"] is False
    token = body["access_token"]
    return body["user"]["id"], {"Authorization": f"Bearer {token}"}


async def _create_admin(session_factory, client: AsyncClient) -> tuple[str, dict]:
    email = f"admin_{uuid.uuid4().hex[:8]}@syndatax.test"
    password = f"Adm!{secrets.token_urlsafe(14)}"
    now = utcnow()
    admin_id = f"usr_{uuid.uuid4().hex[:12]}"
    async with session_factory() as db:
        db.add(
            UserRecord(
                id=admin_id,
                email=email,
                display_name="Platform Admin",
                password_hash=hash_password(password),
                is_active=True,
                is_admin=True,
                created_at=now,
                updated_at=now,
            )
        )
        await db.commit()
    res = await client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    assert res.json()["user"]["is_admin"] is True
    return admin_id, {"Authorization": f"Bearer {res.json()['access_token']}"}


@pytest.mark.asyncio
async def test_unauthenticated_rejected(feedback_client):
    client, _ = feedback_client
    for method, path in [
        ("POST", "/api/feedback"),
        ("GET", "/api/feedback/mine"),
        ("GET", "/api/admin/feedback"),
        ("GET", "/api/admin/feedback/analytics"),
        ("GET", "/api/admin/feedback/export"),
        ("GET", "/api/admin/feedback/fb_missing"),
        ("PATCH", "/api/admin/feedback/fb_missing"),
        ("DELETE", "/api/admin/feedback/fb_missing"),
    ]:
        res = await client.request(method, path)
        assert res.status_code == 401, f"{method} {path} -> {res.status_code}"


@pytest.mark.asyncio
async def test_validation_and_anonymous_submission(feedback_client):
    client, _ = feedback_client
    _, headers = await _register_user(client, "alice")

    # Missing/short subject
    r1 = await client.post(
        "/api/feedback",
        headers=headers,
        json={"category": "bug_report", "subject": "hi", "message": "This is a valid description."},
    )
    assert r1.status_code == 422

    # Missing/short description
    r2 = await client.post(
        "/api/feedback",
        headers=headers,
        json={"category": "bug_report", "subject": "Valid subject", "message": "short"},
    )
    assert r2.status_code == 422

    # Invalid rating
    for bad_rating in (0, 6):
        rr = await client.post(
            "/api/feedback",
            headers=headers,
            json={
                "category": "general",
                "subject": "Bad rating test",
                "message": "Testing out of range star rating validation.",
                "rating": bad_rating,
            },
        )
        assert rr.status_code == 422

    # Invalid category
    rc = await client.post(
        "/api/feedback",
        headers=headers,
        json={
            "category": "not_a_category",
            "subject": "Bad category",
            "message": "Testing invalid category validation.",
        },
    )
    assert rc.status_code == 422

    # Invalid email
    re_ = await client.post(
        "/api/feedback",
        headers=headers,
        json={
            "category": "general",
            "subject": "Bad email",
            "message": "Testing invalid email validation.",
            "email": "not-an-email",
        },
    )
    assert re_.status_code == 422

    # Valid anonymous submission; attempts to inject status/admin_notes must be ignored
    ok = await client.post(
        "/api/feedback",
        headers=headers,
        json={
            "category": "scientific",
            "subject": "Circular map overhang display",
            "message": "Could the EcoRI overhang show 5' sticky ends on hover?",
            "module": "studio",
            "device_category": "desktop",
            "status": "resolved",
            "admin_notes": "injected",
        },
    )
    assert ok.status_code == 201, ok.text
    data = ok.json()
    assert data["status"] == "new"
    assert "admin_notes" not in data


@pytest.mark.asyncio
async def test_user_isolation_and_admin_workflow(feedback_client):
    client, session_factory = feedback_client
    alice_id, alice_h = await _register_user(client, "alice")
    _, bob_h = await _register_user(client, "bob")
    admin_id, admin_h = await _create_admin(session_factory, client)

    # Alice submits named feedback with formula-like text for CSV injection check
    r_a = await client.post(
        "/api/feedback",
        headers=alice_h,
        json={
            "category": "bug_report",
            "subject": "=HYPERLINK(\"http://evil\") Primer Tm bug",
            "message": "Tm calculation appears slightly off for short oligos.",
            "name": "Alice Lab",
            "email": "alice@example.org",
            "rating": 4,
            "module": "studio",
        },
    )
    assert r_a.status_code == 201
    fb_a = r_a.json()["id"]

    # Bob submits anonymous feedback
    r_b = await client.post(
        "/api/feedback",
        headers=bob_h,
        json={
            "category": "feature_request",
            "subject": "Add dark mode contrast toggle",
            "message": "Would love a high-contrast theme for projector demos.",
            "rating": 5,
            "module": "dashboard",
        },
    )
    assert r_b.status_code == 201
    fb_b = r_b.json()["id"]

    # Alice only sees her own submission
    mine_a = await client.get("/api/feedback/mine", headers=alice_h)
    assert mine_a.status_code == 200
    assert mine_a.json()["total"] == 1
    assert mine_a.json()["items"][0]["id"] == fb_a
    assert "admin_notes" not in mine_a.json()["items"][0]

    # Regular users get 403 on EVERY admin endpoint
    for method, path in [
        ("GET", "/api/admin/feedback"),
        ("GET", "/api/admin/feedback/analytics"),
        ("GET", "/api/admin/feedback/export"),
        ("GET", f"/api/admin/feedback/{fb_b}"),
        ("PATCH", f"/api/admin/feedback/{fb_b}"),
        ("DELETE", f"/api/admin/feedback/{fb_b}"),
    ]:
        kwargs = {"json": {"status": "resolved"}} if method == "PATCH" else {}
        resp = await client.request(method, path, headers=alice_h, **kwargs)
        assert resp.status_code == 403, f"Expected 403 for {method} {path}, got {resp.status_code}"

    # Admin lists all, searches, and filters
    all_fb = await client.get("/api/admin/feedback", headers=admin_h)
    assert all_fb.status_code == 200
    assert all_fb.json()["total"] == 2
    by_id = {it["id"]: it for it in all_fb.json()["items"]}
    assert by_id[fb_a]["submitter_display"] == "Alice Lab"
    assert by_id[fb_a]["user_id"] == alice_id
    assert by_id[fb_b]["submitter_display"] == "Anonymous"

    searched = await client.get("/api/admin/feedback?q=projector", headers=admin_h)
    assert searched.status_code == 200
    assert [it["id"] for it in searched.json()["items"]] == [fb_b]

    filtered = await client.get("/api/admin/feedback?category=bug_report&rating=4", headers=admin_h)
    assert filtered.status_code == 200
    assert [it["id"] for it in filtered.json()["items"]] == [fb_a]

    # Admin updates status to resolved + sets private admin notes
    patched = await client.patch(
        f"/api/admin/feedback/{fb_a}",
        headers=admin_h,
        json={"status": "resolved", "admin_notes": "Secret triage note for engineering"},
    )
    assert patched.status_code == 200
    assert patched.json()["status"] == "resolved"
    assert patched.json()["resolved_at"] is not None
    assert patched.json()["admin_notes"] == "Secret triage note for engineering"

    # Alice still MUST NOT see private admin notes
    mine_after = await client.get("/api/feedback/mine", headers=alice_h)
    assert mine_after.status_code == 200
    assert mine_after.json()["items"][0]["status"] == "resolved"
    assert "admin_notes" not in mine_after.json()["items"][0]
    assert "Secret triage note" not in mine_after.text

    # Reopening clears resolved_at
    reopened = await client.patch(
        f"/api/admin/feedback/{fb_a}",
        headers=admin_h,
        json={"status": "in_review"},
    )
    assert reopened.status_code == 200
    assert reopened.json()["resolved_at"] is None

    # Analytics reflects real counts and average rating ((4 + 5) / 2 = 4.5)
    analytics = await client.get("/api/admin/feedback/analytics", headers=admin_h)
    assert analytics.status_code == 200
    an = analytics.json()
    assert an["total"] == 2
    assert an["by_status"]["new"] == 1
    assert an["by_status"]["in_review"] == 1
    assert an["average_rating"] == 4.5
    assert an["rated_count"] == 2

    # CSV export neutralizes formula injection
    csv_res = await client.get("/api/admin/feedback/export", headers=admin_h)
    assert csv_res.status_code == 200
    assert "text/csv" in csv_res.headers["content-type"]
    assert "'=HYPERLINK" in csv_res.text

    # Admin deletes Bob's submission
    del_res = await client.delete(f"/api/admin/feedback/{fb_b}", headers=admin_h)
    assert del_res.status_code == 204
    gone = await client.get(f"/api/admin/feedback/{fb_b}", headers=admin_h)
    assert gone.status_code == 404

    # Audit log recorded admin actions
    async with session_factory() as db:
        audits = (
            await db.execute(select(AdminAuditLogRecord).where(AdminAuditLogRecord.admin_user_id == admin_id))
        ).scalars().all()
    actions = {a.action for a in audits}
    assert {"feedback.update", "feedback.export", "feedback.delete"}.issubset(actions)


@pytest.mark.asyncio
async def test_feedback_rate_limiting(feedback_client):
    client, _ = feedback_client
    _, headers = await _register_user(client, "spammer")

    for i in range(10):
        res = await client.post(
            "/api/feedback",
            headers=headers,
            json={
                "category": "general",
                "subject": f"Rate test {i}",
                "message": "Testing database-backed sliding-window rate limit.",
            },
        )
        assert res.status_code == 201, res.text

    blocked = await client.post(
        "/api/feedback",
        headers=headers,
        json={
            "category": "general",
            "subject": "Rate test blocked",
            "message": "This eleventh submission should be rate limited.",
        },
    )
    assert blocked.status_code == 429
    assert "retry-after" in blocked.headers


@pytest.mark.asyncio
async def test_provision_admin_cli_idempotent(monkeypatch):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sf = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    import scripts.provision_admin as pa
    monkeypatch.setattr(pa, "AsyncSessionLocal", sf)

    email = f"cli_admin_{uuid.uuid4().hex[:6]}@syndatax.org"
    pw = f"StrongAdmin!{secrets.token_urlsafe(10)}"
    assert await provision_admin(email, pw, "CLI Admin") == 0
    # Second run is idempotent
    assert await provision_admin(email, pw, "CLI Admin") == 0

    async with sf() as db:
        u = (await db.execute(select(UserRecord).where(UserRecord.email == email))).scalar_one()
        assert u.is_admin is True
        assert u.is_active is True

    await engine.dispose()
