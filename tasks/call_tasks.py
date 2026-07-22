from celery_app import celery_app
from config import settings
from db.session import new_session
from db.models import CallTask, CallAttempt, TaskStatus, AttemptStatus, CampaignStatus, LeadStatus
from services.dialer_service import start_call, get_dialer_status, DialerError
from services.stop_list_service import is_in_stop_list
from utils.datetime import utcnow


def is_quick_queue_task(task: CallTask) -> bool:
    return bool(task and task.campaign and task.campaign.name == "Быстрая очередь")


@celery_app.task(name="tasks.call_tasks.start_call_task", bind=True, max_retries=3, default_retry_delay=60)
def start_call_task(self, call_task_id: int):
    db = new_session()
    try:
        task = db.query(CallTask).filter(CallTask.id == call_task_id).first()
        if not task:
            return {"ok": False, "reason": "task_not_found"}

        if task.status in [TaskStatus.cancelled.value, TaskStatus.completed.value, TaskStatus.expired.value]:
            return {"ok": False, "reason": f"task_status_{task.status}"}

        if task.campaign.status != CampaignStatus.active.value:
            if is_quick_queue_task(task):
                task.campaign.status = CampaignStatus.active.value
                task.campaign.finished_at = None
                task.campaign.paused_at = None
                db.add(task.campaign)
                db.commit()
            else:
                task.status = TaskStatus.paused.value if task.campaign.status == CampaignStatus.paused.value else TaskStatus.cancelled.value
                db.commit()
                return {"ok": False, "reason": f"campaign_status_{task.campaign.status}"}

        if task.lead.status in [LeadStatus.do_not_call.value, LeadStatus.dead.value]:
            task.status = TaskStatus.cancelled.value
            db.commit()
            return {"ok": False, "reason": "lead_closed"}

        if is_in_stop_list(db, task.phone):
            task.status = TaskStatus.cancelled.value
            task.lead.status = LeadStatus.do_not_call.value
            db.commit()
            return {"ok": False, "reason": "phone_in_stop_list"}

        if task.scheduled_at and task.scheduled_at > utcnow():
            self.apply_async(args=[task.id], eta=task.scheduled_at, queue="calls")
            return {"ok": True, "action": "requeued_for_eta"}

        if settings.DIALER_CHECK_STATUS_BEFORE_CALL:
            dialer_status = get_dialer_status()
            if dialer_status["availability"] != "free":
                task.status = TaskStatus.queued.value
                task.error_message = f"Dialer is {dialer_status['state']}; retry in {settings.DIALER_BUSY_RETRY_SECONDS}s"
                db.commit()
                self.apply_async(args=[task.id], countdown=settings.DIALER_BUSY_RETRY_SECONDS, queue="calls")
                return {
                    "ok": True,
                    "action": "dialer_busy_requeued",
                    "dialer_status": dialer_status["state"],
                    "retry_seconds": settings.DIALER_BUSY_RETRY_SECONDS,
                }

        task.status = TaskStatus.dispatching.value
        task.dispatched_at = utcnow()
        task.locked_at = utcnow()
        task.locked_by = self.request.hostname
        db.commit()

        dialer_response = start_call(db, task)
        dialer_call_id = dialer_response.get("dialer_call_id") or dialer_response.get("call_id") or dialer_response.get("uuid") or dialer_response.get("phone") or f"task_{task.id}"

        task.dialer_call_id = dialer_call_id
        task.attempt_count += 1
        task.lead.status = LeadStatus.in_progress.value
        task.lead.attempts_count = max(task.lead.attempts_count or 0, task.attempt_count)
        task.lead.last_call_at = utcnow()

        # Быстрая очередь работает по тем же правилам, что и обычные группы обзвона.
        # После отправки звонка задача ждёт финальный webhook и потом либо завершается,
        # либо получает retry_scheduled по настройкам повторов.
        task.status = TaskStatus.sent_to_dialer.value

        attempt = CallAttempt(
            task_id=task.id,
            campaign_id=task.campaign_id,
            lead_id=task.lead_id,
            dialer_call_id=dialer_call_id,
            attempt_number=task.attempt_count,
            status=AttemptStatus.started.value,
            started_at=utcnow(),
        )
        db.add(attempt)
        db.commit()
        return {"ok": True, "dialer_call_id": dialer_call_id}

    except DialerError as exc:
        if 'task' in locals() and task:
            task.status = TaskStatus.queued.value
            task.error_message = str(exc)
            db.commit()
        raise self.retry(exc=exc)
    finally:
        db.close()
