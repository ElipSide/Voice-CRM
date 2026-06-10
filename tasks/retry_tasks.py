from celery_app import celery_app
from db.session import new_session
from db.models import CallTask, TaskStatus
from services.queue_service import enqueue_call_task


@celery_app.task(name="tasks.retry_tasks.retry_call_task")
def retry_call_task(call_task_id: int):
    db = new_session()
    try:
        task = db.query(CallTask).filter(CallTask.id == call_task_id).first()
        if not task:
            return {"ok": False, "reason": "task_not_found"}
        if task.status != TaskStatus.retry_scheduled.value:
            return {"ok": False, "reason": f"bad_status_{task.status}"}
        enqueue_call_task(db, task)
        return {"ok": True, "task_id": task.id}
    finally:
        db.close()
