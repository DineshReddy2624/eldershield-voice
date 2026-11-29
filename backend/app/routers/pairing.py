"""QR/manual pairing, Adult approval, and Elder device session endpoints."""

from typing import List

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.core.deps import (
    ELDER_REFRESH_COOKIE_NAME,
    get_current_adult,
    get_current_elder_device,
)
from app.core.exceptions import AppError
from app.database.session import get_db
from app.models import ElderDevice, ElderProfile, User
from app.schemas.elders import ElderResponse
from app.schemas.pairing import (
    DeviceRevokeResponse,
    ElderDeviceRefreshRequest,
    ElderDeviceResponse,
    ElderDeviceSessionResponse,
    PairingClaimRequest,
    PairingClaimResponse,
    PairingCreateRequest,
    PairingCreateResponse,
    PairingDecisionResponse,
    PairingPendingItem,
    PairingSubmitRequest,
    PairingSubmitResponse,
)
from app.services.pairing_service import (
    approve_pairing_request,
    claim_pairing_session,
    clear_elder_device_cookies,
    create_pairing_session,
    list_elder_devices,
    list_pending_pairings,
    refresh_elder_device_session,
    reject_pairing_request,
    revoke_elder_device,
    set_elder_device_cookies,
    submit_pairing_request,
)

router = APIRouter(prefix="/api", tags=["Pairing & Elder Devices"])


@router.post("/pairing/create", response_model=PairingCreateResponse)
def create_pairing(
    payload: PairingCreateRequest,
    adult: User = Depends(get_current_adult),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> PairingCreateResponse:
    """Create a QR code + manual verification code pairing session for an elder."""
    return create_pairing_session(
        elder_id=payload.elder_id, adult=adult, db=db, settings=settings
    )


@router.post("/pairing/submit", response_model=PairingSubmitResponse)
def submit_pairing(
    payload: PairingSubmitRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> PairingSubmitResponse:
    """Submit a scanned QR token or manual pairing code from the Elder phone."""
    ip_address = request.client.host if request.client else None
    return submit_pairing_request(payload=payload, db=db, ip_address=ip_address)


@router.post("/pairing/{pairing_id}/claim", response_model=PairingClaimResponse)
def claim_pairing(
    pairing_id: int,
    payload: PairingClaimRequest,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> PairingClaimResponse:
    """Poll approval status and claim the restricted Elder device session once approved."""
    res = claim_pairing_session(
        pairing_id=pairing_id, payload=payload, db=db, settings=settings
    )
    if res.session is not None:
        set_elder_device_cookies(
            response,
            res.session.access_token,
            res.session.refresh_token,
            settings,
        )
    return res


@router.get("/pairing/pending", response_model=List[PairingPendingItem])
def get_pending_pairings(
    adult: User = Depends(get_current_adult),
    db: Session = Depends(get_db),
) -> List[PairingPendingItem]:
    """List pending elder device pairing requests awaiting this Adult's approval."""
    return list_pending_pairings(adult=adult, db=db)


@router.post("/pairing/{pairing_id}/approve", response_model=PairingDecisionResponse)
def approve_pairing(
    pairing_id: int,
    adult: User = Depends(get_current_adult),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> PairingDecisionResponse:
    """Approve a pending elder device pairing request."""
    return approve_pairing_request(
        pairing_id=pairing_id, adult=adult, db=db, settings=settings
    )


@router.post("/pairing/{pairing_id}/reject", response_model=PairingDecisionResponse)
def reject_pairing(
    pairing_id: int,
    adult: User = Depends(get_current_adult),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> PairingDecisionResponse:
    """Reject a pending elder device pairing request."""
    return reject_pairing_request(
        pairing_id=pairing_id, adult=adult, db=db, settings=settings
    )


@router.get("/elders/{elder_id}/devices", response_model=List[ElderDeviceResponse])
def get_devices(
    elder_id: int,
    adult: User = Depends(get_current_adult),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> List[ElderDeviceResponse]:
    """List paired devices for an elder managed by the authenticated Adult."""
    return list_elder_devices(
        elder_id=elder_id, adult=adult, db=db, settings=settings
    )


@router.delete(
    "/elders/{elder_id}/devices/{device_id}",
    response_model=DeviceRevokeResponse,
)
def delete_device(
    elder_id: int,
    device_id: int,
    adult: User = Depends(get_current_adult),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DeviceRevokeResponse:
    """Revoke a paired elder device so it can no longer access Elder APIs."""
    return revoke_elder_device(
        elder_id=elder_id, device_id=device_id, adult=adult, db=db, settings=settings
    )


@router.get("/elder-device/me", response_model=ElderDeviceSessionResponse)
def elder_device_me(
    device: ElderDevice = Depends(get_current_elder_device),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ElderDeviceSessionResponse:
    """Return the active paired device and its bound elder profile."""
    elder = db.query(ElderProfile).filter(ElderProfile.id == device.elder_id).first()
    if elder is None:
        raise AppError(404, "ELDER_NOT_FOUND", "Paired elder profile not found.")
    return ElderDeviceSessionResponse(
        device=ElderDeviceResponse.model_validate(device),
        elder=ElderResponse.model_validate(elder),
        access_token="",
        refresh_token="",
        expires_in_seconds=settings.elder_device_token_expire_minutes * 60,
    )


@router.post("/elder-device/refresh", response_model=ElderDeviceSessionResponse)
def elder_device_refresh(
    request: Request,
    response: Response,
    payload: ElderDeviceRefreshRequest | None = None,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ElderDeviceSessionResponse:
    """Refresh an active, non-revoked Elder device session."""
    raw_refresh = (
        payload.refresh_token
        if payload and payload.refresh_token
        else request.cookies.get(ELDER_REFRESH_COOKIE_NAME)
    )
    if not raw_refresh:
        raise AppError(401, "UNAUTHORIZED", "Refresh token required.")
    res = refresh_elder_device_session(
        raw_refresh_token=raw_refresh.strip(), db=db, settings=settings
    )
    set_elder_device_cookies(response, res.access_token, res.refresh_token, settings)
    return res


@router.post("/elder-device/logout")
def elder_device_logout(response: Response) -> dict:
    """Clear the Elder device session cookies."""
    clear_elder_device_cookies(response)
    return {"ok": True}
