"""Authentication service for user registration, login, and token resolution."""

from fastapi import HTTPException, status
import jwt
from sqlalchemy.orm import Session

from app.config import Settings
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.models.user import User
from app.schemas.auth import AuthResponse, UserLoginRequest, UserRegisterRequest, UserResponse


def _build_auth_response(user: User, settings: Settings) -> AuthResponse:
    """Issue a signed JWT access token and wrap it with the user profile."""
    token = create_access_token(
        subject=str(user.id),
        secret_key=settings.jwt_secret_key,
        expires_minutes=settings.jwt_expire_minutes,
        extra_claims={"email": user.email, "role": user.role},
    )
    return AuthResponse(
        access_token=token,
        token_type="bearer",
        user=UserResponse.model_validate(user),
    )


def register_user(payload: UserRegisterRequest, db: Session, settings: Settings) -> AuthResponse:
    """Register a new user account and return an access token."""
    existing = db.query(User).filter(User.email == payload.email).first()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email is already registered.",
        )

    user = User(
        full_name=payload.full_name,
        email=payload.email,
        hashed_password=hash_password(payload.password),
        role=payload.role,
        preferred_language=payload.preferred_language,
        phone_number=payload.phone_number.strip() if payload.phone_number else None,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return _build_auth_response(user, settings)


def authenticate_user(payload: UserLoginRequest, db: Session, settings: Settings) -> AuthResponse:
    """Verify user credentials and return an access token."""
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
    return _build_auth_response(user, settings)


def get_user_from_token(token: str, db: Session, settings: Settings) -> User:
    """Validate a Bearer JWT token and return the corresponding active User."""
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = decode_access_token(token, settings.jwt_secret_key)
        sub = payload.get("sub")
        user_id = int(sub) if sub is not None else None
    except (jwt.PyJWTError, ValueError, TypeError):
        raise credentials_exception

    if user_id is None:
        raise credentials_exception

    user = db.query(User).filter(User.id == user_id).first()
    if user is None or not user.is_active:
        raise credentials_exception
    return user
