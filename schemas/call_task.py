from datetime import datetime
from pydantic import BaseModel, Field


class CallTaskCreate(BaseModel):
    campaign_id: int
    lead_id: int
    phone: str
    objective: str
    info: str | None = None
    priority: str = "normal"
    scheduled_at: datetime | None = None


class AddToQueueRequest(BaseModel):
    """Create a lead + call task directly from the Queue page.

    mode=simple: only phone is required; CRM creates/uses a service campaign "Быстрая очередь".
    mode=campaign: campaign_id is required; optional company/contact fields enrich the lead card.
    """
    mode: str = Field(default="simple", pattern="^(simple|campaign)$")
    campaign_id: int | None = None
    phone: str
    declarer_id: int | None = None
    company_name: str | None = None
    company_inn: str | None = None
    company_ogrn: str | None = None
    company_address: str | None = None
    contact_name: str | None = None
    region: str | None = None
    equipment_interest: str | None = None
    objective: str | None = None
    info: str | None = None
    priority: str = "normal"
    scheduled_at: datetime | None = None


class CallTaskReschedule(BaseModel):
    scheduled_at: datetime


class CallTaskOut(BaseModel):
    id: int
    campaign_id: int
    lead_id: int
    phone: str
    objective: str
    info: str | None = None
    status: str
    priority: str
    scheduled_at: datetime | None
    queued_at: datetime | None
    dispatched_at: datetime | None
    dialer_call_id: str | None
    attempt_count: int
    error_message: str | None
    created_at: datetime

    model_config = {"from_attributes": True}
