"""Single-use expiring acknowledgement token generation, hashing, and verification."""

from datetime import datetime, timedelta
import hashlib
import secrets
from typing import Optional, Tuple

from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.time import ensure_utc, utcnow
from app.models import AckToken


def hash_ack_token(raw_token: str) -> str:
    """Return the SHA-256 hex digest of a raw acknowledgement token."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_ack_token(
    db: Session,
    incident_id: int,
    contact_id: int,
    ttl_minutes: int,
    now: Optional[datetime] = None,
) -> Tuple[AckToken, str]:
    """
    Generate a random URL-safe ack token and persist only its SHA-256 hash.

    Returns `(AckToken, raw_token)`. Never logs either value.
    """
    current_time = ensure_utc(now) if now is not None else utcnow()
    raw_token = secrets.token_urlsafe(32)
    token_row = AckToken(
        token_hash=hash_ack_token(raw_token),
        incident_id=incident_id,
        contact_id=contact_id,
        expires_at=current_time + timedelta(minutes=ttl_minutes),
        used_at=None,
    )
    db.add(token_row)
    db.flush()
    return token_row, raw_token


def consume_ack_token(
    db: Session,
    raw_token: str,
    now: Optional[datetime] = None,
) -> AckToken:
    """
    Validate and atomically mark an acknowledgement token as used.

    Raises AppError with TOKEN_INVALID, TOKEN_USED, or TOKEN_EXPIRED.
    """
    token_hash = hash_ack_token(raw_token)
    token_row = (
        db.query(AckToken).filter(AckToken.token_hash == token_hash).first()
    )
    if token_row is None:
        raise AppError(404, "TOKEN_INVALID", "Acknowledgement link is invalid.")

    if token_row.used_at is not None:
        raise AppError(409, "TOKEN_USED", "Acknowledgement link has already been used.")

    current_time = ensure_utc(now) if now is not None else utcnow()
    if ensure_utc(token_row.expires_at) <= current_time:
        raise AppError(410, "TOKEN_EXPIRED", "Acknowledgement link has expired.")

    updated = (
        db.query(AckToken)
        .filter(
            AckToken.id == token_row.id,
            AckToken.used_at.is_(None),
        )
        .update({"used_at": current_time}, synchronize_session=False)
    )
    if updated == 0:
        raise AppError(409, "TOKEN_USED", "Acknowledgement link has already been used.")

    token_row.used_at = current_time
    return token_row
