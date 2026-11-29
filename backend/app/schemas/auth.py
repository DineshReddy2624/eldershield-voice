"""Pydantic schemas for user registration, login, and profile responses."""

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.time import UTCDatetime


class UserRegisterRequest(BaseModel):
    """Payload for registering a new elder or family user."""

    full_name: str = Field(..., min_length=2, max_length=120, examples=["Lakshmi Devi"])
    email: str = Field(..., min_length=5, max_length=255, examples=["lakshmi@example.com"])
    password: str = Field(..., min_length=8, max_length=128, examples=["StrongPass123!"])
    role: Literal["elder", "family"] = "elder"
    preferred_language: Literal["te", "hi", "ta", "en"] = "en"
    phone_number: Optional[str] = Field(default=None, max_length=32, examples=["+919876543210"])

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if "@" not in cleaned or "." not in cleaned.split("@", 1)[-1]:
            raise ValueError("Please provide a valid email address.")
        return cleaned

    @field_validator("full_name")
    @classmethod
    def clean_full_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Full name must be at least 2 characters.")
        return cleaned


class UserLoginRequest(BaseModel):
    """Payload for authenticating an existing user."""

    email: str = Field(..., min_length=5, max_length=255, examples=["lakshmi@example.com"])
    password: str = Field(..., min_length=1, max_length=128, examples=["StrongPass123!"])

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class UserResponse(BaseModel):
    """Public user representation (never exposes hashed_password)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    email: str
    role: str
    preferred_language: str
    phone_number: Optional[str] = None
    is_active: bool
    created_at: UTCDatetime


class AuthResponse(BaseModel):
    """Authentication response containing a JWT bearer token and user profile."""

    access_token: str
    token_type: str = "bearer"
    user: UserResponse
