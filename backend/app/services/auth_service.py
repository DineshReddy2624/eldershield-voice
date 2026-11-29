"""Authentication, email OTP verification, and Adult profile services."""

from datetime import timedelta
from typing import Optional

from fastapi import HTTPException, Response, status
import jwt
from sqlalchemy.orm import Session

from app.config import Settings
from app.core.deps import ACCESS_COOKIE_NAME
from app.core.exceptions import AppError
from app.core.security import (
    create_access_token,
    decode_access_token,
    generate_otp_code,
    hash_password,
    hash_token,
    verify_password,
    verify_token_hash,
)
from app.core.time import ensure_utc, utcnow
from app.models.email_verification import EmailVerificationToken
from app.models.user import User
from app.schemas.auth import (
    AdultProfileUpdateRequest,
    AuthResponse,
    RegisterResponse,
    ResendOtpResponse,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
    VerifyOtpRequest,
)
from app.services.audit_service import record_audit_log
from app.services.email_service import send_otp_email


def set_auth_cookie(response: Response, token: str, settings: Settings) -> None:
    """Attach an HttpOnly session cookie for same-origin / proxy deployments."""
    response.set_cookie(
        key=ACCESS_COOKIE_NAME,
        value=token,
        httponly=True,
        secure=not settings.is_demo_mode,
        samesite="lax",
        max_age=settings.jwt_expire_minutes * 60,
        path="/",
    )


def clear_auth_cookie(response: Response) -> None:
    """Clear the Adult/Admin auth cookie."""
    response.delete_cookie(key=ACCESS_COOKIE_NAME, path="/")


def _build_auth_response(user: User, settings: Settings) -> AuthResponse:
    """Issue a signed JWT access token and wrap it with the user profile."""
    token = create_access_token(
        subject=str(user.id),
        secret_key=settings.jwt_secret_key,
        expires_minutes=settings.jwt_expire_minutes,
        extra_claims={
            "email": user.email,
            "role": user.role,
            "token_type": user.role,
        },
    )
    return AuthResponse(
        access_token=token,
        token_type="bearer",
        expires_in_seconds=settings.jwt_expire_minutes * 60,
        user=UserResponse.model_validate(user),
    )


def _issue_otp_for_user(
    *,
    user: User,
    db: Session,
    settings: Settings,
) -> dict:
    """Invalidate prior unconsumed OTPs, create a new hashed OTP, and send via email service."""
    now = utcnow()
    (
        db.query(EmailVerificationToken)
        .filter(
            EmailVerificationToken.user_id == user.id,
            EmailVerificationToken.consumed_at.is_(None),
        )
        .update({"consumed_at": now}, synchronize_session=False)
    )

    raw_otp = generate_otp_code()
    token_row = EmailVerificationToken(
        email=user.email,
        user_id=user.id,
        otp_hash=hash_token(raw_otp),
        expires_at=now + timedelta(minutes=settings.otp_expiry_minutes),
        attempts=0,
    )
    db.add(token_row)
    db.flush()

    delivery = send_otp_email(
        to_email=user.email,
        full_name=user.full_name,
        otp_code=raw_otp,
        settings=settings,
    )
    return delivery


def register_user(
    payload: UserRegisterRequest,
    db: Session,
    settings: Settings,
    ip_address: Optional[str] = None,
) -> RegisterResponse:
    """Register a new Adult (`family`) account and send a 6-digit verification OTP."""
    existing = db.query(User).filter(User.email == payload.email).first()
    if existing is not None:
        if existing.is_email_verified:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Unable to complete registration with this email address.",
            )
        # Existing unverified account: enforce cooldown and re-issue OTP
        latest = (
            db.query(EmailVerificationToken)
            .filter(EmailVerificationToken.user_id == existing.id)
            .order_by(EmailVerificationToken.id.desc())
            .first()
        )
        if latest is not None:
            elapsed = (utcnow() - ensure_utc(latest.created_at)).total_seconds()
            if elapsed < settings.otp_resend_cooldown_seconds:
                raise AppError(
                    429,
                    "OTP_COOLDOWN",
                    "Please wait before requesting another verification code.",
                )
        existing.full_name = payload.full_name
        existing.hashed_password = hash_password(payload.password)
        existing.preferred_language = payload.preferred_language
        existing.phone_number = payload.phone_number.strip() if payload.phone_number else None
        delivery = _issue_otp_for_user(user=existing, db=db, settings=settings)
        record_audit_log(
            db,
            actor_type="family",
            actor_id=str(existing.id),
            action="ADULT_REGISTER_RESEND_OTP",
            target_type="user",
            target_id=str(existing.id),
            ip_address=ip_address,
        )
        db.commit()
        return RegisterResponse(
            message="Verification code issued. Please verify your email to activate your account.",
            email=existing.email,
            verification_required=True,
            delivery_mode=delivery["delivery"],
            expires_in_seconds=settings.otp_expiry_minutes * 60,
            demo_otp=delivery.get("demo_otp"),
        )

    user = User(
        full_name=payload.full_name,
        email=payload.email,
        hashed_password=hash_password(payload.password),
        role="family",
        preferred_language=payload.preferred_language,
        phone_number=payload.phone_number.strip() if payload.phone_number else None,
        is_email_verified=False,
        is_active=True,
    )
    db.add(user)
    db.flush()

    delivery = _issue_otp_for_user(user=user, db=db, settings=settings)
    record_audit_log(
        db,
        actor_type="family",
        actor_id=str(user.id),
        action="ADULT_REGISTERED",
        target_type="user",
        target_id=str(user.id),
        ip_address=ip_address,
    )
    db.commit()
    return RegisterResponse(
        message="Verification code issued. Please verify your email to activate your account.",
        email=user.email,
        verification_required=True,
        delivery_mode=delivery["delivery"],
        expires_in_seconds=settings.otp_expiry_minutes * 60,
        demo_otp=delivery.get("demo_otp"),
    )


def verify_email_otp(
    payload: VerifyOtpRequest,
    db: Session,
    settings: Settings,
    ip_address: Optional[str] = None,
) -> AuthResponse:
    """Verify a 6-digit OTP, activate the Adult account, and return an Adult JWT."""
    user = db.query(User).filter(User.email == payload.email).first()
    if user is None:
        raise AppError(400, "OTP_INVALID", "Invalid verification code or email.")

    token_row = (
        db.query(EmailVerificationToken)
        .filter(
            EmailVerificationToken.user_id == user.id,
            EmailVerificationToken.consumed_at.is_(None),
        )
        .order_by(EmailVerificationToken.id.desc())
        .first()
    )
    if token_row is None:
        raise AppError(400, "OTP_INVALID", "No active verification code found. Request a new code.")

    now = utcnow()
    if ensure_utc(token_row.expires_at) <= now:
        raise AppError(410, "OTP_EXPIRED", "Verification code has expired. Please request a new one.")

    if token_row.attempts >= settings.otp_max_attempts:
        raise AppError(
            429,
            "OTP_MAX_ATTEMPTS",
            "Maximum verification attempts exceeded. Please request a new code.",
        )

    token_row.attempts += 1
    if not verify_token_hash(payload.otp, token_row.otp_hash):
        db.commit()
        raise AppError(400, "OTP_INVALID", "Invalid verification code.")

    token_row.consumed_at = now
    user.is_email_verified = True
    record_audit_log(
        db,
        actor_type="family",
        actor_id=str(user.id),
        action="ADULT_EMAIL_VERIFIED",
        target_type="user",
        target_id=str(user.id),
        ip_address=ip_address,
    )
    db.commit()
    db.refresh(user)
    return _build_auth_response(user, settings)


def resend_email_otp(
    email: str,
    db: Session,
    settings: Settings,
    ip_address: Optional[str] = None,
) -> ResendOtpResponse:
    """Re-issue a 6-digit OTP with cooldown protection and without leaking email existence."""
    user = db.query(User).filter(User.email == email).first()
    if user is None or user.is_email_verified:
        return ResendOtpResponse(
            message="If an unverified account exists for this email, a new verification code has been sent."
        )

    latest = (
        db.query(EmailVerificationToken)
        .filter(EmailVerificationToken.user_id == user.id)
        .order_by(EmailVerificationToken.id.desc())
        .first()
    )
    if latest is not None:
        elapsed = (utcnow() - ensure_utc(latest.created_at)).total_seconds()
        if elapsed < settings.otp_resend_cooldown_seconds:
            raise AppError(
                429,
                "OTP_COOLDOWN",
                "Please wait before requesting another verification code.",
            )

    delivery = _issue_otp_for_user(user=user, db=db, settings=settings)
    record_audit_log(
        db,
        actor_type="family",
        actor_id=str(user.id),
        action="ADULT_OTP_RESENT",
        target_type="user",
        target_id=str(user.id),
        ip_address=ip_address,
    )
    db.commit()
    return ResendOtpResponse(
        message="If an unverified account exists for this email, a new verification code has been sent.",
        delivery_mode=delivery["delivery"],
        expires_in_seconds=settings.otp_expiry_minutes * 60,
        demo_otp=delivery.get("demo_otp"),
    )


def authenticate_user(
    payload: UserLoginRequest,
    db: Session,
    settings: Settings,
    ip_address: Optional[str] = None,
) -> AuthResponse:
    """Verify user credentials, email verification status, and return an access token."""
    user = db.query(User).filter(User.email == payload.email).first()
    if user is None or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive.",
        )
    if not user.is_email_verified:
        raise AppError(
            403,
            "EMAIL_NOT_VERIFIED",
            "Please verify your email address before logging in.",
        )
    record_audit_log(
        db,
        actor_type=user.role,
        actor_id=str(user.id),
        action="USER_LOGIN",
        target_type="user",
        target_id=str(user.id),
        ip_address=ip_address,
    )
    db.commit()
    return _build_auth_response(user, settings)


def update_adult_profile(
    user: User,
    payload: AdultProfileUpdateRequest,
    db: Session,
) -> UserResponse:
    """Save or update the authenticated Adult's personal profile."""
    user.full_name = payload.full_name
    user.phone_number = payload.phone_number
    user.preferred_language = payload.preferred_language
    user.relationship_to_elder = payload.relationship_to_elder
    user.address = payload.address.strip() if payload.address else None
    if payload.emergency_contact_name is not None:
        user.emergency_contact_name = payload.emergency_contact_name
    if payload.emergency_contact_phone is not None:
        user.emergency_contact_phone = payload.emergency_contact_phone
    user.profile_completed = True
    record_audit_log(
        db,
        actor_type="family",
        actor_id=str(user.id),
        action="ADULT_PROFILE_UPDATED",
        target_type="user",
        target_id=str(user.id),
    )
    db.commit()
    db.refresh(user)
    return UserResponse.model_validate(user)


def get_user_from_token(token: str, db: Session, settings: Settings) -> User:
    """Validate a Bearer JWT token and return the corresponding active, verified User."""
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = decode_access_token(token, settings.jwt_secret_key)
        if payload.get("token_type") == "elder_device":
            raise credentials_exception
        sub = payload.get("sub")
        user_id = int(sub) if sub is not None else None
    except (jwt.PyJWTError, ValueError, TypeError):
        raise credentials_exception

    if user_id is None:
        raise credentials_exception

    user = db.query(User).filter(User.id == user_id).first()
    if user is None or not user.is_active or not user.is_email_verified:
        raise credentials_exception
    return user
