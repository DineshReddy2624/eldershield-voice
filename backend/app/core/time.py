"""UTC datetime helpers and Pydantic v2 ISO 8601 UTC serialization."""

from datetime import date, datetime, time, timedelta, timezone
from typing import Annotated, Tuple, overload
from zoneinfo import ZoneInfo

from pydantic import AfterValidator, BaseModel, ConfigDict, PlainSerializer, WithJsonSchema


def utcnow() -> datetime:
    """Return the current timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


@overload
def ensure_utc(dt: None) -> None: ...


@overload
def ensure_utc(dt: datetime) -> datetime: ...


def ensure_utc(dt: datetime | None) -> datetime | None:
    """Normalize a datetime to UTC, attaching UTC to naive datetimes loaded from SQLite."""
    if dt is None:
        return None
    if dt.tzinfo is None or dt.utcoffset() is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def format_utc_iso(dt: datetime) -> str:
    """Format a datetime as an ISO 8601 UTC string ending with 'Z'."""
    utc_dt = ensure_utc(dt)
    return utc_dt.isoformat().replace("+00:00", "Z")


def _validate_utc_datetime(value: datetime) -> datetime:
    """Ensure parsed or ORM-loaded datetimes carry UTC timezone info."""
    return ensure_utc(value)


UTCDatetime = Annotated[
    datetime,
    AfterValidator(_validate_utc_datetime),
    PlainSerializer(format_utc_iso, return_type=str, when_used="json"),
    WithJsonSchema({"type": "string", "format": "date-time"}),
]


class UTCBaseModel(BaseModel):
    """Base Pydantic schema configured for ORM attribute loading."""

    model_config = ConfigDict(from_attributes=True)


def get_elder_today_window_utc(
    tz_name: str, now_utc: datetime | None = None
) -> Tuple[date, datetime, datetime]:
    """Return `(local_today, day_start_utc, day_end_utc)` in the elder's IANA timezone."""
    tz = ZoneInfo(tz_name)
    reference = ensure_utc(now_utc) if now_utc is not None else utcnow()
    local_today = reference.astimezone(tz).date()
    day_start_utc = datetime.combine(local_today, time.min, tzinfo=tz).astimezone(
        timezone.utc
    )
    day_end_utc = datetime.combine(
        local_today + timedelta(days=1), time.min, tzinfo=tz
    ).astimezone(timezone.utc)
    return local_today, day_start_utc, day_end_utc


def combine_local_slot_to_utc(local_day: date, hh_mm: str, tz_name: str) -> datetime:
    """Combine a local calendar date and HH:MM schedule string in `tz_name` into UTC."""
    hour_str, minute_str = hh_mm.split(":", 1)
    tz = ZoneInfo(tz_name)
    local_dt = datetime.combine(
        local_day, time(hour=int(hour_str), minute=int(minute_str)), tzinfo=tz
    )
    return local_dt.astimezone(timezone.utc)
