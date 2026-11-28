"""Pydantic schemas package."""

from app.schemas.auth import (
    AuthResponse,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
)
from app.schemas.system import (
    ConfigStatusResponse,
    HealthResponse,
    IntegrationStatus,
    WelcomeResponse,
)

__all__ = [
    "AuthResponse",
    "ConfigStatusResponse",
    "HealthResponse",
    "IntegrationStatus",
    "UserLoginRequest",
    "UserRegisterRequest",
    "UserResponse",
    "WelcomeResponse",
]
