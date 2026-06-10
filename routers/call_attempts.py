from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from db.session import get_db
from db.models import CallAttempt
from schemas.call_attempt import CallAttemptOut

router = APIRouter()


@router.get("", response_model=list[CallAttemptOut])
def list_attempts(lead_id: int | None = None, task_id: int | None = None, db: Session = Depends(get_db)):
    query = db.query(CallAttempt)
    if lead_id:
        query = query.filter(CallAttempt.lead_id == lead_id)
    if task_id:
        query = query.filter(CallAttempt.task_id == task_id)
    return query.order_by(CallAttempt.id.desc()).limit(500).all()
