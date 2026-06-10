from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from db.session import get_db
from db.models import DialerNumber
from schemas.dialer_number import DialerNumberCreate, DialerNumberOut, DialerNumberUpdate
from utils.phone import normalize_phone

router = APIRouter()


@router.post("", response_model=DialerNumberOut)
def create_number(data: DialerNumberCreate, db: Session = Depends(get_db)):
    number = DialerNumber(
        phone=normalize_phone(data.phone),
        provider=data.provider,
        status=data.status,
        health_score=data.health_score,
    )
    db.add(number)
    db.commit()
    db.refresh(number)
    return number


@router.get("", response_model=list[DialerNumberOut])
def list_numbers(db: Session = Depends(get_db)):
    return db.query(DialerNumber).order_by(DialerNumber.id.desc()).all()


@router.patch("/{number_id}", response_model=DialerNumberOut)
def update_number(number_id: int, data: DialerNumberUpdate, db: Session = Depends(get_db)):
    number = db.query(DialerNumber).filter(DialerNumber.id == number_id).first()
    if not number:
        raise HTTPException(404, "Dialer number not found")
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(number, key, value)
    db.commit()
    db.refresh(number)
    return number


@router.delete("/{number_id}")
def delete_number(number_id: int, db: Session = Depends(get_db)):
    number = db.query(DialerNumber).filter(DialerNumber.id == number_id).first()
    if not number:
        raise HTTPException(404, "Dialer number not found")
    db.delete(number)
    db.commit()
    return {"ok": True}
