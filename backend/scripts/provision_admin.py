"""
Secure, idempotent one-time administrator provisioning CLI for SynDatax.

Reads credentials from environment variables (`ADMIN_EMAIL`, `ADMIN_PASSWORD`,
optional `ADMIN_DISPLAY_NAME`) or interactive prompts. Never prints passwords,
hashes, or database connection strings.

Usage:
    # Interactive (recommended — keeps password out of shell history)
    python scripts/provision_admin.py

    # Non-interactive (via environment variables)
    ADMIN_EMAIL=admin@yourdomain.org ADMIN_PASSWORD=... python scripts/provision_admin.py
"""
import argparse
import asyncio
import getpass
import os
import re
import sys
import uuid

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from sqlalchemy import func, select

from app.core.security import hash_password, utcnow
from app.database import AsyncSessionLocal
from app.models.db_models import UserRecord

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


async def provision_admin(
    email: str,
    password: str,
    display_name: str,
    update_password: bool = False,
) -> int:
    clean_email = email.strip().lower()
    if not _EMAIL_RE.match(clean_email):
        print("ERROR: Invalid administrator email format.", file=sys.stderr)
        return 2
    if len(password) < 12:
        print("ERROR: Administrator password must be at least 12 characters long.", file=sys.stderr)
        return 2

    pw_hash = hash_password(password)
    now = utcnow()

    async with AsyncSessionLocal() as db:
        existing = (
            await db.execute(select(UserRecord).where(func.lower(UserRecord.email) == clean_email))
        ).scalar_one_or_none()
        if existing:
            changed = []
            if not existing.is_admin:
                existing.is_admin = True
                changed.append("granted admin role")
            if not existing.is_active:
                existing.is_active = True
                changed.append("reactivated account")
            if update_password:
                existing.password_hash = pw_hash
                changed.append("updated password")
            if changed:
                existing.updated_at = now
                await db.commit()
                print(f"OK: Existing account '{clean_email}' updated ({', '.join(changed)}).")
            else:
                print(f"OK: Account '{clean_email}' is already an active administrator (no changes).")
            return 0

        admin_user = UserRecord(
            id=f"usr_{uuid.uuid4().hex[:12]}",
            email=clean_email,
            display_name=display_name.strip() or "SynDatax Administrator",
            password_hash=pw_hash,
            is_active=True,
            is_admin=True,
            created_at=now,
            updated_at=now,
        )
        db.add(admin_user)
        await db.commit()
        print(f"OK: Created administrator account '{clean_email}' (id={admin_user.id}).")
        return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Provision or promote a SynDatax administrator account.")
    parser.add_argument("--update-password", action="store_true", help="Rotate password if account already exists.")
    args = parser.parse_args()

    email = os.environ.get("ADMIN_EMAIL", "").strip()
    if not email:
        email = input("Administrator email: ").strip()

    display_name = os.environ.get("ADMIN_DISPLAY_NAME", "SynDatax Administrator").strip()

    password = os.environ.get("ADMIN_PASSWORD", "")
    if not password:
        password = getpass.getpass("Administrator password (min 12 chars): ")
        confirm = getpass.getpass("Confirm administrator password: ")
        if password != confirm:
            print("ERROR: Passwords do not match.", file=sys.stderr)
            return 2

    return asyncio.run(provision_admin(email, password, display_name, update_password=args.update_password))


if __name__ == "__main__":
    raise SystemExit(main())
