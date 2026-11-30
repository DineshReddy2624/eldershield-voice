"""String-backed domain enums for ElderShield Voice."""

from enum import Enum


class LanguageCode(str, Enum):
    """Supported regional and fallback languages."""

    TE = "te"
    HI = "hi"
    TA = "ta"
    EN = "en"


class ScheduleKind(str, Enum):
    """Supported schedule entry categories."""

    MEDICINE = "MEDICINE"
    CHECKIN = "CHECKIN"


class IncidentStatus(str, Enum):
    """Lifecycle states for SOS incidents."""

    PENDING_CANCEL = "PENDING_CANCEL"
    OPEN = "OPEN"
    ACKNOWLEDGED = "ACKNOWLEDGED"
    CANCELLED = "CANCELLED"
    FAILED = "FAILED"


class MedicineStatus(str, Enum):
    """Lifecycle states for scheduled medicine reminders."""

    PENDING = "PENDING"
    TAKEN = "TAKEN"
    LATER = "LATER"
    DELAYED = "DELAYED"
    MISSED_UNCONFIRMED = "MISSED_UNCONFIRMED"


class CheckinStatus(str, Enum):
    """Lifecycle states for daily safety check-ins."""

    PENDING = "PENDING"
    SAFE = "SAFE"
    UNCONFIRMED = "UNCONFIRMED"


class RecurrenceType(str, Enum):
    """Recurrence pattern for medicine schedules."""

    DAILY = "DAILY"
    DATE_RANGE = "DATE_RANGE"
