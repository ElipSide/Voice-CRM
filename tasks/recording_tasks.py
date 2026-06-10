from celery_app import celery_app
from db.session import new_session
from db.models import CallAttempt
from services.recording_service import download_recording_to_local


@celery_app.task(name="tasks.recording_tasks.download_recording_task")
def download_recording_task(task_id: int, dialer_call_id: str | None, recording_url: str):
    db = new_session()
    try:
        query = db.query(CallAttempt).filter(CallAttempt.task_id == task_id)
        if dialer_call_id:
            query = query.filter(CallAttempt.dialer_call_id == dialer_call_id)
        attempt = query.order_by(CallAttempt.id.desc()).first()
        if not attempt:
            return {"ok": False, "reason": "attempt_not_found"}
        path = download_recording_to_local(db, attempt.id, recording_url)
        return {"ok": True, "stored": bool(path), "path": path}
    finally:
        db.close()
