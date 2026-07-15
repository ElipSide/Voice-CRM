from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from config import settings
from db.session import get_db
from db.models import Campaign, CallTask, Lead, LeadStatus, TaskStatus, Priority, CampaignStatus, CallAttempt, CallResult
from schemas.call_task import CallTaskOut, CallTaskReschedule, AddToQueueRequest
from services.queue_service import enqueue_call_task, compute_next_scheduled_at
from services.lead_service import default_objective
from services.stop_list_service import is_in_stop_list
from services.declarer_service import get_declarer
from utils.phone import normalize_phone, is_valid_phone
from utils.datetime import utcnow, ui_datetime_to_utc_or_raise

router = APIRouter()


def get_or_create_quick_campaign(db: Session) -> Campaign:
    campaign = db.query(Campaign).filter(Campaign.name == "Быстрая очередь").first()
    if campaign:
        if campaign.status != CampaignStatus.active.value:
            campaign.status = CampaignStatus.active.value
            campaign.finished_at = None
            campaign.paused_at = None
            db.add(campaign)
            db.commit()
            db.refresh(campaign)
        return campaign
    campaign = Campaign(
        name="Быстрая очередь",
        description="Системный список одиночных номеров. После успешного запуска звонка номер удаляется из очереди.",
        status=CampaignStatus.active.value,
        max_attempts=1,
        calls_per_hour=60,
        max_concurrent_calls=1,
        timezone=settings.DEFAULT_TIMEZONE,
    )
    db.add(campaign)
    db.commit()
    db.refresh(campaign)
    return campaign



def enrich_from_declarer(data: AddToQueueRequest) -> dict:
    """Use external declarers table as source of company fields when declarer_id is selected."""
    result = {
        "company_name": data.company_name,
        "region": data.region,
        "source": "queue_modal",
    }
    if not data.declarer_id:
        return result

    item = get_declarer(data.declarer_id)
    if not item:
        result["source"] = f"declarers:{data.declarer_id}"
        return result

    result["company_name"] = data.company_name or item.get("name")
    result["region"] = data.region or item.get("address")
    parts = [f"declarers:{item.get('id')}"]
    if item.get("inn"):
        parts.append(f"inn:{item.get('inn')}")
    if item.get("ogrn"):
        parts.append(f"ogrn:{item.get('ogrn')}")
    result["source"] = " | ".join(parts)
    return result


def normalize_requested_schedule(db: Session, campaign: Campaign, requested_at):
    tz_name = campaign.timezone or settings.DEFAULT_TIMEZONE
    if requested_at:
        try:
            return ui_datetime_to_utc_or_raise(requested_at, tz_name)
        except ValueError as exc:
            raise HTTPException(400, str(exc))
    return compute_next_scheduled_at(db, campaign.id)


@router.get("", response_model=list[CallTaskOut])
def list_tasks(campaign_id: int | None = None, status: str | None = None, db: Session = Depends(get_db)):
    query = db.query(CallTask)
    if campaign_id:
        query = query.filter(CallTask.campaign_id == campaign_id)
    if status:
        query = query.filter(CallTask.status == status)
    return query.order_by(CallTask.scheduled_at.asc().nullsfirst(), CallTask.id.desc()).limit(500).all()


@router.post("/add-to-queue", summary="Добавить задачу звонка в очередь")
def add_to_queue(data: AddToQueueRequest, db: Session = Depends(get_db)):
    """Создаёт задачу звонка в CRM.

    Режимы:
    - `simple` — быстрый звонок по номеру через системную "Быструю очередь";
    - `campaign` — звонок по выбранной компании из declarers, также без обязательного выбора кампании.

    Если указан `declarer_id`, CRM подтягивает название, регион, ИНН/ОГРН и привязывает компанию к лиду.
    """
    phone = normalize_phone(data.phone)
    if not is_valid_phone(phone):
        raise HTTPException(400, "Некорректный номер телефона")
    if is_in_stop_list(db, phone):
        raise HTTPException(400, "Номер находится в стоп-листе")

    company_fields = enrich_from_declarer(data)

    if data.mode == "campaign" and data.campaign_id:
        campaign = db.query(Campaign).filter(Campaign.id == data.campaign_id).first()
        if not campaign:
            raise HTTPException(404, "Кампания не найдена")
        if campaign.status in [CampaignStatus.cancelled.value, CampaignStatus.finished.value]:
            raise HTTPException(400, "Кампания завершена или отменена. Выберите активную кампанию или режим 'Быстрый звонок'.")
        scheduled_at = normalize_requested_schedule(db, campaign, data.scheduled_at)
    else:
        # Режимы "Быстрый звонок" и "Компании" больше не требуют выбора кампании.
        # Оба используют системную "Быструю очередь".
        campaign = get_or_create_quick_campaign(db)
        scheduled_at = normalize_requested_schedule(db, campaign, data.scheduled_at)

    lead = db.query(Lead).filter(Lead.campaign_id == campaign.id, Lead.phone == phone).first()
    if not lead:
        lead = Lead(
            campaign_id=campaign.id,
            company_name=company_fields["company_name"],
            contact_name=data.contact_name,
            phone=phone,
            region=company_fields["region"],
            equipment_interest=data.equipment_interest,
            priority=data.priority or Priority.normal.value,
            status=LeadStatus.queued.value,
            next_call_at=scheduled_at,
            source=company_fields["source"],
        )
        db.add(lead)
        try:
            db.flush()
        except IntegrityError:
            db.rollback()
            lead = db.query(Lead).filter(Lead.campaign_id == campaign.id, Lead.phone == phone).first()
            if not lead:
                raise
    else:
        if company_fields["company_name"]:
            lead.company_name = company_fields["company_name"]
        if data.contact_name:
            lead.contact_name = data.contact_name
        if company_fields["region"]:
            lead.region = company_fields["region"]
        if data.equipment_interest:
            lead.equipment_interest = data.equipment_interest
        if data.declarer_id:
            lead.source = company_fields["source"]
        lead.status = LeadStatus.queued.value
        lead.next_call_at = scheduled_at

    task = CallTask(
        campaign_id=campaign.id,
        lead_id=lead.id,
        phone=phone,
        objective=data.objective or default_objective(lead),
        info=(data.info.strip() if data.info and data.info.strip() else None),
        priority=data.priority or lead.priority or Priority.normal.value,
        scheduled_at=scheduled_at,
        status=TaskStatus.scheduled.value,
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    if campaign.status == "active":
        enqueue_call_task(db, task)

    return {"ok": True, "task_id": task.id, "lead_id": lead.id, "campaign_id": campaign.id, "status": task.status}


@router.post("/{task_id}/run-now", summary="Запустить задачу звонка сейчас")
def run_now(task_id: int, db: Session = Depends(get_db)):
    task = db.query(CallTask).filter(CallTask.id == task_id).first()
    if not task:
        raise HTTPException(404, "Task not found")
    if task.campaign.status != CampaignStatus.active.value:
        if task.campaign.name == "Быстрая очередь":
            task.campaign.status = CampaignStatus.active.value
            task.campaign.finished_at = None
            task.campaign.paused_at = None
            db.add(task.campaign)
            db.commit()
        else:
            raise HTTPException(400, f"Кампания не активна: {task.campaign.status}. Сначала запустите кампанию.")

    task.scheduled_at = utcnow()
    enqueue_call_task(db, task)
    return {"ok": True, "task_id": task_id}


@router.post("/{task_id}/reschedule", summary="Перенести задачу звонка")
def reschedule(task_id: int, data: CallTaskReschedule, db: Session = Depends(get_db)):
    task = db.query(CallTask).filter(CallTask.id == task_id).first()
    if not task:
        raise HTTPException(404, "Task not found")
    scheduled_at = normalize_requested_schedule(db, task.campaign, data.scheduled_at)
    task.scheduled_at = scheduled_at
    task.status = TaskStatus.scheduled.value
    task.lead.next_call_at = scheduled_at
    db.commit()
    enqueue_call_task(db, task)
    return {"ok": True, "task_id": task_id, "scheduled_at": data.scheduled_at}


@router.post("/{task_id}/cancel", summary="Отменить задачу звонка")
def cancel_task(task_id: int, db: Session = Depends(get_db)):
    task = db.query(CallTask).filter(CallTask.id == task_id).first()
    if not task:
        raise HTTPException(404, "Task not found")
    task.status = TaskStatus.cancelled.value
    db.commit()
    return {"ok": True}


@router.delete("/{task_id}", summary="Удалить задачу из очереди")
def delete_task(task_id: int, db: Session = Depends(get_db)):
    task = db.query(CallTask).filter(CallTask.id == task_id).first()
    if not task:
        raise HTTPException(404, "Task not found")
    # Не удаляем историю звонков вместе с задачей очереди.
    # Диалоги и статистика должны оставаться привязанными к лиду.
    db.query(CallAttempt).filter(CallAttempt.task_id == task.id).update(
        {CallAttempt.task_id: None},
        synchronize_session=False,
    )
    db.query(CallResult).filter(CallResult.task_id == task.id).update(
        {CallResult.task_id: None},
        synchronize_session=False,
    )
    db.delete(task)
    db.commit()
    return {"ok": True, "deleted": task_id, "history_kept_on_lead": True}
