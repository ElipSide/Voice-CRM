from datetime import datetime
from pydantic import BaseModel, Field


class LeadCreate(BaseModel):
    campaign_id: int
    company_name: str | None = None
    contact_name: str | None = None
    phone: str
    region: str | None = None
    timezone: str | None = None
    source: str | None = None
    equipment_interest: str | None = None
    priority: str = "normal"
    objective: str | None = None
    scheduled_at: datetime | None = None


class LeadImportItem(BaseModel):
    company_name: str | None = None
    contact_name: str | None = None
    phone: str
    region: str | None = None
    timezone: str | None = None
    source: str | None = None
    equipment_interest: str | None = None
    priority: str = "normal"
    objective: str | None = None
    scheduled_at: datetime | None = None


class LeadImportRequest(BaseModel):
    campaign_id: int
    leads: list[LeadImportItem] = Field(default_factory=list)


class LeadOut(BaseModel):
    id: int
    campaign_id: int
    company_name: str | None
    contact_name: str | None
    phone: str
    region: str | None
    timezone: str | None
    source: str | None
    equipment_interest: str | None
    status: str
    priority: str
    attempts_count: int
    last_call_at: datetime | None
    next_call_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}
