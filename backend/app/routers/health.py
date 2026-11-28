"""Root, health check, and configuration status endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database.session import get_db
from app.schemas.system import ConfigStatusResponse, HealthResponse, WelcomeResponse
from app.services.system_service import get_config_status

router = APIRouter()


@router.get("/", response_model=WelcomeResponse, tags=["System"])
def read_root(settings: Settings = Depends(get_settings)) -> WelcomeResponse:
    """Return application welcome information."""
    return WelcomeResponse(
        application=settings.app_name,
        version=settings.app_version,
        message="Welcome to ElderShield Voice API. Multilingual elderly safety and family assistance foundation.",
        docs_url="/docs",
    )


@router.get("/api/health", response_model=HealthResponse, tags=["Health"])
def health_check(settings: Settings = Depends(get_settings)) -> HealthResponse:
    """Return service health status."""
    return HealthResponse(
        status="healthy",
        application=settings.app_name,
    )


@router.get("/api/config/status", response_model=ConfigStatusResponse, tags=["Configuration"])
def config_status(
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
) -> ConfigStatusResponse:
    """Return non-sensitive runtime application and database configuration status."""
    return get_config_status(settings=settings, db=db)
