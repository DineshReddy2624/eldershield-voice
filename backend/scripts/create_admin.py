"""Secure CLI script to provision or update an Administrator account."""

import argparse
import getpass
import os
import sys

from app.core.security import hash_password
from app.database.session import SessionLocal, init_db
from app.models.user import User
from app.services.audit_service import record_audit_log


def main() -> int:
    parser = argparse.ArgumentParser(description="Provision an ElderShield Voice Admin account.")
    parser.add_argument("--email", default=os.getenv("ADMIN_EMAIL", ""), help="Admin email address")
    parser.add_argument("--name", default=os.getenv("ADMIN_NAME", "System Administrator"), help="Full name")
    parser.add_argument("--password", default=os.getenv("ADMIN_PASSWORD", ""), help="Admin password (min 12 chars)")
    args = parser.parse_args()

    email = args.email.strip().lower()
    if not email or "@" not in email:
        print("Error: valid --email or ADMIN_EMAIL is required.", file=sys.stderr)
        return 1

    password = args.password or getpass.getpass("Admin password (min 12 chars): ")
    if len(password) < 12:
        print("Error: Admin password must be at least 12 characters.", file=sys.stderr)
        return 1

    init_db()
    with SessionLocal() as db:
        user = db.query(User).filter(User.email == email).first()
        if user is None:
            user = User(
                full_name=args.name.strip(),
                email=email,
                hashed_password=hash_password(password),
                role="admin",
                preferred_language="en",
                is_email_verified=True,
                is_active=True,
                profile_completed=True,
            )
            db.add(user)
            db.flush()
            action = "ADMIN_PROVISIONED"
        else:
            user.full_name = args.name.strip()
            user.hashed_password = hash_password(password)
            user.role = "admin"
            user.is_email_verified = True
            user.is_active = True
            action = "ADMIN_UPDATED"

        record_audit_log(
            db,
            actor_type="system",
            action=action,
            target_type="user",
            target_id=str(user.id),
            details={"email": email},
        )
        db.commit()
        print(f"{action}: {email} (id={user.id})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
