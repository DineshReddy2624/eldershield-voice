"""Elder profile CRUD and legacy device pairing endpoints."""

from typing import List, Optional

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.core.deps import get_current_adult, get_optional_elder_device
from app.database.session import get_db
from app.models import ElderDevice, ElderProfile, User
from app.schemas.elders import (
    ElderCreateRequest,
    ElderResponse,
    ElderUpdateRequest,
    PairRequest,
    PairResponse,
)
from app.services.elder_service import (
    authorize_elder_access,
    create_elder_profile,
    delete_elder_profile,
    get_elder_access,
    get_optional_current_user,
    list_accessible_elders,
    pair_elder_device,
    update_elder_profile,
)

router = APIRouter(prefix="/api", tags=["Elders"])


@router.get("/elders", response_model=List[ElderResponse])
def list_elders(
    user: Optional[User] = Depends(get_optional_current_user),
    device: Optional[ElderDevice] = Depends(get_optional_elder_device),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> List[ElderResponse]:
    """Return elder profiles accessible to the current caller."""
    return list_accessible_elders(user=user, db=db, settings=settings, device=device)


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
    """Create a new elder profile and automatically link it to the authenticated Adult."""
    return create_elder_profile(payload=payload, user=user, db=db)


@router.get("/elders/{elder_id}", response_model=ElderResponse)
def get_elder(
    elder: ElderProfile = Depends(get_elder_access),
) -> ElderResponse:
    """Return a single elder profile if authorized."""
    return ElderResponse.model_validate(elder)


@router.put("/elders/{elder_id}", response_model=ElderResponse)
def update_elder(
    elder_id: int,
    payload: ElderUpdateRequest,
    adult: User = Depends(get_current_adult),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ElderResponse:
    """Update an elder profile linked to the authenticated Adult."""
    elder = authorize_elder_access(elder_id=elder_id, user=adult, db=db, settings=settings)
    return update_elder_profile(elder=elder, payload=payload, user=adult, db=db)


@router.delete("/elders/{elder_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_elder(
    elder_id: int,
    adult: User = Depends(get_current_adult),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> None:
    """Delete an elder profile linked to the authenticated Adult."""
    elder = authorize_elder_access(elder_id=elder_id, user=adult, db=db, settings=settings)
    delete_elder_profile(elder=elder, user=adult, db=db)


@router.post("/pair", response_model=PairResponse)
def pair_device(
    payload: PairRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> PairResponse:
    """Legacy one-step pairing endpoint preserved for compatibility."""
    return pair_elder_device(payload=payload, db=db, settings=settings)
