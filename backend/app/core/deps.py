"""Reusable FastAPI RBAC dependencies for Adult, Elder-Device, and Admin sessions."""

from typing import Optional

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.core.exceptions import AppError
from app.core.security import decode_access_token
from app.core.time import utcnow
from app.database.session import get_db
from app.models import ElderDevice, ElderProfile, User

ACCESS_COOKIE_NAME = "eldershield_access_token"
ELDER_DEVICE_COOKIE_NAME = "eldershield_device_token"
ELDER_REFRESH_COOKIE_NAME = "eldershield_device_refresh"

bearer_scheme = HTTPBearer(auto_error=False)


def _extract_bearer_or_cookie(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials],
    cookie_name: str,
) -> Optional[str]:
    """Extract a raw JWT from Authorization Bearer header or an HttpOnly cookie."""
    if credentials is not None:
        raw_token = credentials.credentials.strip()
        if raw_token.lower().startswith("bearer "):
            raw_token = raw_token[7:].strip()
        if raw_token:
            return raw_token
    if request.headers.get("authorization"):
        raise AppError(401, "UNAUTHORIZED", "Invalid authentication credentials.")
    cookie_token = request.cookies.get(cookie_name)
    if cookie_token:
        return cookie_token.strip()
    return None


def get_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User:
    """Resolve and validate an authenticated Adult or Admin User (never accepts elder_device tokens)."""
    token = _extract_bearer_or_cookie(request, credentials, ACCESS_COOKIE_NAME)
    if not token:
        raise AppError(401, "UNAUTHORIZED", "Authentication required.")

    try:
        payload = decode_access_token(token, settings.jwt_secret_key)
        if payload.get("token_type") == "elder_device":
            raise AppError(403, "FORBIDDEN_ROLE", "Elder device tokens cannot access user endpoints.")
        sub = payload.get("sub")
        user_id = int(sub) if sub is not None else None
    except AppError:
        raise
    except (jwt.PyJWTError, ValueError, TypeError):
        raise AppError(401, "UNAUTHORIZED", "Could not validate credentials.")

    if user_id is None:
        raise AppError(401, "UNAUTHORIZED", "Could not validate credentials.")

    user = db.query(User).filter(User.id == user_id).first()
    if user is None or not user.is_active:
        raise AppError(401, "UNAUTHORIZED", "User account is inactive or not found.")
    if not user.is_email_verified:
        raise AppError(403, "EMAIL_NOT_VERIFIED", "Email verification is required.")
    return user


def get_current_adult(user: User = Depends(get_current_user)) -> User:
    """Require an authenticated Adult (family) user."""
    if user.role != "family":
        raise AppError(403, "FORBIDDEN_ROLE", "Adult caregiver account required.")
    return user


def get_current_admin(user: User = Depends(get_current_user)) -> User:
    """Require an authenticated Administrator user."""
    if user.role != "admin":
        raise AppError(403, "FORBIDDEN_ADMIN", "Administrator privileges required.")
    return user


def get_current_elder_device(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ElderDevice:
    """
    Validate a restricted elder_device JWT and confirm the device has not been revoked.
    """
    token = _extract_bearer_or_cookie(request, credentials, ELDER_DEVICE_COOKIE_NAME)
    if not token:
        raise AppError(401, "UNAUTHORIZED", "Elder device authentication required.")

    try:
        payload = decode_access_token(token, settings.jwt_secret_key)
        if payload.get("token_type") != "elder_device":
            raise AppError(403, "FORBIDDEN_ROLE", "Elder device session required.")
        device_id = int(payload["device_id"])
        elder_id = int(payload["elder_id"])
    except AppError:
        raise
    except (jwt.PyJWTError, KeyError, ValueError, TypeError):
        raise AppError(401, "UNAUTHORIZED", "Invalid elder device session.")

    device = (
        db.query(ElderDevice)
        .filter(
            ElderDevice.id == device_id,
            ElderDevice.elder_id == elder_id,
        )
        .first()
    )
    if device is None or not device.is_active or device.revoked_at is not None:
        raise AppError(401, "DEVICE_REVOKED", "This elder device session is no longer active.")

    elder = db.query(ElderProfile).filter(ElderProfile.id == elder_id).first()
    if elder is None:
        raise AppError(404, "ELDER_NOT_FOUND", "Paired elder profile not found.")

    device.last_seen_at = utcnow()
    db.commit()
    return device


def get_optional_elder_device(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Optional[ElderDevice]:
    """Return active ElderDevice if an elder_device token/cookie is present, else None."""
    token = _extract_bearer_or_cookie(request, credentials, ELDER_DEVICE_COOKIE_NAME)
    if not token:
        return None
    try:
        payload = decode_access_token(token, settings.jwt_secret_key)
        if payload.get("token_type") != "elder_device":
            return None
        device_id = int(payload["device_id"])
        elder_id = int(payload["elder_id"])
    except (jwt.PyJWTError, KeyError, ValueError, TypeError):
        raise AppError(401, "UNAUTHORIZED", "Invalid elder device session.")

    device = (
        db.query(ElderDevice)
        .filter(ElderDevice.id == device_id, ElderDevice.elder_id == elder_id)
        .first()
    )
    if device is None or not device.is_active or device.revoked_at is not None:
        raise AppError(401, "DEVICE_REVOKED", "This elder device session has been revoked.")
    return device
