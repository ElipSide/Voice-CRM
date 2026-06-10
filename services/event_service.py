from sqlalchemy.orm import Session
from db.models import CampaignEvent


def add_event(
    db: Session,
    event_type: str,
    message: str | None = None,
    campaign_id: int | None = None,
    lead_id: int | None = None,
    task_id: int | None = None,
    payload: dict | None = None,
) -> CampaignEvent:
    event = CampaignEvent(
        campaign_id=campaign_id,
        lead_id=lead_id,
        task_id=task_id,
        event_type=event_type,
        message=message,
        payload_json=payload,
    )
    db.add(event)
    return event
