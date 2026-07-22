from datetime import datetime, time
from pydantic import BaseModel, Field


class CampaignCreate(BaseModel):
    name: str
    description: str | None = None
    script_id: int | None = None
    declarer_id: int | None = None
    max_attempts: int = Field(default=5, ge=1, le=20)
    calls_per_hour: int = Field(default=60, ge=1, le=10000)
    max_concurrent_calls: int = Field(default=3, ge=1, le=1000)
    start_time: time | None = None
    end_time: time | None = None
    timezone: str = "Europe/Moscow"


class CampaignUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    script_id: int | None = None
    max_attempts: int | None = None
    calls_per_hour: int | None = None
    max_concurrent_calls: int | None = None
    status: str | None = None
    start_time: time | None = None
    end_time: time | None = None
    timezone: str | None = None


class CampaignOut(BaseModel):
    id: int
    name: str
    description: str | None
    status: str
    max_attempts: int
    calls_per_hour: int
    max_concurrent_calls: int
    timezone: str
    start_time: time | None = None
    end_time: time | None = None
    script_id: int | None = None
    created_at: datetime

    model_config = {"from_attributes": True}
