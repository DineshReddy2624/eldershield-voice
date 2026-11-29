"""Elder profile and device pairing endpoints."""

from typing import List, Optional

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database.session import get_db
from app.models import User
from app.schemas.elders import ElderCreateRequest, ElderResponse, PairRequest, PairResponse
from app.services.elder_service import (
    create_elder_profile,
    get_optional_current_user,
    list_accessible_elders,
    pair_elder_device,
)

router = APIRouter(prefix="/api", tags=["Elders"])


@router.get("/elders", response_model=List[ElderResponse])
def list_elders(
    user: Optional[User] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> List[ElderResponse]:
    """Return elder profiles accessible to the current caller."""
    return list_accessible_elders(user=user, db=db, settings=settings)


@router.post(
    "/elders",
    response_model=ElderResponse,
    status_code=status.HTTP_201_CREATED,
    responses={401: {"description": "Authentication required to create a new elder profile"}},
)
def create_elder(
    payload: ElderCreateRequest,
    user: Optional[User] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
) -> ElderResponse:
    """Create a new elder profile and automatically link it to the authenticated user."""
    return create_elder_profile(payload=payload, user=user, db=db)


@router.post("/pair", response_model=PairResponse)
def pair_device(
    payload: PairRequest,
    db: Session = Depends(get_db),
) -> PairResponse:
    """Pair an elder device using a one-time pairing code."""
    return pair_elder_device(payload=payload, db=db)
