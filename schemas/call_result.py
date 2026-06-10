from datetime import datetime
from pydantic import BaseModel


class CallResultOut(BaseModel):
    id: int
    task_id: int
    attempt_id: int
    campaign_id: int
    lead_id: int
    interest_level: str | None
    equipment_type: str | None
    budget: str | None
    purchase_timeline: str | None
    decision_maker_name: str | None
    decision_maker_role: str | None
    objections_json: list | None
    next_action: str | None
    ai_summary: str | None
    qualification_score: int | None
    created_at: datetime

    model_config = {"from_attributes": True}
