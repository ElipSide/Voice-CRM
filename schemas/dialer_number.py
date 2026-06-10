from datetime import datetime
from pydantic import BaseModel, Field


class DialerNumberCreate(BaseModel):
    phone: str
    provider: str | None = None
    status: str = "active"
    health_score: int = Field(default=100, ge=0, le=100)


class DialerNumberUpdate(BaseModel):
    provider: str | None = None
    status: str | None = None
    calls_today: int | None = None
    calls_per_hour: int | None = None
    health_score: int | None = Field(default=None, ge=0, le=100)
    cooldown_until: datetime | None = None


class DialerNumberOut(BaseModel):
    id: int
    phone: str
    provider: str | None
    status: str
    calls_today: int
    calls_per_hour: int
    cooldown_until: datetime | None
    health_score: int
    created_at: datetime

    model_config = {"from_attributes": True}
