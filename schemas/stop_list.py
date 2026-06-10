from datetime import datetime
from pydantic import BaseModel


class StopListCreate(BaseModel):
    phone: str
    reason: str | None = None
    source: str | None = "manual"
    lead_id: int | None = None


class StopListOut(BaseModel):
    id: int
    phone: str
    reason: str | None
    source: str | None
    lead_id: int | None
    created_at: datetime

    model_config = {"from_attributes": True}
