from datetime import datetime, timedelta
from sqlalchemy.orm import Session
from db.models import CallTask, TaskStatus, CampaignStatus, LeadStatus
from tasks.call_tasks import start_call_task
from utils.datetime import utcnow


def compute_next_scheduled_at(db: Session, campaign_id: int | None = None, step_minutes: int = 5) -> datetime:
    """Return next suggested slot: 5 minutes after the latest scheduled call.

    If the last scheduled call is in the past, start from current time.
    If campaign_id is provided, the slot is calculated inside that campaign.
    """
    query = db.query(CallTask)
    if campaign_id:
        query = query.filter(CallTask.campaign_id == campaign_id)
    latest_task = query.order_by(CallTask.scheduled_at.desc().nullslast(), CallTask.id.desc()).first()
    now = utcnow()
    base = now
    if latest_task and latest_task.scheduled_at:
        base = latest_task.scheduled_at if latest_task.scheduled_at > now else now
    dt = (base + timedelta(minutes=step_minutes)).replace(second=0, microsecond=0)
    return dt


def enqueue_call_task(db: Session, task: CallTask) -> None:
    eta = task.scheduled_at if task.scheduled_at and task.scheduled_at > utcnow() else None
    task.status = TaskStatus.queued.value
    task.queued_at = utcnow()
    db.add(task)
    db.commit()
    if eta:
        start_call_task.apply_async(args=[task.id], eta=eta, queue="calls")
    else:
        start_call_task.apply_async(args=[task.id], queue="calls")


def enqueue_campaign_tasks(db: Session, campaign_id: int) -> int:
    tasks = (
        db.query(CallTask)
        .filter(CallTask.campaign_id == campaign_id)
        .filter(CallTask.status.in_([TaskStatus.created.value, TaskStatus.scheduled.value, TaskStatus.retry_scheduled.value]))
        .order_by(CallTask.priority.desc(), CallTask.scheduled_at.asc().nullsfirst())
        .all()
    )
    count = 0
    for task in tasks:
        if task.lead.status in [LeadStatus.do_not_call.value, LeadStatus.dead.value]:
            continue
        enqueue_call_task(db, task)
        count += 1
    return count
