from datetime import datetime, timedelta

from utils.datetime import utcnow
from services.retry_settings_service import retry_minutes_for_status, get_retry_settings

NO_RETRY_STATUSES = {"answered", "do_not_call"}


def effective_max_attempts(campaign_max_attempts: int | None = None) -> int:
    settings_value = int(get_retry_settings().get("max_attempts", 5))
    if campaign_max_attempts is None:
        return settings_value
    return int(campaign_max_attempts or settings_value)


def calculate_next_retry(status: str, attempts_count: int, max_attempts: int | None) -> datetime | None:
    final_max_attempts = effective_max_attempts(max_attempts)
    if attempts_count >= final_max_attempts:
        return None
    if status in NO_RETRY_STATUSES:
        return None
    minutes = retry_minutes_for_status(status)
    if minutes is None:
        return None
    return utcnow() + timedelta(minutes=minutes)


def should_mark_dead(status: str, attempts_count: int, max_attempts: int | None) -> bool:
    return status not in NO_RETRY_STATUSES and attempts_count >= effective_max_attempts(max_attempts)
