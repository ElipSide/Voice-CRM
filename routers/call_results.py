from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from db.session import get_db
from db.models import CallResult
from schemas.call_result import CallResultOut

router = APIRouter()


@router.get("", response_model=list[CallResultOut])
def list_results(lead_id: int | None = None, campaign_id: int | None = None, db: Session = Depends(get_db)):
    query = db.query(CallResult)
    if lead_id:
        query = query.filter(CallResult.lead_id == lead_id)
    if campaign_id:
        query = query.filter(CallResult.campaign_id == campaign_id)
    return query.order_by(CallResult.id.desc()).limit(500).all()
