"""Pydantic response schemas for system, health, and configuration endpoints."""

from pydantic import BaseModel, Field


class WelcomeResponse(BaseModel):
    """Root application welcome payload."""

    application: str = Field(..., examples=["ElderShield Voice"])
    version: str = Field(..., examples=["0.1.0"])
    message: str
    docs_url: str = "/docs"


class HealthResponse(BaseModel):
    """Health check response payload."""

    status: str = Field(..., examples=["healthy"])
    application: str = Field(..., examples=["ElderShield Voice"])
    database: str = Field(..., examples=["sqlite"])
    database_connected: bool = True


class IntegrationStatus(BaseModel):
    """Boolean flags indicating whether optional integrations are configured."""

    supabase_configured: bool
    openai_configured: bool
    gemini_configured: bool
    twilio_configured: bool


class ConfigStatusResponse(BaseModel):
    """Non-sensitive runtime configuration status."""

    application: str
    app_mode: str
    demo_mode: bool
    configured_database_mode: str
    active_database_mode: str
    database_initialized: bool
    demo_profiles_count: int
    integrations: IntegrationStatus
