from datetime import datetime, timedelta
from db.session import new_session
from db.models import (
    Script,
    Campaign,
    Lead,
    CallTask,
    CallAttempt,
    CallResult,
    DialerNumber,
    CampaignEvent,
    CampaignStatus,
    LeadStatus,
    TaskStatus,
    AttemptStatus,
)
from services.lead_service import create_lead_with_task
from schemas.lead import LeadCreate


def run():
    db = new_session()
    try:
        script = db.query(Script).filter(Script.name == "Холодный звонок по оборудованию").first()
        if not script:
            script = Script(
                name="Холодный звонок по оборудованию",
                version="v1",
                prompt_text=(
                    "Поздоровайся, представь компанию, предложи оборудование, выясни интерес, бюджет, "
                    "сроки покупки и лицо принимающее решение. Если клиент просит не звонить — заверши разговор "
                    "и верни статус do_not_call."
                ),
                status="active",
            )
            db.add(script)
            db.flush()

        campaign = db.query(Campaign).filter(Campaign.name == "Продажа оборудования — демо").first()
        if not campaign:
            campaign = Campaign(
                name="Продажа оборудования — демо",
                description="Демо-кампания для проверки очереди, webhook и интерфейса управления",
                script_id=script.id,
                status=CampaignStatus.active.value,
                max_attempts=5,
                calls_per_hour=60,
                max_concurrent_calls=3,
            )
            db.add(campaign)
            db.commit()
            db.refresh(campaign)

        demo_leads = [
            LeadCreate(campaign_id=campaign.id, company_name="ООО АгроТехника", contact_name="Иван", phone="+79990000001", region="Краснодарский край", equipment_interest="зерносушилка", priority="high", scheduled_at=datetime.utcnow() - timedelta(minutes=25)),
            LeadCreate(campaign_id=campaign.id, company_name="КФХ Петров", contact_name="Пётр", phone="+79990000002", region="Воронежская область", equipment_interest="очистительное оборудование", priority="normal", scheduled_at=datetime.utcnow() + timedelta(minutes=15)),
            LeadCreate(campaign_id=campaign.id, company_name="ИП Сидоров", contact_name="Александр", phone="+79990000003", region="Ростовская область", equipment_interest="зерносушилка", priority="normal", scheduled_at=datetime.utcnow() + timedelta(hours=1)),
            LeadCreate(campaign_id=campaign.id, company_name="ООО Урожай", contact_name="Марина", phone="+79990000004", region="Ставрополь", equipment_interest="транспортер", priority="low", scheduled_at=datetime.utcnow() + timedelta(hours=2)),
            LeadCreate(campaign_id=campaign.id, company_name="КФХ Захаров", contact_name="Николай", phone="+79990000005", region="Тамбовская область", equipment_interest="зерносушилка", priority="high", scheduled_at=datetime.utcnow()),
        ]
        created_leads = []
        for lead_data in demo_leads:
            lead = create_lead_with_task(db, lead_data)
            created_leads.append(lead)

        # Сделаем несколько результатов и попыток, чтобы интерфейс был заполнен сразу после seed.
        first = db.query(Lead).filter(Lead.campaign_id == campaign.id, Lead.phone == "+79990000001").first()
        if first:
            task = db.query(CallTask).filter(CallTask.lead_id == first.id).first()
            if task and not db.query(CallAttempt).filter(CallAttempt.task_id == task.id).first():
                task.status = TaskStatus.completed.value
                task.attempt_count = 1
                first.status = LeadStatus.hot.value
                first.attempts_count = 1
                first.last_call_at = datetime.utcnow() - timedelta(minutes=20)
                attempt = CallAttempt(
                    task_id=task.id,
                    campaign_id=campaign.id,
                    lead_id=first.id,
                    dialer_call_id="demo_call_001",
                    attempt_number=1,
                    status=AttemptStatus.answered.value,
                    duration_sec=184,
                    started_at=datetime.utcnow() - timedelta(minutes=23),
                    ended_at=datetime.utcnow() - timedelta(minutes=20),
                    recording_url="https://example.com/demo_call_001.mp3",
                    transcript_text="Клиент заинтересован в зерносушилке, просит КП и условия лизинга.",
                    raw_payload={"demo": True},
                )
                db.add(attempt)
                db.flush()
                db.add(CallResult(
                    task_id=task.id,
                    attempt_id=attempt.id,
                    campaign_id=campaign.id,
                    lead_id=first.id,
                    interest_level="hot",
                    equipment_type="зерносушилка",
                    budget="3–5 млн",
                    purchase_timeline="после уборочной",
                    decision_maker_name="Иван",
                    decision_maker_role="директор",
                    objections_json=["нужен лизинг"],
                    next_action="manager_call",
                    ai_summary="Горячий лид: заинтересован в зерносушилке, просит коммерческое предложение и условия лизинга.",
                    qualification_score=88,
                ))
                db.add(CampaignEvent(campaign_id=campaign.id, lead_id=first.id, task_id=task.id, event_type="hot_lead", message="Клиент заинтересован, нужна передача менеджеру"))

        second = db.query(Lead).filter(Lead.campaign_id == campaign.id, Lead.phone == "+79990000002").first()
        if second:
            task = db.query(CallTask).filter(CallTask.lead_id == second.id).first()
            if task and not db.query(CallAttempt).filter(CallAttempt.task_id == task.id).first():
                task.status = TaskStatus.retry_scheduled.value
                task.attempt_count = 1
                second.attempts_count = 1
                second.next_call_at = datetime.utcnow() + timedelta(hours=2)
                db.add(CallAttempt(
                    task_id=task.id,
                    campaign_id=campaign.id,
                    lead_id=second.id,
                    dialer_call_id="demo_call_002",
                    attempt_number=1,
                    status=AttemptStatus.no_answer.value,
                    duration_sec=0,
                    started_at=datetime.utcnow() - timedelta(minutes=8),
                    ended_at=datetime.utcnow() - timedelta(minutes=8),
                    failure_reason="no_answer",
                    raw_payload={"demo": True},
                ))
                db.add(CampaignEvent(campaign_id=campaign.id, lead_id=second.id, task_id=task.id, event_type="no_answer", message="Недозвон, назначен перезвон через 2 часа"))

        for phone, provider, health, calls in [
            ("+74951234567", "mock-dialer", 94, 32),
            ("+74952345678", "mock-dialer", 82, 29),
            ("+78123456789", "reserve", 68, 12),
        ]:
            if not db.query(DialerNumber).filter(DialerNumber.phone == phone).first():
                db.add(DialerNumber(phone=phone, provider=provider, health_score=health, calls_today=calls, calls_per_hour=max(1, calls // 4), status="active" if health > 70 else "cooldown"))

        db.commit()
        print(f"Demo campaign ready: {campaign.id}")
    finally:
        db.close()


if __name__ == "__main__":
    run()
