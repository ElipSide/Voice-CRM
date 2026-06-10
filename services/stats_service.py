from datetime import datetime, timedelta
from sqlalchemy.orm import Session
from sqlalchemy import func
from db.models import Campaign, Lead, CallTask, CallAttempt, CallResult, TaskStatus, AttemptStatus, LeadStatus


def dashboard_stats(db: Session) -> dict:
    today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    calls_today = db.query(func.count(CallAttempt.id)).filter(CallAttempt.created_at >= today_start).scalar() or 0
    answered_today = db.query(func.count(CallAttempt.id)).filter(
        CallAttempt.created_at >= today_start,
        CallAttempt.status == AttemptStatus.answered.value,
    ).scalar() or 0
    qualified = db.query(func.count(CallResult.id)).filter(CallResult.created_at >= today_start).scalar() or 0
    queue_count = db.query(func.count(CallTask.id)).filter(CallTask.status.in_([
        TaskStatus.created.value,
        TaskStatus.scheduled.value,
        TaskStatus.queued.value,
        TaskStatus.retry_scheduled.value,
    ])).scalar() or 0
    hot = db.query(func.count(Lead.id)).filter(Lead.status == LeadStatus.hot.value).scalar() or 0
    active_campaigns = db.query(func.count(Campaign.id)).filter(Campaign.status == "active").scalar() or 0
    dial_rate = round((answered_today / calls_today) * 100, 1) if calls_today else 0
    return {
        "calls_today": calls_today,
        "answered_today": answered_today,
        "dial_rate": dial_rate,
        "qualified_today": qualified,
        "queue_count": queue_count,
        "hot_leads": hot,
        "active_campaigns": active_campaigns,
    }
