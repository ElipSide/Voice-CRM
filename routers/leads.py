from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from db.session import get_db
from db.models import Lead
from schemas.lead import LeadCreate, LeadImportRequest, LeadOut
from services.lead_service import create_lead_with_task

router = APIRouter()


@router.post("", response_model=LeadOut)
def create_lead(data: LeadCreate, db: Session = Depends(get_db)):
    return create_lead_with_task(db, data)


@router.post("/import")
def import_leads(data: LeadImportRequest, db: Session = Depends(get_db)):
    created = []
    for item in data.leads:
        lead = create_lead_with_task(db, item, campaign_id=data.campaign_id)
        created.append(lead.id)
    return {"ok": True, "created_or_existing": len(created), "lead_ids": created}


@router.get("", response_model=list[LeadOut])
def list_leads(campaign_id: int | None = None, status: str | None = None, db: Session = Depends(get_db)):
    query = db.query(Lead)
    if campaign_id:
        query = query.filter(Lead.campaign_id == campaign_id)
    if status:
        query = query.filter(Lead.status == status)
    return query.order_by(Lead.id.desc()).limit(500).all()


@router.get("/{lead_id}", response_model=LeadOut)
def get_lead(lead_id: int, db: Session = Depends(get_db)):
    lead = db.query(Lead).filter(Lead.id == lead_id).first()
    if not lead:
        raise HTTPException(404, "Lead not found")
    return lead
