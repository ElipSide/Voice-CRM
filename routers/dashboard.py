from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from db.session import get_db
from services.stats_service import dashboard_stats

router = APIRouter()


@router.get("/stats")
def stats(db: Session = Depends(get_db)):
    return dashboard_stats(db)
