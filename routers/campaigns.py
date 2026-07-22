from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from db.session import get_db
from db.models import Campaign, CampaignStatus, Lead, LeadStatus
from schemas.campaign import CampaignCreate, CampaignOut, CampaignUpdate
from services.queue_service import enqueue_campaign_tasks
from services.declarer_service import get_declarer
from utils.phone import normalize_phone, is_valid_phone

router = APIRouter()


@router.post("", response_model=CampaignOut)
def create_campaign(data: CampaignCreate, db: Session = Depends(get_db)):
    payload = data.model_dump(exclude_none=True)
    declarer_id = payload.pop("declarer_id", None)
    campaign = Campaign(**payload)

    # Привязка к компании из базы declarers: имя группы = название компании,
    # в описании — стабильная метка [declarers:ID], чтобы будущие звонки по этой
    # компании попадали в эту же группу.
    declarer = get_declarer(declarer_id) if declarer_id else None
    if declarer:
        if not campaign.name:
            campaign.name = declarer.get("name") or f"Компания #{declarer_id}"
        marker = f"[declarers:{declarer_id}]"
        base_desc = campaign.description or "Группа обзвона компании."
        if marker not in base_desc:
            campaign.description = f"{base_desc} {marker}".strip()

    db.add(campaign)
    db.commit()
    db.refresh(campaign)

    # Сразу привязываем компанию как лид в группе (если у неё есть телефон).
    if declarer:
        phone = normalize_phone(declarer.get("phone") or "")
        if phone and is_valid_phone(phone):
            exists = db.query(Lead).filter(Lead.campaign_id == campaign.id, Lead.phone == phone).first()
            if not exists:
                db.add(Lead(
                    campaign_id=campaign.id,
                    company_name=declarer.get("name"),
                    phone=phone,
                    region=declarer.get("region"),
                    status=LeadStatus.new.value,
                    source=f"declarers:{declarer_id} | inn:{declarer.get('inn') or ''}",
                ))
                db.commit()

    return campaign


@router.get("", response_model=list[CampaignOut])
def list_campaigns(archived: bool = False, db: Session = Depends(get_db)):
    """Список групп обзвона. По умолчанию — без архивных; ?archived=true — только архив."""
    query = db.query(Campaign)
    query = query.filter(Campaign.archived_at.isnot(None)) if archived else query.filter(Campaign.archived_at.is_(None))
    return query.order_by(Campaign.id.desc()).all()


@router.get("/{campaign_id}", response_model=CampaignOut)
def get_campaign(campaign_id: int, db: Session = Depends(get_db)):
    campaign = db.query(Campaign).filter(Campaign.id == campaign_id).first()
    if not campaign:
        raise HTTPException(404, "Campaign not found")
    return campaign


@router.patch("/{campaign_id}", response_model=CampaignOut)
def update_campaign(campaign_id: int, data: CampaignUpdate, db: Session = Depends(get_db)):
    campaign = db.query(Campaign).filter(Campaign.id == campaign_id).first()
    if not campaign:
        raise HTTPException(404, "Campaign not found")
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(campaign, key, value)
    db.commit()
    db.refresh(campaign)
    return campaign


@router.post("/{campaign_id}/archive")
def archive_campaign(campaign_id: int, db: Session = Depends(get_db)):
    """Перенести группу обзвона в архив.

    Группа скрывается из списков и перестаёт звонить, но лиды, задачи и вся
    история звонков сохраняются. Обратимо через /unarchive.
    """
    campaign = db.query(Campaign).filter(Campaign.id == campaign_id).first()
    if not campaign:
        raise HTTPException(404, "Campaign not found")
    if campaign.name == "Быстрая очередь":
        raise HTTPException(400, "Системную «Быструю очередь» архивировать нельзя")
    campaign.archived_at = datetime.utcnow()
    if campaign.status == CampaignStatus.active.value:
        campaign.status = CampaignStatus.paused.value
        campaign.paused_at = datetime.utcnow()
    db.commit()
    return {"ok": True, "archived_campaign_id": campaign_id}


@router.post("/{campaign_id}/unarchive")
def unarchive_campaign(campaign_id: int, db: Session = Depends(get_db)):
    """Вернуть группу обзвона из архива (звонки не запускаются до явного старта)."""
    campaign = db.query(Campaign).filter(Campaign.id == campaign_id).first()
    if not campaign:
        raise HTTPException(404, "Campaign not found")
    campaign.archived_at = None
    db.commit()
    return {"ok": True, "campaign_id": campaign_id}


@router.post("/{campaign_id}/start")
def start_campaign(campaign_id: int, db: Session = Depends(get_db)):
    campaign = db.query(Campaign).filter(Campaign.id == campaign_id).first()
    if not campaign:
        raise HTTPException(404, "Campaign not found")
    campaign.status = CampaignStatus.active.value
    campaign.started_at = datetime.utcnow()
    db.commit()
    enqueued = enqueue_campaign_tasks(db, campaign_id)
    return {"ok": True, "campaign_id": campaign_id, "enqueued": enqueued}


@router.post("/{campaign_id}/pause")
def pause_campaign(campaign_id: int, db: Session = Depends(get_db)):
    campaign = db.query(Campaign).filter(Campaign.id == campaign_id).first()
    if not campaign:
        raise HTTPException(404, "Campaign not found")
    campaign.status = CampaignStatus.paused.value
    campaign.paused_at = datetime.utcnow()
    db.commit()
    return {"ok": True}


@router.post("/{campaign_id}/resume")
def resume_campaign(campaign_id: int, db: Session = Depends(get_db)):
    campaign = db.query(Campaign).filter(Campaign.id == campaign_id).first()
    if not campaign:
        raise HTTPException(404, "Campaign not found")
    campaign.status = CampaignStatus.active.value
    db.commit()
    enqueued = enqueue_campaign_tasks(db, campaign_id)
    return {"ok": True, "enqueued": enqueued}


@router.post("/{campaign_id}/stop")
def stop_campaign(campaign_id: int, db: Session = Depends(get_db)):
    campaign = db.query(Campaign).filter(Campaign.id == campaign_id).first()
    if not campaign:
        raise HTTPException(404, "Campaign not found")
    campaign.status = CampaignStatus.cancelled.value
    campaign.finished_at = datetime.utcnow()
    db.commit()
    return {"ok": True}
