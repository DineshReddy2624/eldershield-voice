"""Elder profile, contact upsert, device pairing, and access authorization services."""

import secrets
from typing import List, Optional, Union

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.core.exceptions import AppError
from app.core.time import utcnow
from app.database.session import get_db
from app.models import ElderFamilyLink, ElderProfile, FamilyContact, User
from app.schemas.contacts import (
    ContactResponse,
    ContactsBatchUpsertRequest,
    ContactUpsertRequest,
)
from app.schemas.elders import ElderCreateRequest, ElderResponse, PairRequest, PairResponse
from app.seed import DEMO_PAIRING_CODE
from app.services.auth_service import get_user_from_token

_optional_bearer = HTTPBearer(auto_error=False)
MAX_CONTACTS_PER_ELDER = 3


def get_optional_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_optional_bearer),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Optional[User]:
    """Decode Bearer JWT if supplied; return None if no Authorization header was sent."""
    if credentials is not None:
        raw_token = credentials.credentials.strip()
        if raw_token.lower().startswith("bearer "):
            raw_token = raw_token[7:].strip()
        return get_user_from_token(
            token=raw_token, db=db, settings=settings
        )
    if request.headers.get("authorization"):
        raise AppError(401, "UNAUTHORIZED", "Invalid authentication credentials.")
    return None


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
) -> ElderProfile:
    """
    Enforce elder access rules:
    - Outside demo mode with no JWT: 401.
    - Valid JWT: require a row in elder_family_links for (user, elder); else 403 FORBIDDEN_ELDER.
    - Demo mode with no JWT: allow access to the seeded demo elder only.
    """
    if user is None and not settings.is_demo_mode:
        raise AppError(401, "UNAUTHORIZED", "Authentication required.")

    elder = db.query(ElderProfile).filter(ElderProfile.id == elder_id).first()
    if elder is None:
        raise AppError(404, "ELDER_NOT_FOUND", "Elder profile not found.")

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
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ElderProfile:
    """FastAPI dependency enforcing elder-level access authorization."""
    return authorize_elder_access(
        elder_id=elder_id, user=user, db=db, settings=settings
    )


def resolve_query_elder_access(
    elder_id: Optional[int],
    user: Optional[User],
    db: Session,
    settings: Settings,
) -> ElderProfile:
    """Resolve an optional `elder_id` query parameter under the elder authorization policy."""
    if user is None and not settings.is_demo_mode:
        raise AppError(401, "UNAUTHORIZED", "Authentication required.")

    if elder_id is not None:
        return authorize_elder_access(
            elder_id=elder_id, user=user, db=db, settings=settings
        )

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
    user: Optional[User], db: Session, settings: Settings
) -> List[ElderResponse]:
    """List elders visible to the current caller (linked elders for JWT, demo elder in Demo Mode)."""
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
    """Create an elder profile and automatically link it to the authenticated user."""
    if user is None:
        raise AppError(
            401,
            "UNAUTHORIZED",
            "Authentication required to create a new elder profile.",
        )

    elder = ElderProfile(
        display_name=payload.display_name,
        language=payload.language.value,
        timezone=payload.timezone,
        pairing_code=_generate_unique_pairing_code(db),
        pairing_used_at=None,
    )
    db.add(elder)
    db.flush()

    link = ElderFamilyLink(user_id=user.id, elder_id=elder.id)
    db.add(link)
    db.commit()
    db.refresh(elder)
    return ElderResponse.model_validate(elder)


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


def pair_elder_device(payload: PairRequest, db: Session) -> PairResponse:
    """Consume a one-time pairing code atomically and return paired elder details."""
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

    db.refresh(elder)
    return PairResponse(
        elder_id=elder.id,
        display_name=elder.display_name,
        language=elder.language,
        timezone=elder.timezone,
        paired_at=elder.pairing_used_at or paired_at,
    )
