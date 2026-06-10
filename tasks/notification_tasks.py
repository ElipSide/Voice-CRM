from celery_app import celery_app


@celery_app.task(name="tasks.notification_tasks.notify_manager_hot_lead")
def notify_manager_hot_lead(lead_id: int):
    # Здесь можно подключить Telegram, email, Slack или внутренние уведомления.
    print(f"HOT LEAD: {lead_id}")
    return {"ok": True, "lead_id": lead_id}
