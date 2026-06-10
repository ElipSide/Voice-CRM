from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from db.session import get_db
from db.models import Script
from schemas.script import ScriptCreate, ScriptOut

router = APIRouter()


@router.post("", response_model=ScriptOut)
def create_script(data: ScriptCreate, db: Session = Depends(get_db)):
    script = Script(**data.model_dump())
    db.add(script)
    db.commit()
    db.refresh(script)
    return script


@router.get("", response_model=list[ScriptOut])
def list_scripts(db: Session = Depends(get_db)):
    return db.query(Script).order_by(Script.id.desc()).all()


@router.get("/{script_id}", response_model=ScriptOut)
def get_script(script_id: int, db: Session = Depends(get_db)):
    script = db.query(Script).filter(Script.id == script_id).first()
    if not script:
        raise HTTPException(404, "Script not found")
    return script
