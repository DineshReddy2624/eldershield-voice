"""Pydantic schemas package."""

from app.schemas.auth import (
    AuthResponse,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
)
from app.schemas.checkin import (
    CheckinRespondRequest,
    CheckinRespondResponse,
    CheckinStatusResponse,
)
from app.schemas.contacts import (
    ContactResponse,
    ContactsBatchUpsertRequest,
    ContactUpsertRequest,
)
from app.schemas.demo import (
    DemoResetResponse,
    DemoSimulationResponse,
    DemoTriggerSosRequest,
)
from app.schemas.elders import (
    ElderCreateRequest,
    ElderResponse,
    PairRequest,
    PairResponse,
)
from app.schemas.events import SSEEventEnvelope
from app.schemas.medicine import (
    MedicineCreateRequest,
    MedicineListResponse,
    MedicineRespondRequest,
    MedicineRespondResponse,
    MedicineResponse,
)
from app.schemas.schedules import ScheduleCreateRequest, ScheduleResponse
from app.schemas.sos import (
    AckSummaryResponse,
    IncidentEventResponse,
    IncidentRespondRequest,
    IncidentRespondResponse,
    SosAcknowledgeRequest,
    SosCancelRequest,
    SosIncidentResponse,
    SosTriggerRequest,
)
from app.schemas.system import (
    ConfigStatusResponse,
    HealthResponse,
    IntegrationStatus,
    TimingConfigStatus,
    WelcomeResponse,
)
from app.schemas.voice import VoiceInterpretRequest, VoiceInterpretResponse

__all__ = [
    "AckSummaryResponse",
    "AuthResponse",
    "CheckinRespondRequest",
    "CheckinRespondResponse",
    "CheckinStatusResponse",
    "ConfigStatusResponse",
    "ContactResponse",
    "ContactUpsertRequest",
    "ContactsBatchUpsertRequest",
    "DemoResetResponse",
    "DemoSimulationResponse",
    "DemoTriggerSosRequest",
    "ElderCreateRequest",
    "ElderResponse",
    "HealthResponse",
    "IncidentEventResponse",
    "IncidentRespondRequest",
    "IncidentRespondResponse",
    "IntegrationStatus",
    "MedicineCreateRequest",
    "MedicineListResponse",
    "MedicineRespondRequest",
    "MedicineRespondResponse",
    "MedicineResponse",
    "PairRequest",
    "PairResponse",
    "SSEEventEnvelope",
    "ScheduleCreateRequest",
    "ScheduleResponse",
    "SosAcknowledgeRequest",
    "SosCancelRequest",
    "SosIncidentResponse",
    "SosTriggerRequest",
    "TimingConfigStatus",
    "UserLoginRequest",
    "UserRegisterRequest",
    "UserResponse",
    "VoiceInterpretRequest",
    "VoiceInterpretResponse",
    "WelcomeResponse",
]
