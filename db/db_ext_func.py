from db.session import new_session
from db.models import CampaignEvent


def add_event(event_type: str, message: str | None = None, **payload):
    db = new_session()
    try:
        event = CampaignEvent(event_type=event_type, message=message, payload_json=payload or None)
        db.add(event)
        db.commit()
        return event.id
    finally:
        db.close()
