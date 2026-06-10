from sqlalchemy.orm import Session
from db.models import StopList
from utils.phone import normalize_phone


def is_in_stop_list(db: Session, phone: str) -> bool:
    normalized = normalize_phone(phone)
    return db.query(StopList).filter(StopList.phone == normalized).first() is not None


def add_to_stop_list(db: Session, phone: str, reason: str | None = None, source: str | None = None, lead_id: int | None = None) -> StopList:
    normalized = normalize_phone(phone)
    existing = db.query(StopList).filter(StopList.phone == normalized).first()
    if existing:
        return existing
    item = StopList(phone=normalized, reason=reason, source=source, lead_id=lead_id)
    db.add(item)
    return item
