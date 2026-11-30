"""Daily check-in status and safety confirmation endpoints."""

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.core.deps import get_optional_elder_device
from app.database.session import get_db
from app.models import ElderDevice, User
from app.schemas.checkin import (
    CheckinRespondRequest,
    CheckinRespondResponse,
    CheckinStatusResponse,
)
from app.services.checkin_service import get_today_checkin_status, respond_to_checkin
from app.services.elder_service import (
    get_optional_current_user,
    resolve_query_elder_access,
)

router = APIRouter(prefix="/api/checkin", tags=["Check-in"])


@router.get("/status", response_model=CheckinStatusResponse)
def get_checkin_status(
    elder_id: Optional[int] = Query(default=None, ge=1),
    user: Optional[User] = Depends(get_optional_current_user),
    device: Optional[ElderDevice] = Depends(get_optional_elder_device),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CheckinStatusResponse:
    """Return today's safety check-in status in the elder's timezone."""
    elder = resolve_query_elder_access(
        elder_id=elder_id, user=user, db=db, settings=settings, device=device
    )
    return get_today_checkin_status(elder=elder, db=db)


@router.post("/respond", response_model=CheckinRespondResponse)
def respond_checkin(
    payload: CheckinRespondRequest,
    user: Optional[User] = Depends(get_optional_current_user),
    device: Optional[ElderDevice] = Depends(get_optional_elder_device),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CheckinRespondResponse:
    """Record today's daily safety check-in (SAFE, NOT_SAFE, or NEED_HELP) and notify Adult."""
    elder = resolve_query_elder_access(
        elder_id=payload.elder_id, user=user, db=db, settings=settings, device=device
    )
    return respond_to_checkin(
        db=db,
        elder=elder,
        action=payload.action,
        response_method=payload.response_method,
        original_transcript=payload.original_transcript,
    )
