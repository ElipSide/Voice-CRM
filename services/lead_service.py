from fastapi import HTTPException
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from config import settings
from db.models import Campaign, Lead, CallTask, LeadStatus, TaskStatus
from schemas.lead import LeadCreate, LeadImportItem
from utils.phone import normalize_phone, is_valid_phone
from services.stop_list_service import is_in_stop_list
from services.queue_service import compute_next_scheduled_at
from utils.datetime import ui_datetime_to_utc_or_raise


def default_objective(lead: Lead) -> str:
    equipment = lead.equipment_interest or "оборудование"
    return f"Предложить {equipment} и выяснить интерес к покупке, бюджет, сроки и ЛПР"


def create_lead_with_task(db: Session, data: LeadCreate | LeadImportItem, campaign_id: int | None = None) -> Lead:
    final_campaign_id = campaign_id or data.campaign_id
    phone = normalize_phone(data.phone)
    status = LeadStatus.new.value
    if not is_valid_phone(phone):
        status = LeadStatus.invalid.value
    elif is_in_stop_list(db, phone):
        status = LeadStatus.do_not_call.value

    campaign = db.query(Campaign).filter(Campaign.id == final_campaign_id).first()
    tz_name = campaign.timezone if campaign and campaign.timezone else settings.DEFAULT_TIMEZONE
    if data.scheduled_at:
        try:
            scheduled_at = ui_datetime_to_utc_or_raise(data.scheduled_at, tz_name)
        except ValueError as exc:
            raise HTTPException(400, str(exc))
    else:
        scheduled_at = compute_next_scheduled_at(db, final_campaign_id)

    lead = Lead(
        campaign_id=final_campaign_id,
        company_name=data.company_name,
        contact_name=data.contact_name,
        phone=phone,
        region=data.region,
        timezone=data.timezone,
        source=data.source,
        equipment_interest=data.equipment_interest,
        priority=data.priority,
        status=status,
        next_call_at=scheduled_at,
    )
    db.add(lead)
    db.flush()

    if status == LeadStatus.new.value:
        task = CallTask(
            campaign_id=final_campaign_id,
            lead_id=lead.id,
            phone=phone,
            objective=data.objective or default_objective(lead),
            priority=data.priority,
            scheduled_at=scheduled_at,
            status=TaskStatus.scheduled.value,
        )
        db.add(task)
        lead.status = LeadStatus.queued.value
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.query(Lead).filter(Lead.campaign_id == final_campaign_id, Lead.phone == phone).first()
        if existing:
            return existing
        raise
    db.refresh(lead)
    return lead
