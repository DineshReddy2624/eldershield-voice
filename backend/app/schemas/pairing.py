"""Pydantic schemas for QR/manual pairing sessions and restricted Elder device sessions."""

from typing import Optional

from pydantic import BaseModel, Field, model_validator

from app.core.time import UTCBaseModel, UTCDatetime
from app.schemas.elders import ElderResponse


class PairingCreateRequest(BaseModel):
    """Request from an Adult to create a QR + manual pairing session for an elder."""

    elder_id: int = Field(..., ge=1)


class PairingCreateResponse(UTCBaseModel):
    """Pairing session details including QR code SVG data URI and manual code."""

    pairing_id: int
    elder_id: int
    elder_name: str
    pairing_code: str
    pairing_url: str
    qr_svg_data_uri: str
    status: str
    expires_at: UTCDatetime


class PairingSubmitRequest(BaseModel):
    """Request from an Elder phone submitting a scanned QR token or manual code."""

    pairing_token: Optional[str] = Field(default=None, min_length=8, max_length=256)
    pairing_code: Optional[str] = Field(default=None, min_length=4, max_length=32)
    device_name: str = Field(default="Elder Phone", min_length=1, max_length=120)
    device_info: Optional[str] = Field(default=None, max_length=255)

    @model_validator(mode="after")
    def require_token_or_code(self) -> "PairingSubmitRequest":
        if not (self.pairing_token and self.pairing_token.strip()) and not (
            self.pairing_code and self.pairing_code.strip()
        ):
            raise ValueError("Either pairing_token or pairing_code must be provided.")
        return self


class PairingSubmitResponse(UTCBaseModel):
    """Response returned to the Elder phone while waiting for Adult approval."""

    pairing_id: int
    status: str
    elder_name: str
    claim_token: str
    expires_at: UTCDatetime


class PairingClaimRequest(BaseModel):
    """Poll/claim request from the waiting Elder phone."""

    claim_token: str = Field(..., min_length=16, max_length=256)


class ElderDeviceResponse(UTCBaseModel):
    """Public representation of a paired Elder device."""

    id: int
    elder_id: int
    device_identifier: str
    device_name: str
    paired_at: UTCDatetime
    last_seen_at: Optional[UTCDatetime] = None
    revoked_at: Optional[UTCDatetime] = None
    is_active: bool


class ElderDeviceSessionResponse(UTCBaseModel):
    """Restricted Elder device session issued after Adult approval."""

    device: ElderDeviceResponse
    elder: ElderResponse
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in_seconds: int


class PairingClaimResponse(UTCBaseModel):
    """Status or claimed Elder device session returned to the polling Elder phone."""

    pairing_id: int
    status: str
    session: Optional[ElderDeviceSessionResponse] = None


class PairingPendingItem(UTCBaseModel):
    """Pending pairing request shown on the Adult dashboard."""

    pairing_id: int
    elder_id: int
    elder_name: str
    status: str
    device_name: Optional[str] = None
    device_info: Optional[str] = None
    requested_at: Optional[UTCDatetime] = None
    expires_at: UTCDatetime


class PairingDecisionResponse(UTCBaseModel):
    """Response after Adult approves or rejects a pairing request."""

    pairing_id: int
    status: str
    elder_id: int
    device: Optional[ElderDeviceResponse] = None


class ElderDeviceRefreshRequest(BaseModel):
    """Optional JSON refresh token payload (cookie also supported)."""

    refresh_token: Optional[str] = Field(default=None, min_length=16, max_length=256)


class DeviceRevokeResponse(BaseModel):
    """Acknowledgement when an Adult revokes a paired Elder device."""

    ok: bool = True
    device_id: int
    revoked: bool = True
