from celery import Celery
from celery.schedules import crontab
from config import settings

celery_app = Celery(
    "voice_crm",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=[
        "tasks.call_tasks",
        "tasks.retry_tasks",
        "tasks.result_tasks",
        "tasks.recording_tasks",
        "tasks.notification_tasks",
        "tasks.periodic_tasks",
    ],
)

celery_app.conf.task_routes = {
    "tasks.call_tasks.*": {"queue": "calls"},
    "tasks.retry_tasks.*": {"queue": "retries"},
    "tasks.result_tasks.*": {"queue": "results"},
    "tasks.recording_tasks.*": {"queue": "recordings"},
    "tasks.notification_tasks.*": {"queue": "notifications"},
    "tasks.periodic_tasks.*": {"queue": "calls"},
}

celery_app.conf.timezone = settings.DEFAULT_TIMEZONE
celery_app.conf.enable_utc = True
celery_app.conf.task_track_started = True
celery_app.conf.worker_prefetch_multiplier = 1
celery_app.conf.task_acks_late = True

celery_app.conf.beat_schedule = {
    "sync-stuck-calls-every-5-minutes": {
        "task": "tasks.periodic_tasks.sync_stuck_calls",
        "schedule": crontab(minute="*/5"),
    },
}
