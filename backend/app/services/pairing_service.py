"""QR/manual pairing workflow, Adult approval, and restricted Elder device sessions."""

from datetime import timedelta
import secrets
from typing import List, Optional

from fastapi import Response
import segno
from sqlalchemy.orm import Session

from app.config import Settings
from app.core.deps import (
    ELDER_DEVICE_COOKIE_NAME,
    ELDER_REFRESH_COOKIE_NAME,
)
from app.core.exceptions import AppError
from app.core.security import create_access_token, hash_token, verify_token_hash
from app.core.time import ensure_utc, utcnow
from app.models import ElderDevice, ElderFamilyLink, ElderProfile, PairingSession, User
from app.schemas.elders import ElderResponse
from app.schemas.pairing import (
    DeviceRevokeResponse,
    ElderDeviceResponse,
    ElderDeviceSessionResponse,
    PairingClaimRequest,
    PairingClaimResponse,
    PairingCreateResponse,
    PairingDecisionResponse,
    PairingPendingItem,
    PairingSubmitRequest,
    PairingSubmitResponse,
)
from app.services.audit_service import record_audit_log
from app.services.elder_service import authorize_elder_access


def set_elder_device_cookies(
    response: Response,
    access_token: str,
    refresh_token: str,
    settings: Settings,
) -> None:
    """Attach HttpOnly cookies for the restricted Elder device session."""
    response.set_cookie(
        key=ELDER_DEVICE_COOKIE_NAME,
        value=access_token,
        httponly=True,
        secure=not settings.is_demo_mode,
        samesite="lax",
        max_age=settings.elder_device_token_expire_minutes * 60,
        path="/",
    )
    response.set_cookie(
        key=ELDER_REFRESH_COOKIE_NAME,
        value=refresh_token,
        httponly=True,
        secure=not settings.is_demo_mode,
        samesite="lax",
        max_age=settings.elder_device_refresh_days * 86400,
        path="/",
    )


def clear_elder_device_cookies(response: Response) -> None:
    """Clear Elder device session cookies."""
    response.delete_cookie(key=ELDER_DEVICE_COOKIE_NAME, path="/")
    response.delete_cookie(key=ELDER_REFRESH_COOKIE_NAME, path="/")


def _issue_elder_device_session(
    *,
    device: ElderDevice,
    elder: ElderProfile,
    settings: Settings,
    db: Session,
) -> ElderDeviceSessionResponse:
    """Mint a restricted elder_device JWT and refresh token (stored hashed)."""
    raw_refresh = secrets.token_urlsafe(32)
    access_jwt = create_access_token(
        subject=f"device:{device.id}",
        secret_key=settings.jwt_secret_key,
        expires_minutes=settings.elder_device_token_expire_minutes,
        extra_claims={
            "token_type": "elder_device",
            "role": "elder_device",
            "device_id": device.id,
            "elder_id": elder.id,
        },
    )
    device.session_token_hash = hash_token(access_jwt)
    device.refresh_token_hash = hash_token(raw_refresh)
    device.last_seen_at = utcnow()
    db.commit()
    db.refresh(device)
    return ElderDeviceSessionResponse(
        device=ElderDeviceResponse.model_validate(device),
        elder=ElderResponse.model_validate(elder),
        access_token=access_jwt,
        refresh_token=raw_refresh,
        expires_in_seconds=settings.elder_device_token_expire_minutes * 60,
    )


def create_pairing_session(
    *,
    elder_id: int,
    adult: User,
    db: Session,
    settings: Settings,
) -> PairingCreateResponse:
    """Create a short-lived QR + manual pairing session for an Adult-owned elder."""
    elder = authorize_elder_access(elder_id=elder_id, user=adult, db=db, settings=settings)

    now = utcnow()
    # Expire any stale unconsumed sessions for this elder created by this adult
    (
        db.query(PairingSession)
        .filter(
            PairingSession.elder_id == elder.id,
            PairingSession.status == "WAITING_FOR_ELDER",
            PairingSession.expires_at <= now,
        )
        .update({"status": "EXPIRED"}, synchronize_session=False)
    )

    raw_token = secrets.token_urlsafe(24)
    raw_code = f"{secrets.randbelow(900000) + 100000}"
    expires_at = now + timedelta(minutes=settings.pairing_expiry_minutes)

    session = PairingSession(
        elder_id=elder.id,
        adult_user_id=adult.id,
        pairing_token_hash=hash_token(raw_token),
        pairing_code_hash=hash_token(raw_code),
        status="WAITING_FOR_ELDER",
        expires_at=expires_at,
    )
    db.add(session)
    db.flush()

    base_url = settings.frontend_base_url.rstrip("/")
    pairing_url = f"{base_url}/elder/pair?token={raw_token}"
    qr = segno.make(pairing_url, error="m")
    qr_svg_data_uri = qr.svg_data_uri(scale=6, border=2)

    record_audit_log(
        db,
        actor_type="family",
        actor_id=str(adult.id),
        action="PAIRING_SESSION_CREATED",
        target_type="pairing_session",
        target_id=str(session.id),
        details={"elder_id": elder.id},
    )
    db.commit()
    db.refresh(session)

    return PairingCreateResponse(
        pairing_id=session.id,
        elder_id=elder.id,
        elder_name=elder.display_name,
        pairing_code=raw_code,
        pairing_url=pairing_url,
        qr_svg_data_uri=qr_svg_data_uri,
        status=session.status,
        expires_at=session.expires_at,
    )


def submit_pairing_request(
    *,
    payload: PairingSubmitRequest,
    db: Session,
    ip_address: Optional[str] = None,
) -> PairingSubmitResponse:
    """Validate QR token or manual code from Elder phone and await Adult approval."""
    now = utcnow()
    session: Optional[PairingSession] = None

    if payload.pairing_token and payload.pairing_token.strip():
        token_hash = hash_token(payload.pairing_token.strip())
        session = (
            db.query(PairingSession)
            .filter(PairingSession.pairing_token_hash == token_hash)
            .first()
        )
    elif payload.pairing_code and payload.pairing_code.strip():
        code_hash = hash_token(payload.pairing_code.strip())
        session = (
            db.query(PairingSession)
            .filter(
                PairingSession.pairing_code_hash == code_hash,
                PairingSession.status == "WAITING_FOR_ELDER",
            )
            .order_by(PairingSession.id.desc())
            .first()
        )
        if session is None:
            # Check if a consumed/expired session matches this code
            any_session = (
                db.query(PairingSession)
                .filter(PairingSession.pairing_code_hash == code_hash)
                .order_by(PairingSession.id.desc())
                .first()
            )
            if any_session is not None:
                session = any_session

    if session is None:
        raise AppError(404, "PAIRING_INVALID", "Invalid pairing code or QR token.")

    if ensure_utc(session.expires_at) <= now:
        if session.status in ("WAITING_FOR_ELDER", "PENDING_ADULT_APPROVAL"):
            session.status = "EXPIRED"
            db.commit()
        raise AppError(410, "PAIRING_EXPIRED", "Pairing request has expired. Please ask your family for a new code.")

    if session.status != "WAITING_FOR_ELDER" or session.consumed_at is not None:
        raise AppError(409, "PAIRING_ALREADY_USED", "This pairing code has already been used.")

    elder = db.query(ElderProfile).filter(ElderProfile.id == session.elder_id).first()
    if elder is None:
        raise AppError(404, "ELDER_NOT_FOUND", "Elder profile not found.")

    raw_claim = secrets.token_urlsafe(24)
    session.status = "PENDING_ADULT_APPROVAL"
    session.requested_device_name = payload.device_name.strip()
    session.requested_device_info = payload.device_info.strip() if payload.device_info else None
    session.claim_token_hash = hash_token(raw_claim)
    session.requested_at = now

    record_audit_log(
        db,
        actor_type="elder_device",
        action="PAIRING_REQUEST_SUBMITTED",
        target_type="pairing_session",
        target_id=str(session.id),
        details={"elder_id": elder.id, "device_name": session.requested_device_name},
        ip_address=ip_address,
    )
    db.commit()

    return PairingSubmitResponse(
        pairing_id=session.id,
        status=session.status,
        elder_name=elder.display_name,
        claim_token=raw_claim,
        expires_at=session.expires_at,
    )


def list_pending_pairings(adult: User, db: Session) -> List[PairingPendingItem]:
    """Return pending pairing requests for all elders linked to the authenticated Adult."""
    now = utcnow()
    rows = (
        db.query(PairingSession, ElderProfile)
        .join(ElderProfile, ElderProfile.id == PairingSession.elder_id)
        .join(ElderFamilyLink, ElderFamilyLink.elder_id == ElderProfile.id)
        .filter(
            ElderFamilyLink.user_id == adult.id,
            PairingSession.status == "PENDING_ADULT_APPROVAL",
            PairingSession.expires_at > now,
        )
        .order_by(PairingSession.requested_at.desc(), PairingSession.id.desc())
        .all()
    )
    return [
        PairingPendingItem(
            pairing_id=ps.id,
            elder_id=ps.elder_id,
            elder_name=elder.display_name,
            status=ps.status,
            device_name=ps.requested_device_name,
            device_info=ps.requested_device_info,
            requested_at=ps.requested_at,
            expires_at=ps.expires_at,
        )
        for ps, elder in rows
    ]


def approve_pairing_request(
    *,
    pairing_id: int,
    adult: User,
    db: Session,
    settings: Settings,
) -> PairingDecisionResponse:
    """Atomically approve a pending pairing request and create a revocable ElderDevice."""
    session = db.query(PairingSession).filter(PairingSession.id == pairing_id).first()
    if session is None:
        raise AppError(404, "PAIRING_NOT_FOUND", "Pairing request not found.")

    elder = authorize_elder_access(
        elder_id=session.elder_id, user=adult, db=db, settings=settings
    )
    now = utcnow()
    if ensure_utc(session.expires_at) <= now:
        session.status = "EXPIRED"
        db.commit()
        raise AppError(410, "PAIRING_EXPIRED", "Pairing request has expired.")

    if session.status != "PENDING_ADULT_APPROVAL" or session.consumed_at is not None:
        raise AppError(409, "PAIRING_INVALID_STATE", "Pairing request is not awaiting approval.")

    # Atomic state transition to prevent double approval
    updated = (
        db.query(PairingSession)
        .filter(
            PairingSession.id == session.id,
            PairingSession.status == "PENDING_ADULT_APPROVAL",
            PairingSession.consumed_at.is_(None),
        )
        .update(
            {
                "status": "APPROVED",
                "approved_at": now,
                "consumed_at": now,
            },
            synchronize_session=False,
        )
    )
    if updated == 0:
        db.rollback()
        raise AppError(409, "PAIRING_INVALID_STATE", "Pairing request was already processed.")

    device = ElderDevice(
        elder_id=elder.id,
        device_identifier=f"dev_{secrets.token_hex(12)}",
        device_name=session.requested_device_name or "Elder Phone",
        session_token_hash=hash_token(secrets.token_urlsafe(24)),
        paired_at=now,
        is_active=True,
    )
    db.add(device)
    db.flush()

    record_audit_log(
        db,
        actor_type="family",
        actor_id=str(adult.id),
        action="PAIRING_APPROVED",
        target_type="elder_device",
        target_id=str(device.id),
        details={"elder_id": elder.id, "pairing_id": session.id},
    )
    db.commit()
    db.refresh(device)

    return PairingDecisionResponse(
        pairing_id=session.id,
        status="APPROVED",
        elder_id=elder.id,
        device=ElderDeviceResponse.model_validate(device),
    )


def reject_pairing_request(
    *,
    pairing_id: int,
    adult: User,
    db: Session,
    settings: Settings,
) -> PairingDecisionResponse:
    """Reject a pending pairing request without creating a device session."""
    session = db.query(PairingSession).filter(PairingSession.id == pairing_id).first()
    if session is None:
        raise AppError(404, "PAIRING_NOT_FOUND", "Pairing request not found.")

    elder = authorize_elder_access(
        elder_id=session.elder_id, user=adult, db=db, settings=settings
    )
    if session.status != "PENDING_ADULT_APPROVAL" or session.consumed_at is not None:
        raise AppError(409, "PAIRING_INVALID_STATE", "Pairing request is not awaiting approval.")

    now = utcnow()
    session.status = "REJECTED"
    session.consumed_at = now
    record_audit_log(
        db,
        actor_type="family",
        actor_id=str(adult.id),
        action="PAIRING_REJECTED",
        target_type="pairing_session",
        target_id=str(session.id),
        details={"elder_id": elder.id},
    )
    db.commit()
    return PairingDecisionResponse(
        pairing_id=session.id,
        status="REJECTED",
        elder_id=elder.id,
        device=None,
    )


def claim_pairing_session(
    *,
    pairing_id: int,
    payload: PairingClaimRequest,
    db: Session,
    settings: Settings,
) -> PairingClaimResponse:
    """Allow the waiting Elder phone to poll status and claim its restricted session once approved."""
    session = db.query(PairingSession).filter(PairingSession.id == pairing_id).first()
    if session is None:
        raise AppError(404, "PAIRING_NOT_FOUND", "Pairing request not found.")

    if not session.claim_token_hash or not verify_token_hash(
        payload.claim_token, session.claim_token_hash
    ):
        raise AppError(403, "PAIRING_CLAIM_FORBIDDEN", "Invalid pairing claim token.")

    now = utcnow()
    if session.status in ("WAITING_FOR_ELDER", "PENDING_ADULT_APPROVAL") and ensure_utc(session.expires_at) <= now:
        session.status = "EXPIRED"
        db.commit()

    if session.status != "APPROVED":
        return PairingClaimResponse(pairing_id=session.id, status=session.status, session=None)

    if session.session_claimed_at is not None:
        raise AppError(409, "PAIRING_ALREADY_CLAIMED", "Device session was already claimed.")

    device = (
        db.query(ElderDevice)
        .filter(
            ElderDevice.elder_id == session.elder_id,
            ElderDevice.is_active.is_(True),
            ElderDevice.revoked_at.is_(None),
        )
        .order_by(ElderDevice.id.desc())
        .first()
    )
    elder = db.query(ElderProfile).filter(ElderProfile.id == session.elder_id).first()
    if device is None or elder is None:
        raise AppError(404, "DEVICE_NOT_FOUND", "Approved elder device not found.")

    session.session_claimed_at = now
    device_session = _issue_elder_device_session(
        device=device, elder=elder, settings=settings, db=db
    )
    return PairingClaimResponse(
        pairing_id=session.id,
        status="APPROVED",
        session=device_session,
    )


def list_elder_devices(
    *,
    elder_id: int,
    adult: User,
    db: Session,
    settings: Settings,
) -> List[ElderDeviceResponse]:
    """List paired devices for an Adult-owned elder."""
    elder = authorize_elder_access(elder_id=elder_id, user=adult, db=db, settings=settings)
    devices = (
        db.query(ElderDevice)
        .filter(ElderDevice.elder_id == elder.id)
        .order_by(ElderDevice.paired_at.desc())
        .all()
    )
    return [ElderDeviceResponse.model_validate(d) for d in devices]


def revoke_elder_device(
    *,
    elder_id: int,
    device_id: int,
    adult: User,
    db: Session,
    settings: Settings,
) -> DeviceRevokeResponse:
    """Revoke a paired elder device so its session is immediately invalidated."""
    elder = authorize_elder_access(elder_id=elder_id, user=adult, db=db, settings=settings)
    device = (
        db.query(ElderDevice)
        .filter(ElderDevice.id == device_id, ElderDevice.elder_id == elder.id)
        .first()
    )
    if device is None:
        raise AppError(404, "DEVICE_NOT_FOUND", "Elder device not found.")

    device.is_active = False
    device.revoked_at = utcnow()
    remaining_active = (
        db.query(ElderDevice)
        .filter(ElderDevice.elder_id == elder.id, ElderDevice.is_active.is_(True), ElderDevice.id != device.id)
        .count()
    )
    if remaining_active == 0:
        elder.pairing_code_used_at = None
        if not elder.pairing_code:
            elder.pairing_code = f"PAIR-{secrets.token_hex(4).upper()}"
    record_audit_log(
        db,
        actor_type="family",
        actor_id=str(adult.id),
        action="DEVICE_REVOKED",
        target_type="elder_device",
        target_id=str(device.id),
        details={"elder_id": elder.id},
    )
    db.commit()
    return DeviceRevokeResponse(ok=True, device_id=device.id, revoked=True)


def refresh_elder_device_session(
    *,
    raw_refresh_token: str,
    db: Session,
    settings: Settings,
) -> ElderDeviceSessionResponse:
    """Renew an active, non-revoked Elder device session using its refresh token."""
    refresh_hash = hash_token(raw_refresh_token)
    device = (
        db.query(ElderDevice)
        .filter(ElderDevice.refresh_token_hash == refresh_hash)
        .first()
    )
    if device is None or not device.is_active or device.revoked_at is not None:
        raise AppError(401, "DEVICE_REVOKED", "Elder device session is invalid or revoked.")

    elder = db.query(ElderProfile).filter(ElderProfile.id == device.elder_id).first()
    if elder is None:
        raise AppError(404, "ELDER_NOT_FOUND", "Paired elder profile not found.")

    return _issue_elder_device_session(device=device, elder=elder, settings=settings, db=db)
