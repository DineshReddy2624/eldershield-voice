"""Demo Mode SOS trigger and environment reset endpoints."""

from typing import Optional

from fastapi import APIRouter, Body, Depends
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database.session import get_db
from app.schemas.demo import (
    DemoResetResponse,
    DemoSimulationResponse,
    DemoTriggerSosRequest,
)
from app.services import demo_service

router = APIRouter(prefix="/api/demo", tags=["Demo"])


@router.post("/sos", response_model=DemoSimulationResponse)
def trigger_demo_sos(
    payload: Optional[DemoTriggerSosRequest] = Body(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DemoSimulationResponse:
    """Start an accelerated simulated SOS for the seeded demo elder (Demo Mode only)."""
    return demo_service.start_demo_sos(db=db, settings=settings, payload=payload)


@router.post("/reset", response_model=DemoResetResponse)
def reset_demo(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DemoResetResponse:
    """Reset elder-domain tables to deterministic demo seed while keeping auth users."""
    return demo_service.reset_demo_environment(db=db, settings=settings)
