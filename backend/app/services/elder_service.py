"""Elder profile, contact upsert, device pairing, and access authorization services."""

import secrets
from typing import List, Optional, Union

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.core.deps import ACCESS_COOKIE_NAME, get_optional_elder_device
from app.core.exceptions import AppError
from app.core.security import create_access_token, decode_access_token, hash_token
from app.core.time import utcnow
from app.database.session import get_db
from app.models import ElderDevice, ElderFamilyLink, ElderProfile, FamilyContact, User
from app.schemas.contacts import (
    ContactResponse,
    ContactsBatchUpsertRequest,
    ContactUpsertRequest,
)
from app.schemas.elders import (
    ElderCreateRequest,
    ElderResponse,
    ElderUpdateRequest,
    PairRequest,
    PairResponse,
)
from app.seed import DEMO_PAIRING_CODE
from app.services.audit_service import record_audit_log
from app.services.auth_service import get_user_from_token

_optional_bearer = HTTPBearer(auto_error=False)
MAX_CONTACTS_PER_ELDER = 3


def get_optional_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_optional_bearer),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Optional[User]:
    """
    Decode Adult/Admin Bearer JWT or cookie if supplied.
    Returns None if no token was sent or if the token is an elder_device session.
    """
    raw_token: Optional[str] = None
    if credentials is not None:
        raw_token = credentials.credentials.strip()
        if raw_token.lower().startswith("bearer "):
            raw_token = raw_token[7:].strip()
    elif request.headers.get("authorization"):
        raise AppError(401, "UNAUTHORIZED", "Invalid authentication credentials.")
    else:
        cookie_token = request.cookies.get(ACCESS_COOKIE_NAME)
        if cookie_token:
            raw_token = cookie_token.strip()

    if not raw_token:
        return None

    try:
        payload = decode_access_token(raw_token, settings.jwt_secret_key)
        if payload.get("token_type") == "elder_device":
            return None
    except jwt.PyJWTError:
        raise AppError(401, "UNAUTHORIZED", "Could not validate credentials.")

    return get_user_from_token(token=raw_token, db=db, settings=settings)


def get_demo_elder(db: Session) -> ElderProfile:
    """Return the seeded demo elder profile or raise 404 if absent."""
    elder = (
        db.query(ElderProfile)
        .filter(ElderProfile.pairing_code == DEMO_PAIRING_CODE)
        .first()
    )
    if elder is None:
        raise AppError(404, "ELDER_NOT_FOUND", "Demo elder profile not found.")
    return elder


def authorize_elder_access(
    elder_id: int,
    user: Optional[User],
    db: Session,
    settings: Settings,
    device: Optional[ElderDevice] = None,
) -> ElderProfile:
    """
    Enforce elder access rules:
    - If ElderDevice session is present: allow ONLY its bound `device.elder_id`.
    - If User JWT is present: require `ElderFamilyLink` for (user, elder); else 403 FORBIDDEN_ELDER.
    - Outside demo mode with neither user nor device: 401.
    - Demo mode with neither user nor device: allow access to the seeded demo elder only.
    """
    if user is None and device is None and not settings.is_demo_mode:
        raise AppError(401, "UNAUTHORIZED", "Authentication required.")

    elder = db.query(ElderProfile).filter(ElderProfile.id == elder_id).first()
    if elder is None:
        raise AppError(404, "ELDER_NOT_FOUND", "Elder profile not found.")

    if device is not None:
        if device.elder_id != elder.id:
            raise AppError(
                403,
                "FORBIDDEN_ELDER",
                "This elder device is not authorized for the requested elder.",
            )
        return elder

    if user is not None:
        link = (
            db.query(ElderFamilyLink)
            .filter(
                ElderFamilyLink.user_id == user.id,
                ElderFamilyLink.elder_id == elder.id,
            )
            .first()
        )
        if link is None:
            raise AppError(
                403,
                "FORBIDDEN_ELDER",
                "You do not have access to this elder profile.",
            )
        return elder

    if elder.pairing_code != DEMO_PAIRING_CODE:
        raise AppError(
            401,
            "UNAUTHORIZED",
            "Authentication required to access non-demo elder profiles.",
        )
    return elder


def get_elder_access(
    elder_id: int,
    user: Optional[User] = Depends(get_optional_current_user),
    device: Optional[ElderDevice] = Depends(get_optional_elder_device),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ElderProfile:
    """FastAPI dependency enforcing elder-level access authorization."""
    return authorize_elder_access(
        elder_id=elder_id, user=user, db=db, settings=settings, device=device
    )


def resolve_query_elder_access(
    elder_id: Optional[int],
    user: Optional[User],
    db: Session,
    settings: Settings,
    device: Optional[ElderDevice] = None,
) -> ElderProfile:
    """Resolve an optional `elder_id` query parameter under the elder authorization policy."""
    if user is None and device is None and not settings.is_demo_mode:
        raise AppError(401, "UNAUTHORIZED", "Authentication required.")

    if elder_id is not None:
        return authorize_elder_access(
            elder_id=elder_id, user=user, db=db, settings=settings, device=device
        )

    if device is not None:
        elder = db.query(ElderProfile).filter(ElderProfile.id == device.elder_id).first()
        if elder is None:
            raise AppError(404, "ELDER_NOT_FOUND", "Paired elder profile not found.")
        return elder

    if user is not None:
        link = (
            db.query(ElderFamilyLink)
            .filter(ElderFamilyLink.user_id == user.id)
            .order_by(ElderFamilyLink.elder_id.asc())
            .first()
        )
        if link is None:
            raise AppError(
                404,
                "ELDER_NOT_FOUND",
                "No elder profile is linked to this user account.",
            )
        elder = db.query(ElderProfile).filter(ElderProfile.id == link.elder_id).first()
        if elder is None:
            raise AppError(404, "ELDER_NOT_FOUND", "Elder profile not found.")
        return elder

    return get_demo_elder(db)


def list_accessible_elders(
    user: Optional[User],
    db: Session,
    settings: Settings,
    device: Optional[ElderDevice] = None,
) -> List[ElderResponse]:
    """List elders visible to the current caller."""
    if device is not None:
        elder = db.query(ElderProfile).filter(ElderProfile.id == device.elder_id).first()
        return [ElderResponse.model_validate(elder)] if elder else []

    if user is None:
        if not settings.is_demo_mode:
            raise AppError(401, "UNAUTHORIZED", "Authentication required.")
        demo_elder = (
            db.query(ElderProfile)
            .filter(ElderProfile.pairing_code == DEMO_PAIRING_CODE)
            .first()
        )
        return [ElderResponse.model_validate(demo_elder)] if demo_elder else []

    elders = (
        db.query(ElderProfile)
        .join(ElderFamilyLink, ElderFamilyLink.elder_id == ElderProfile.id)
        .filter(ElderFamilyLink.user_id == user.id)
        .distinct()
        .order_by(ElderProfile.id.asc())
        .all()
    )
    return [ElderResponse.model_validate(elder) for elder in elders]


def _generate_unique_pairing_code(db: Session) -> str:
    """Generate a unique one-time elder device pairing code."""
    for _ in range(10):
        candidate = f"PAIR-{secrets.token_hex(4).upper()}"
        exists = (
            db.query(ElderProfile.id)
            .filter(ElderProfile.pairing_code == candidate)
            .first()
        )
        if exists is None:
            return candidate
    raise AppError(500, "PAIRING_GENERATION_FAILED", "Could not generate pairing code.")


def create_elder_profile(
    payload: ElderCreateRequest,
    user: Optional[User],
    db: Session,
) -> ElderResponse:
    """Create an elder profile and automatically link it to the authenticated Adult."""
    if user is None:
        raise AppError(
            401,
            "UNAUTHORIZED",
            "Authentication required to create a new elder profile.",
        )

    normalized_name = payload.display_name.strip().lower()
    existing_elder = (
        db.query(ElderProfile)
        .join(ElderFamilyLink, ElderFamilyLink.elder_id == ElderProfile.id)
        .filter(
            ElderFamilyLink.user_id == user.id,
            func.lower(func.trim(ElderProfile.display_name)) == normalized_name,
            ElderProfile.relationship_to_adult == payload.relationship_to_adult,
            ElderProfile.phone_number == payload.phone_number,
        )
        .order_by(ElderProfile.id.asc())
        .first()
    )
    if existing_elder is not None:
        return ElderResponse.model_validate(existing_elder)

    elder = ElderProfile(
        display_name=payload.display_name,
        language=payload.language.value,
        timezone=payload.timezone,
        age=payload.age,
        date_of_birth=payload.date_of_birth,
        gender=payload.gender,
        phone_number=payload.phone_number,
        relationship_to_adult=payload.relationship_to_adult,
        address=payload.address,
        medical_notes=payload.medical_notes,
        emergency_contact_name=payload.emergency_contact_name,
        emergency_contact_phone=payload.emergency_contact_phone,
        sharing_enabled=payload.sharing_enabled,
        pairing_code=_generate_unique_pairing_code(db),
        pairing_used_at=None,
    )
    db.add(elder)
    db.flush()

    link = ElderFamilyLink(user_id=user.id, elder_id=elder.id)
    db.add(link)
    record_audit_log(
        db,
        actor_type=user.role,
        actor_id=str(user.id),
        action="ELDER_CREATED",
        target_type="elder_profile",
        target_id=str(elder.id),
    )
    db.commit()
    db.refresh(elder)
    return ElderResponse.model_validate(elder)


def update_elder_profile(
    elder: ElderProfile,
    payload: ElderUpdateRequest,
    user: User,
    db: Session,
) -> ElderResponse:
    """Update an elder profile owned by the authenticated Adult."""
    update_data = payload.model_dump(exclude_unset=True)
    if "language" in update_data and update_data["language"] is not None:
        update_data["language"] = update_data["language"].value
    for field, value in update_data.items():
        setattr(elder, field, value)
    record_audit_log(
        db,
        actor_type=user.role,
        actor_id=str(user.id),
        action="ELDER_UPDATED",
        target_type="elder_profile",
        target_id=str(elder.id),
    )
    db.commit()
    db.refresh(elder)
    return ElderResponse.model_validate(elder)


def delete_elder_profile(
    elder: ElderProfile,
    user: User,
    db: Session,
) -> None:
    """Delete an elder profile owned by the authenticated Adult."""
    elder_id = elder.id
    record_audit_log(
        db,
        actor_type=user.role,
        actor_id=str(user.id),
        action="ELDER_DELETED",
        target_type="elder_profile",
        target_id=str(elder_id),
    )
    db.delete(elder)
    db.commit()


def list_elder_contacts(elder: ElderProfile, db: Session) -> List[ContactResponse]:
    """Return all priority contacts for an elder sorted by priority."""
    contacts = (
        db.query(FamilyContact)
        .filter(FamilyContact.elder_id == elder.id)
        .order_by(FamilyContact.priority.asc())
        .all()
    )
    return [ContactResponse.model_validate(c) for c in contacts]


def upsert_elder_contacts(
    elder: ElderProfile,
    payload: Union[ContactUpsertRequest, ContactsBatchUpsertRequest],
    db: Session,
) -> List[ContactResponse]:
    """Upsert priority 1-3 contacts for an elder while enforcing max 3 unique priorities."""
    items = (
        payload.contacts
        if isinstance(payload, ContactsBatchUpsertRequest)
        else [payload]
    )
    if len(items) > MAX_CONTACTS_PER_ELDER:
        raise AppError(
            400,
            "MAX_CONTACTS_EXCEEDED",
            "At most 3 emergency contacts are allowed per elder.",
        )

    seen_priorities = set()
    for item in items:
        if item.priority in seen_priorities:
            raise AppError(
                400,
                "DUPLICATE_PRIORITY",
                f"Duplicate priority {item.priority} in contact request.",
            )
        seen_priorities.add(item.priority)

    for item in items:
        existing = (
            db.query(FamilyContact)
            .filter(
                FamilyContact.elder_id == elder.id,
                FamilyContact.priority == item.priority,
            )
            .first()
        )
        if existing is not None:
            existing.name = item.name
            existing.phone = item.phone
            existing.preferred_language = item.preferred_language.value
            existing.enabled = item.enabled
        else:
            current_count = (
                db.query(FamilyContact)
                .filter(FamilyContact.elder_id == elder.id)
                .count()
            )
            if current_count >= MAX_CONTACTS_PER_ELDER:
                raise AppError(
                    409,
                    "MAX_CONTACTS_EXCEEDED",
                    "Maximum of 3 emergency contacts allowed per elder.",
                )
            db.add(
                FamilyContact(
                    elder_id=elder.id,
                    name=item.name,
                    phone=item.phone,
                    priority=item.priority,
                    preferred_language=item.preferred_language.value,
                    enabled=item.enabled,
                )
            )

    db.commit()
    return list_elder_contacts(elder=elder, db=db)


def pair_elder_device(
    payload: PairRequest,
    db: Session,
    settings: Optional[Settings] = None,
) -> PairResponse:
    """Legacy one-step pairing endpoint preserved for backwards compatibility."""
    active_settings = settings or get_settings()
    elder = (
        db.query(ElderProfile)
        .filter(ElderProfile.pairing_code == payload.pairing_code)
        .first()
    )
    if elder is None:
        raise AppError(404, "PAIRING_CODE_INVALID", "Pairing code is invalid.")

    paired_at = utcnow()
    updated_rows = (
        db.query(ElderProfile)
        .filter(
            ElderProfile.id == elder.id,
            ElderProfile.pairing_used_at.is_(None),
        )
        .update({"pairing_used_at": paired_at}, synchronize_session=False)
    )
    db.commit()
    if updated_rows == 0:
        raise AppError(409, "PAIRING_CODE_USED", "Pairing code has already been used.")

    device = ElderDevice(
        elder_id=elder.id,
        device_identifier=f"legacy-{secrets.token_hex(8)}",
        device_name="Elder Phone",
        session_token_hash=hash_token(secrets.token_hex(16)),
        refresh_token_hash=hash_token(secrets.token_hex(16)),
        paired_at=paired_at,
        last_seen_at=paired_at,
        is_active=True,
    )
    db.add(device)
    db.commit()
    db.refresh(device)

    access_jwt = create_access_token(
        subject=f"device:{device.id}",
        secret_key=active_settings.jwt_secret_key,
        expires_minutes=active_settings.elder_device_token_expire_minutes,
        extra_claims={
            "token_type": "elder_device",
            "role": "elder_device",
            "device_id": device.id,
            "elder_id": elder.id,
        },
    )
    device.session_token_hash = hash_token(access_jwt)
    db.commit()

    db.refresh(elder)
    return PairResponse(
        elder_id=elder.id,
        display_name=elder.display_name,
        language=elder.language,
        timezone=elder.timezone,
        paired_at=elder.pairing_used_at or paired_at,
        access_token=access_jwt,
    )
