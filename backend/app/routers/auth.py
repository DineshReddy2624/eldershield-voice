"""Adult and Admin authentication, email OTP, and Adult profile endpoints."""

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.core.deps import get_current_adult, get_current_user
from app.database.session import get_db
from app.models.user import User
from app.schemas.auth import (
    AdultProfileUpdateRequest,
    AuthResponse,
    LogoutResponse,
    RegisterResponse,
    ResendOtpRequest,
    ResendOtpResponse,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
    VerifyOtpRequest,
)
from app.services.auth_service import (
    authenticate_user,
    clear_auth_cookie,
    register_user,
    resend_email_otp,
    set_auth_cookie,
    update_adult_profile,
    verify_email_otp,
)

router = APIRouter(prefix="/api", tags=["Authentication"])


@router.post(
    "/auth/register",
    response_model=RegisterResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(
    payload: UserRegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RegisterResponse:
    """Register a new Adult (family) account and issue a 6-digit email verification OTP."""
    client_ip = request.client.host if request.client else None
    return register_user(payload=payload, db=db, settings=settings, ip_address=client_ip)


@router.post("/auth/verify-otp", response_model=AuthResponse)
def verify_otp(
    payload: VerifyOtpRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthResponse:
    """Verify the 6-digit email OTP, activate the Adult account, and issue a session."""
    client_ip = request.client.host if request.client else None
    auth_res = verify_email_otp(payload=payload, db=db, settings=settings, ip_address=client_ip)
    set_auth_cookie(response, auth_res.access_token, settings)
    return auth_res


@router.post("/auth/resend-otp", response_model=ResendOtpResponse)
def resend_otp(
    payload: ResendOtpRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ResendOtpResponse:
    """Resend a 6-digit email verification OTP with cooldown enforcement."""
    client_ip = request.client.host if request.client else None
    return resend_email_otp(
        email=payload.email, db=db, settings=settings, ip_address=client_ip
    )


@router.post("/auth/login", response_model=AuthResponse)
def login(
    payload: UserLoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthResponse:
    """Authenticate a verified Adult or Admin user with email and password."""
    client_ip = request.client.host if request.client else None
    auth_res = authenticate_user(payload=payload, db=db, settings=settings, ip_address=client_ip)
    set_auth_cookie(response, auth_res.access_token, settings)
    return auth_res


@router.post("/auth/logout", response_model=LogoutResponse)
def logout(response: Response) -> LogoutResponse:
    """Clear the authenticated session cookie."""
    clear_auth_cookie(response)
    return LogoutResponse()


@router.get("/auth/me", response_model=UserResponse)
def read_current_user(
    user: User = Depends(get_current_user),
) -> UserResponse:
    """Return the authenticated Adult or Admin user's profile."""
    return UserResponse.model_validate(user)


@router.get("/adult/profile", response_model=UserResponse, tags=["Adult Profile"])
def get_adult_profile(
    adult: User = Depends(get_current_adult),
) -> UserResponse:
    """Return the authenticated Adult's personal profile."""
    return UserResponse.model_validate(adult)


@router.put("/adult/profile", response_model=UserResponse, tags=["Adult Profile"])
def put_adult_profile(
    payload: AdultProfileUpdateRequest,
    adult: User = Depends(get_current_adult),
    db: Session = Depends(get_db),
) -> UserResponse:
    """Complete or update the authenticated Adult's personal profile."""
    return update_adult_profile(user=adult, payload=payload, db=db)
