from datetime import datetime
from pydantic import BaseModel


class CallAttemptOut(BaseModel):
    id: int
    task_id: int
    campaign_id: int
    lead_id: int
    dialer_call_id: str | None
    attempt_number: int
    status: str
    duration_sec: int | None
    started_at: datetime | None
    ended_at: datetime | None
    failure_reason: str | None
    recording_url: str | None
    transcript_text: str | None
    created_at: datetime

    model_config = {"from_attributes": True}
