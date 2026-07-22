from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from config import settings
from db.session import get_db
from db.models import Campaign, CallTask, Lead, LeadStatus, TaskStatus, Priority, CampaignStatus, CallAttempt, CallResult, Script
from schemas.call_task import CallTaskOut, CallTaskReschedule, AddToQueueRequest
from services.queue_service import enqueue_call_task, enqueue_campaign_tasks, compute_next_scheduled_at
from services.lead_service import default_objective
from services.stop_list_service import is_in_stop_list
from services.declarer_service import get_declarer
from services.csv_import_service import parse_companies_csv, build_info_text, build_info_vars
from utils.phone import normalize_phone, is_valid_phone
from utils.datetime import utcnow, ui_datetime_to_utc_or_raise

router = APIRouter()


def get_or_create_quick_campaign(db: Session) -> Campaign:
    campaign = db.query(Campaign).filter(Campaign.name == "Быстрая очередь").first()
    if campaign:
        return _reactivate_if_needed(db, campaign)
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



def _reactivate_if_needed(db: Session, campaign: Campaign) -> Campaign:
    if campaign.status != CampaignStatus.active.value or campaign.archived_at is not None:
        campaign.status = CampaignStatus.active.value
        campaign.finished_at = None
        campaign.paused_at = None
        # Новый звонок в архивный блок компании возвращает его из архива.
        campaign.archived_at = None
        db.add(campaign)
        db.commit()
        db.refresh(campaign)
    return campaign


def get_or_create_company_campaign(db: Session, company_name: str, declarer_id=None) -> Campaign:
    """Personal call group (block) of one company.

    All numbers and call history of the company live inside this group, so the
    quick queue stays for ad-hoc numbers only. The group is found by the
    declarers marker in the description (stable id) or by exact name.
    """
    marker = f"[declarers:{declarer_id}]" if declarer_id else None
    campaign = None
    if marker:
        campaign = db.query(Campaign).filter(Campaign.description.ilike(f"%{marker}%")).first()
    if not campaign:
        campaign = db.query(Campaign).filter(Campaign.name == company_name).first()
    if campaign:
        return _reactivate_if_needed(db, campaign)

    description = "Группа обзвона компании. Создана автоматически при добавлении в очередь."
    if marker:
        description += f" {marker}"
    campaign = Campaign(
        name=company_name,
        description=description,
        status=CampaignStatus.active.value,
        max_attempts=settings.DEFAULT_MAX_ATTEMPTS,
        calls_per_hour=settings.DEFAULT_CALLS_PER_HOUR,
        max_concurrent_calls=settings.DEFAULT_MAX_CONCURRENT_CALLS,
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
    - `campaign` — звонок по выбранной компании из declarers; звонок попадает в персональную группу обзвона компании.

    Если указан `declarer_id`, CRM подтягивает название, регион, ИНН/ОГРН и привязывает компанию к лиду.
    """
    phone = normalize_phone(data.phone)
    if not is_valid_phone(phone):
        raise HTTPException(400, "Некорректный номер телефона")
    if is_in_stop_list(db, phone):
        raise HTTPException(400, "Номер находится в стоп-листе")
    if data.script_id and not db.query(Script).filter(Script.id == data.script_id).first():
        raise HTTPException(404, "Скрипт не найден")

    company_fields = enrich_from_declarer(data)

    if data.campaign_id:
        # Явно выбранная группа обзвона имеет приоритет в любом режиме.
        campaign = db.query(Campaign).filter(Campaign.id == data.campaign_id).first()
        if not campaign:
            raise HTTPException(404, "Группа обзвона не найдена")
        if campaign.status in [CampaignStatus.cancelled.value, CampaignStatus.finished.value]:
            raise HTTPException(400, "Группа обзвона завершена или отменена. Выберите активную группу или быструю очередь.")
        if campaign.archived_at is not None:
            campaign.archived_at = None
        scheduled_at = normalize_requested_schedule(db, campaign, data.scheduled_at)
    elif data.mode == "campaign" and company_fields["company_name"]:
        # Выбрана компания: звонок уходит в её персональный блок (все номера
        # и история компании хранятся вместе), а не в общую быструю очередь.
        campaign = get_or_create_company_campaign(db, company_fields["company_name"], declarer_id=data.declarer_id)
        scheduled_at = normalize_requested_schedule(db, campaign, data.scheduled_at)
    else:
        # Быстрый звонок без компании — системная "Быстрая очередь".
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
        script_id=data.script_id,
        info=(data.info.strip() if data.info and data.info.strip() else None),
        info_vars=(data.info_vars or None),
        priority=data.priority or lead.priority or Priority.normal.value,
        scheduled_at=scheduled_at,
        status=TaskStatus.scheduled.value,
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    if campaign.status == "active":
        enqueue_call_task(db, task)
    db.refresh(task)

    return {
        "ok": True,
        "task_id": task.id,
        "lead_id": lead.id,
        "campaign_id": campaign.id,
        "status": task.status,
        "task": CallTaskOut.model_validate(task).model_dump(mode="json"),
        "lead": {
            "id": lead.id,
            "company_name": lead.company_name,
            "contact_name": lead.contact_name,
            "phone": lead.phone,
            "region": lead.region,
            "equipment_interest": lead.equipment_interest,
            "status": lead.status,
            "priority": lead.priority,
        },
        "campaign": {"id": campaign.id, "name": campaign.name, "status": campaign.status},
    }


@router.post("/import-csv", summary="Импорт CSV со списком компаний в очередь")
def import_csv(
    file: UploadFile = File(...),
    campaign_id: int | None = Form(None),
    new_campaign_name: str | None = Form(None),
    script_id: int | None = Form(None),
    priority: str = Form("normal"),
    objective: str | None = Form(None),
    start_at: str | None = Form(None),
    interval_minutes: int = Form(2),
    phone_mode: str = Form("first"),
    start_now: bool = Form(False),
    db: Session = Depends(get_db),
):
    """Загружает CSV и сразу создаёт очередь звонков.

    Колонки распознаются автоматически (телефон, компания, ИНН, регион, адрес…),
    остальные попадают в промпт и в данные для звонилки. Номера из стоп-листа,
    дубли и строки без телефона пропускаются.
    """
    parsed = parse_companies_csv(file.file.read())
    records = parsed["records"]
    if not records:
        raise HTTPException(400, "В файле нет строк с данными")
    if not parsed["mapping"].get("phone"):
        raise HTTPException(400, "В файле не найдена колонка с телефоном (Телефон/Телефоны/Phone)")

    # Куда складываем: существующая группа или новая.
    if campaign_id:
        campaign = db.query(Campaign).filter(Campaign.id == campaign_id).first()
        if not campaign:
            raise HTTPException(404, "Группа обзвона не найдена")
        campaign.archived_at = None
    else:
        name = (new_campaign_name or "").strip() or f"Импорт {file.filename or 'CSV'}"
        campaign = Campaign(
            name=name[:255],
            description=f"Создана импортом CSV ({len(records)} строк).",
            status=CampaignStatus.active.value if start_now else CampaignStatus.draft.value,
            max_attempts=settings.DEFAULT_MAX_ATTEMPTS,
            calls_per_hour=settings.DEFAULT_CALLS_PER_HOUR,
            max_concurrent_calls=settings.DEFAULT_MAX_CONCURRENT_CALLS,
            timezone=settings.DEFAULT_TIMEZONE,
        )
        if script_id:
            campaign.script_id = script_id
        db.add(campaign)
        db.commit()
        db.refresh(campaign)

    # Старт расписания: из формы (локальное время) или через 5 минут.
    tz_name = campaign.timezone or settings.DEFAULT_TIMEZONE
    if start_at:
        try:
            base_at = ui_datetime_to_utc_or_raise(datetime.fromisoformat(start_at), tz_name)
        except ValueError as exc:
            raise HTTPException(400, str(exc))
    else:
        base_at = utcnow() + timedelta(minutes=5)
    step = max(0, int(interval_minutes or 0))

    created = 0
    skipped = {"без телефона": 0, "стоп-лист": 0, "дубли": 0}
    seen: set[str] = set()
    index = 0

    for record in records:
        phones = record["phones"] if phone_mode == "all" else record["phones"][:1]
        if not phones:
            skipped["без телефона"] += 1
            continue
        for phone in phones:
            if phone in seen:
                skipped["дубли"] += 1
                continue
            if is_in_stop_list(db, phone):
                skipped["стоп-лист"] += 1
                continue
            if db.query(Lead).filter(Lead.campaign_id == campaign.id, Lead.phone == phone).first():
                skipped["дубли"] += 1
                continue
            seen.add(phone)

            lead = Lead(
                campaign_id=campaign.id,
                company_name=(record["company"] or None),
                contact_name=(record["contact"] or None),
                phone=phone,
                region=(record["region"] or None),
                priority=priority,
                status=LeadStatus.queued.value,
                source=f"csv:{file.filename or 'import'}" + (f" | inn:{record['inn']}" if record["inn"] else ""),
            )
            db.add(lead)
            db.flush()

            db.add(CallTask(
                campaign_id=campaign.id,
                lead_id=lead.id,
                phone=phone,
                objective=(objective or "").strip() or default_objective(lead),
                script_id=script_id,
                info=build_info_text(record),
                info_vars=build_info_vars(record) or None,
                priority=priority,
                scheduled_at=base_at + timedelta(minutes=step * index),
                status=TaskStatus.scheduled.value,
            ))
            created += 1
            index += 1

    db.commit()

    enqueued = 0
    if start_now and created:
        campaign.status = CampaignStatus.active.value
        db.commit()
        enqueued = enqueue_campaign_tasks(db, campaign.id)

    return {
        "ok": True,
        "campaign_id": campaign.id,
        "campaign_name": campaign.name,
        "rows_in_file": len(records),
        "created": created,
        "enqueued": enqueued,
        "skipped": {k: v for k, v in skipped.items() if v},
        "detected_columns": parsed["mapping"],
    }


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
            raise HTTPException(400, f"Группа обзвона не активна: {task.campaign.status}. Сначала запустите группу.")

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
