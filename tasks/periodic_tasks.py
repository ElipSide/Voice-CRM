from datetime import datetime, timedelta
from celery_app import celery_app
from db.session import new_session
from db.models import CallTask, TaskStatus


@celery_app.task(name="tasks.periodic_tasks.sync_stuck_calls")
def sync_stuck_calls():
    db = new_session()
    try:
        threshold = datetime.utcnow() - timedelta(minutes=30)
        stuck = db.query(CallTask).filter(
            CallTask.status.in_([TaskStatus.sent_to_dialer.value, TaskStatus.calling.value]),
            CallTask.dispatched_at < threshold,
        ).all()
        # Здесь можно дергать GET /api/calls/{call_id} на стороне звонилки.
        return {"ok": True, "stuck_count": len(stuck)}
    finally:
        db.close()
