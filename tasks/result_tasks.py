from celery_app import celery_app
from db.session import new_session
from services.result_service import process_dialer_result
from tasks.recording_tasks import download_recording_task


@celery_app.task(name="tasks.result_tasks.process_call_result_task")
def process_call_result_task(payload: dict):
    db = new_session()
    try:
        result = process_dialer_result(db, payload)
        recording_url = payload.get("recording_url")
        if recording_url and result.get("ok"):
            # Не блокируем обработку результата скачиванием записи.
            task_id = int(payload.get("external_task_id"))
            # attempt_id найдём внутри recording task по task_id/dialer_call_id.
            download_recording_task.delay(task_id, payload.get("dialer_call_id"), recording_url)
        return result
    finally:
        db.close()
