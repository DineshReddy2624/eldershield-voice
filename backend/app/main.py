"""FastAPI application entrypoint for ElderShield Voice."""

import asyncio
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse

from app.config import get_settings, validate_startup_security
from app.core.exceptions import configure_logging, register_exception_handlers
from app.core.swagger_docs import render_swagger_ui_html
from app.database.session import init_db
from app.routers.admin import router as admin_router
from app.routers.auth import router as auth_router
from app.routers.checkin import router as checkin_router
from app.routers.demo import router as demo_router
from app.routers.elders import router as elders_router
from app.routers.family import router as family_router
from app.routers.health import router as health_router
from app.routers.medicine import router as medicine_router
from app.routers.notifications import router as notifications_router
from app.routers.pairing import router as pairing_router
from app.routers.sos import router as sos_router
from app.routers.stream import router as stream_router
from app.routers.voice import router as voice_router
from app.services import events, scheduler

configure_logging()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Initialize database tables, seed demo data, and manage the single-worker scheduler."""
    settings_provider = app.dependency_overrides.get(get_settings, get_settings)
    active_settings = settings_provider()
    validate_startup_security(active_settings)
    events.set_event_loop(asyncio.get_running_loop())
    init_db()
    # Single-worker (--workers 1) requirement: scheduler and SSE bus run in-process.
    scheduler.start_scheduler(settings=active_settings)
    try:
        yield
    finally:
        await scheduler.stop_scheduler()
        events.clear_event_loop()


def create_application() -> FastAPI:
    """Construct and configure the FastAPI application."""
    active_settings = get_settings()
    validate_startup_security(active_settings)
    application = FastAPI(
        title=active_settings.app_name,
        version=active_settings.app_version,
        description=(
            "Multilingual, voice-first elderly safety and family assistance platform API."
        ),
        docs_url=None,
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    @application.get("/docs", include_in_schema=False)
    async def custom_swagger_ui_html() -> HTMLResponse:
        """Serve Swagger UI enhanced with dynamic schema-driven request body forms."""
        return render_swagger_ui_html(
            openapi_url=application.openapi_url or "/openapi.json",
            title=f"{application.title} - Swagger UI",
            swagger_ui_parameters={"persistAuthorization": True},
        )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=active_settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(application)
    application.include_router(health_router)
    application.include_router(auth_router)
    application.include_router(elders_router)
    application.include_router(pairing_router)
    application.include_router(family_router)
    application.include_router(medicine_router)
    application.include_router(notifications_router)
    application.include_router(checkin_router)
    application.include_router(sos_router)
    application.include_router(stream_router)
    application.include_router(voice_router)
    application.include_router(demo_router)
    application.include_router(admin_router)

    return application


app = create_application()
