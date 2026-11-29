"""Pydantic schemas for Adult/Admin authentication, OTP verification, and profiles."""

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.time import UTCDatetime


class UserRegisterRequest(BaseModel):
    """Payload for registering a new Adult (family) account with email OTP verification."""

    full_name: str = Field(..., min_length=2, max_length=120, examples=["Ananya Reddy"])
    email: str = Field(..., min_length=5, max_length=255, examples=["ananya@example.com"])
    password: str = Field(..., min_length=8, max_length=128, examples=["StrongPass123!"])
    confirm_password: str = Field(..., min_length=8, max_length=128, examples=["StrongPass123!"])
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

    @model_validator(mode="after")
    def passwords_match(self) -> "UserRegisterRequest":
        if self.password != self.confirm_password:
            raise ValueError("Password and confirm_password must match.")
        return self


class RegisterResponse(BaseModel):
    """Response after Adult registration requesting 6-digit email OTP verification."""

    message: str
    email: str
    verification_required: bool = True
    delivery_mode: Literal["smtp", "demo"]
    expires_in_seconds: int
    demo_otp: Optional[str] = None


class VerifyOtpRequest(BaseModel):
    """Payload for verifying a 6-digit email OTP."""

    email: str = Field(..., min_length=5, max_length=255)
    otp: str = Field(..., min_length=6, max_length=6, pattern=r"^\d{6}$")

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class ResendOtpRequest(BaseModel):
    """Payload for requesting a new verification OTP."""

    email: str = Field(..., min_length=5, max_length=255)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class ResendOtpResponse(BaseModel):
    """Response for OTP resend request."""

    message: str
    delivery_mode: Optional[Literal["smtp", "demo"]] = None
    expires_in_seconds: Optional[int] = None
    demo_otp: Optional[str] = None


class UserLoginRequest(BaseModel):
    """Payload for authenticating an existing user."""

    email: str = Field(..., min_length=5, max_length=255, examples=["ananya@example.com"])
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
    relationship_to_elder: Optional[str] = None
    address: Optional[str] = None
    emergency_contact_name: Optional[str] = None
    emergency_contact_phone: Optional[str] = None
    profile_completed: bool = False
    is_email_verified: bool = False
    is_active: bool
    created_at: UTCDatetime


class AuthResponse(BaseModel):
    """Authentication response containing a JWT bearer token and user profile."""

    access_token: str
    token_type: str = "bearer"
    expires_in_seconds: int
    user: UserResponse


class LogoutResponse(BaseModel):
    """Logout acknowledgement."""

    ok: bool = True
    message: str = "Logged out."


class AdultProfileUpdateRequest(BaseModel):
    """Payload for completing or updating the authenticated Adult's profile."""

    full_name: str = Field(..., min_length=2, max_length=120)
    phone_number: str = Field(..., min_length=7, max_length=32)
    preferred_language: Literal["te", "hi", "ta", "en"] = "en"
    relationship_to_elder: str = Field(..., min_length=2, max_length=64)
    address: Optional[str] = Field(default=None, max_length=255)
    emergency_contact_name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    emergency_contact_phone: Optional[str] = Field(default=None, min_length=7, max_length=32)

    @field_validator(
        "full_name",
        "phone_number",
        "relationship_to_elder",
        "emergency_contact_name",
        "emergency_contact_phone",
    )
    @classmethod
    def strip_required(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank.")
        return cleaned
