from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from db.session import get_db
from db.models import StopList
from schemas.stop_list import StopListCreate, StopListOut
from services.stop_list_service import add_to_stop_list

router = APIRouter()


@router.post("", response_model=StopListOut)
def create_stop_item(data: StopListCreate, db: Session = Depends(get_db)):
    item = add_to_stop_list(db, data.phone, data.reason, data.source, data.lead_id)
    db.commit()
    db.refresh(item)
    return item


@router.get("", response_model=list[StopListOut])
def list_stop_items(db: Session = Depends(get_db)):
    return db.query(StopList).order_by(StopList.id.desc()).all()


@router.delete("/{item_id}")
def delete_stop_item(item_id: int, db: Session = Depends(get_db)):
    item = db.query(StopList).filter(StopList.id == item_id).first()
    if not item:
        raise HTTPException(404, "Stop-list item not found")
    db.delete(item)
    db.commit()
    return {"ok": True}
