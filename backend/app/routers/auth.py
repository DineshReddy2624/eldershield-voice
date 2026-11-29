"""User registration, login, and profile endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database.session import get_db
from app.schemas.auth import AuthResponse, UserLoginRequest, UserRegisterRequest, UserResponse
from app.services.auth_service import (
    authenticate_user,
    get_user_from_token,
    register_user,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])
bearer_scheme = HTTPBearer(auto_error=False)


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(
    payload: UserRegisterRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthResponse:
    """Register a new elder or family user and return a JWT access token."""
    return register_user(payload=payload, db=db, settings=settings)


@router.post("/login", response_model=AuthResponse)
def login(
    payload: UserLoginRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthResponse:
    """Authenticate an existing user with email and password."""
    return authenticate_user(payload=payload, db=db, settings=settings)


@router.get(
    "/me",
    response_model=UserResponse,
    responses={401: {"description": "Missing or invalid Bearer token"}},
)
def read_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> UserResponse:
    """Return the authenticated user's profile."""
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=(
                "Not authenticated. Provide a Bearer token in the Authorization header "
                "(in Swagger UI, click Authorize and paste access_token)."
            ),
            headers={"WWW-Authenticate": "Bearer"},
        )
    raw_token = credentials.credentials.strip()
    if raw_token.lower().startswith("bearer "):
        raw_token = raw_token[7:].strip()
    user = get_user_from_token(
        token=raw_token,
        db=db,
        settings=settings,
    )
    return UserResponse.model_validate(user)
