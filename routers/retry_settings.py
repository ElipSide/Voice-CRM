from fastapi import APIRouter
from pydantic import BaseModel, Field
from services.retry_settings_service import get_retry_settings, save_retry_settings

router = APIRouter()


class RetryRuleIn(BaseModel):
    enabled: bool = True
    retry_after_minutes: int = Field(ge=1, le=60 * 24 * 30)


class RetrySettingsIn(BaseModel):
    max_attempts: int = Field(default=5, ge=1, le=20)
    rules: dict[str, RetryRuleIn]


@router.get("")
def read_retry_settings():
    return get_retry_settings()


@router.put("")
def update_retry_settings(data: RetrySettingsIn):
    return save_retry_settings(data.model_dump())
