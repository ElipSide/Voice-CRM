from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from config import settings


def safe_zone(tz_name: str | None = None) -> ZoneInfo:
    for name in [tz_name, settings.DEFAULT_TIMEZONE, "UTC"]:
        if not name:
            continue
        try:
            return ZoneInfo(name)
        except Exception:
            continue
    return ZoneInfo("UTC")


def utcnow() -> datetime:
    """Current UTC as naive datetime for DB storage."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def now_local(tz_name: str | None = None) -> datetime:
    """Current local time in selected timezone as naive datetime for datetime-local inputs."""
    return datetime.now(safe_zone(tz_name)).replace(tzinfo=None)


def utc_naive_to_local(value: datetime | None, tz_name: str | None = None) -> datetime | None:
    """Convert DB naive UTC datetime to naive local datetime for UI."""
    if not value:
        return None
    aware = value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)
    return aware.astimezone(safe_zone(tz_name)).replace(tzinfo=None)


def local_naive_to_utc_naive(value: datetime | None, tz_name: str | None = None) -> datetime | None:
    """Convert datetime-local value from selected timezone to naive UTC for DB."""
    if not value:
        return None
    if value.tzinfo is not None:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    local_aware = value.replace(tzinfo=safe_zone(tz_name))
    return local_aware.astimezone(timezone.utc).replace(tzinfo=None)


def parse_iso_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except Exception:
        return None


def add_minutes(minutes: int) -> datetime:
    return utcnow() + timedelta(minutes=minutes)


def now_in_timezone(tz_name: str):
    return now_local(tz_name)


def datetime_local_value_from_utc(value: datetime | None, tz_name: str | None = None) -> str:
    local_value = utc_naive_to_local(value, tz_name)
    if not local_value:
        return ""
    return local_value.strftime("%Y-%m-%dT%H:%M")


def min_datetime_local(tz_name: str | None = None) -> str:
    value = now_local(tz_name).replace(second=0, microsecond=0)
    return value.strftime("%Y-%m-%dT%H:%M")


def is_utc_datetime_in_past(value: datetime | None) -> bool:
    if not value:
        return False
    return value < utcnow().replace(second=0, microsecond=0)


def ui_datetime_to_utc_or_raise(value: datetime | None, tz_name: str | None = None) -> datetime | None:
    converted = local_naive_to_utc_naive(value, tz_name)
    if converted and is_utc_datetime_in_past(converted):
        raise ValueError(f"Нельзя указать прошедшее время. Часовой пояс формы: {tz_name or settings.DEFAULT_TIMEZONE}")
    return converted
