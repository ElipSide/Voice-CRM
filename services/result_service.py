from datetime import datetime
from sqlalchemy.orm import Session
from config import settings
from db.models import (
    CallTask,
    CallAttempt,
    CallResult,
    Lead,
    Campaign,
    TaskStatus,
    AttemptStatus,
    LeadStatus,
)
from services.retry_service import calculate_next_retry, should_mark_dead
from services.stop_list_service import add_to_stop_list
from tasks.retry_tasks import retry_call_task
from tasks.notification_tasks import notify_manager_hot_lead
from utils.datetime import parse_iso_datetime
from utils.phone import normalize_phone

ANSWERED_STATUSES = {"answered", "completed", "success"}
NO_ANSWER_STATUSES = {"no_answer", "not_answered", "missed"}
BUSY_STATUSES = {"busy"}
FAILED_STATUSES = {"failed", "error"}
DO_NOT_CALL_STATUSES = {"do_not_call", "dnc"}


def normalize_status(status: str | None, duration_sec: int | None = None) -> str:
    value = (status or "failed").lower()
    if value in ANSWERED_STATUSES:
        if duration_sec is not None and duration_sec < 5:
            return AttemptStatus.short_call.value
        return AttemptStatus.answered.value
    if value in NO_ANSWER_STATUSES:
        return AttemptStatus.no_answer.value
    if value in BUSY_STATUSES:
        return AttemptStatus.busy.value
    if value in DO_NOT_CALL_STATUSES:
        return AttemptStatus.do_not_call.value
    if value == "rejected":
        return AttemptStatus.rejected.value
    if value == "voicemail":
        return AttemptStatus.voicemail.value
    if value in FAILED_STATUSES:
        return AttemptStatus.failed.value
    return value



def is_quick_queue_task(task: CallTask | None) -> bool:
    return bool(task and task.campaign and task.campaign.name == "Быстрая очередь")



def parse_call_duration(value) -> int | None:
    """Convert duration/time_call to seconds. Supports int, "65", "00:01:05"."""
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return int(round(float(value)))
    raw = str(value).strip()
    if not raw:
        return None
    if raw.isdigit():
        return int(raw)
    try:
        return int(round(float(raw.replace(",", "."))))
    except ValueError:
        pass
    if ":" in raw:
        parts = raw.split(":")
        try:
            nums = [int(x) for x in parts]
            if len(nums) == 3:
                return nums[0] * 3600 + nums[1] * 60 + nums[2]
            if len(nums) == 2:
                return nums[0] * 60 + nums[1]
        except ValueError:
            return None
    return None


def chat_to_transcript(chat) -> str | None:
    """Convert chat list to readable transcript text."""
    if not chat or not isinstance(chat, list):
        return None

    lines = []
    role_names = {
        "assistant": "Ассистент",
        "user": "Клиент",
        "system": "Система",
    }
    for item in chat:
        if not isinstance(item, dict):
            continue
        role = str(item.get("role") or "").strip().lower()
        content = str(item.get("content") or "").strip()
        if not content:
            continue
        name = role_names.get(role, role or "Сообщение")
        lines.append(f"{name}: {content}")

    return "\n".join(lines) if lines else None


def first_transcript_from_payload(payload: dict) -> str | None:
    return _first_non_empty(
        payload.get("transcript"),
        payload.get("text"),
        payload.get("conversation_text"),
        payload.get("record_text"),
        payload.get("dialog_text"),
        chat_to_transcript(payload.get("chat")),
    )



def sync_lead_call_rollup(db: Session, lead: Lead) -> None:
    """Persist lead-level dialog/statistics rollup.

    Detailed rows stay in call_attempts/call_results with lead_id, but these
    fields make the lead card and list independent from queue task visibility.
    """
    if not lead:
        return

    db.flush()

    attempts = (
        db.query(CallAttempt)
        .filter(CallAttempt.lead_id == lead.id)
        .order_by(CallAttempt.created_at.desc(), CallAttempt.id.desc())
        .all()
    )

    by_status: dict[str, int] = {}
    total_duration = 0
    latest_attempt = attempts[0] if attempts else None
    latest_dialog_attempt = None

    for attempt in attempts:
        status = attempt.status or "unknown"
        by_status[status] = by_status.get(status, 0) + 1
        total_duration += int(attempt.duration_sec or 0)
        if latest_dialog_attempt is None and (attempt.chat_json or attempt.transcript_text):
            latest_dialog_attempt = attempt

    lead.total_calls_count = len(attempts)
    lead.attempts_count = len(attempts)
    lead.answered_calls_count = by_status.get(AttemptStatus.answered.value, 0)
    lead.no_answer_calls_count = by_status.get(AttemptStatus.no_answer.value, 0)
    lead.busy_calls_count = by_status.get(AttemptStatus.busy.value, 0)
    lead.failed_calls_count = by_status.get(AttemptStatus.failed.value, 0)
    lead.voicemail_calls_count = by_status.get(AttemptStatus.voicemail.value, 0)
    lead.rejected_calls_count = by_status.get(AttemptStatus.rejected.value, 0)
    lead.short_calls_count = by_status.get(AttemptStatus.short_call.value, 0)
    lead.total_call_duration_sec = total_duration
    lead.call_stats_json = {
        "total": len(attempts),
        "answered": lead.answered_calls_count,
        "no_answer": lead.no_answer_calls_count,
        "busy": lead.busy_calls_count,
        "failed": lead.failed_calls_count,
        "voicemail": lead.voicemail_calls_count,
        "rejected": lead.rejected_calls_count,
        "short_call": lead.short_calls_count,
        "duration_sec": total_duration,
        "by_status": by_status,
        "last_attempt_id": latest_attempt.id if latest_attempt else None,
    }

    if latest_attempt:
        lead.last_call_status = latest_attempt.status
        lead.last_call_duration_sec = latest_attempt.duration_sec
        lead.last_result_at = latest_attempt.ended_at or latest_attempt.created_at
        lead.last_call_at = lead.last_result_at

    if latest_dialog_attempt:
        lead.last_dialog_text = latest_dialog_attempt.transcript_text
        lead.last_dialog_chat_json = latest_dialog_attempt.chat_json
        result = (
            db.query(CallResult)
            .filter(CallResult.attempt_id == latest_dialog_attempt.id)
            .order_by(CallResult.id.desc())
            .first()
        )
        lead.last_call_summary = result.ai_summary if result else latest_dialog_attempt.transcript_text


def process_dialer_result(db: Session, payload: dict) -> dict:
    task_id = int(payload.get("external_task_id"))
    task = db.query(CallTask).filter(CallTask.id == task_id).first()
    if not task:
        return {"ok": False, "reason": "task_not_found", "task_id": task_id}

    duration = parse_call_duration(payload.get("duration_sec") or payload.get("time_call"))
    status = normalize_status(payload.get("status"), duration)
    dialer_call_id = payload.get("dialer_call_id") or task.dialer_call_id

    attempt = None
    if dialer_call_id:
        attempt = db.query(CallAttempt).filter(CallAttempt.dialer_call_id == dialer_call_id).first()
    if not attempt:
        attempt = (
            db.query(CallAttempt)
            .filter(CallAttempt.task_id == task.id)
            .order_by(CallAttempt.id.desc())
            .first()
        )
    if not attempt:
        attempt = CallAttempt(
            task_id=task.id,
            campaign_id=task.campaign_id,
            lead_id=task.lead_id,
            attempt_number=task.attempt_count + 1,
            dialer_call_id=dialer_call_id,
        )
        db.add(attempt)

    attempt.task_id = task.id
    attempt.campaign_id = task.campaign_id
    attempt.lead_id = task.lead_id
    attempt.status = status
    attempt.duration_sec = duration
    attempt.started_at = parse_iso_datetime(payload.get("started_at")) or attempt.started_at
    attempt.ended_at = parse_iso_datetime(payload.get("ended_at")) or datetime.utcnow()
    attempt.failure_reason = payload.get("failure_reason")
    attempt.recording_url = payload.get("recording_url")
    attempt.transcript_text = first_transcript_from_payload(payload)
    attempt.chat_json = payload.get("chat")
    attempt.time_call_raw = str(payload.get("time_call")) if payload.get("time_call") is not None else None
    attempt.prompt_snapshot_text = task.prompt_snapshot_text
    attempt.raw_payload = payload

    lead: Lead = task.lead
    task.attempt_count = max(task.attempt_count, attempt.attempt_number)
    lead.last_call_at = attempt.ended_at

    extracted = payload.get("extracted") or {}
    summary = payload.get("summary")

    if status == AttemptStatus.answered.value:
        interest = extracted.get("interest_level") or "unknown"
        qualification_score = extracted.get("qualification_score")
        result = db.query(CallResult).filter(CallResult.attempt_id == attempt.id).first()
        if not result:
            result = CallResult(
                task_id=task.id,
                attempt_id=attempt.id,
                campaign_id=task.campaign_id,
                lead_id=task.lead_id,
            )
            db.add(result)
        result.task_id = task.id
        result.campaign_id = task.campaign_id
        result.lead_id = task.lead_id
        result.interest_level = interest
        result.equipment_type = extracted.get("equipment_type")
        result.budget = extracted.get("budget")
        result.purchase_timeline = extracted.get("purchase_timeline")
        result.decision_maker_name = extracted.get("decision_maker_name")
        result.decision_maker_role = extracted.get("decision_maker_role")
        result.objections_json = extracted.get("objections")
        result.next_action = extracted.get("next_action")
        result.ai_summary = summary
        result.qualification_score = qualification_score

        task.status = TaskStatus.completed.value
        if interest == "hot" or (qualification_score is not None and int(qualification_score) >= 70):
            lead.status = LeadStatus.hot.value
            notify_manager_hot_lead.delay(lead.id)
        elif interest in ["warm", "interested"]:
            lead.status = LeadStatus.interested.value
        elif interest in ["not_interested", "cold"]:
            lead.status = LeadStatus.not_interested.value
        else:
            lead.status = LeadStatus.interested.value

    elif status == AttemptStatus.do_not_call.value:
        add_to_stop_list(db, task.phone, reason="Абонент попросил не звонить", source="dialer", lead_id=lead.id)
        task.status = TaskStatus.cancelled.value
        lead.status = LeadStatus.do_not_call.value

    else:
        max_attempts = task.campaign.max_attempts
        if should_mark_dead(status, task.attempt_count, max_attempts):
            task.status = TaskStatus.expired.value
            lead.status = LeadStatus.dead.value
        else:
            next_retry_at = calculate_next_retry(status, task.attempt_count, max_attempts)
            if next_retry_at:
                task.status = TaskStatus.retry_scheduled.value
                task.scheduled_at = next_retry_at
                lead.next_call_at = next_retry_at
                sync_lead_call_rollup(db, lead)
                db.commit()
                retry_call_task.apply_async(args=[task.id], eta=next_retry_at, queue="retries")
                return {"ok": True, "action": "retry_scheduled", "next_retry_at": next_retry_at.isoformat()}
            task.status = TaskStatus.failed.value

    sync_lead_call_rollup(db, lead)
    db.commit()
    return {
        "ok": True,
        "status": status,
        "lead_status": lead.status,
        "task_status": task.status,
        "lead_id": lead.id,
        "lead_stats": lead.call_stats_json,
    }



def _first_non_empty(*values):
    for value in values:
        if value is not None and str(value).strip() != "":
            return value
    return None


def find_task_by_uuid_or_phone(db: Session, uuid: str | None, phone: str | None) -> CallTask | None:
    """Find task using uuid, phone, or normalized phone. Current bot may send uuid empty."""
    identifiers: list[str] = []
    for value in [uuid, phone]:
        if value is None:
            continue
        raw = str(value).strip()
        if not raw:
            continue
        if raw not in identifiers:
            identifiers.append(raw)
        normalized = normalize_phone(raw)
        if normalized and normalized not in identifiers:
            identifiers.append(normalized)

    for value in identifiers:
        task = (
            db.query(CallTask)
            .filter(CallTask.dialer_call_id == value)
            .order_by(CallTask.id.desc())
            .first()
        )
        if task:
            return task

    for value in identifiers:
        task = (
            db.query(CallTask)
            .filter(CallTask.phone == value)
            .order_by(CallTask.id.desc())
            .first()
        )
        if task:
            return task

    return None



def find_lead_by_phone(db: Session, phone: str | None) -> Lead | None:
    """Find latest lead by phone in exact or normalized form."""
    if not phone:
        return None

    identifiers: list[str] = []
    raw = str(phone).strip()
    normalized = normalize_phone(raw)

    for value in [raw, normalized]:
        if value and value not in identifiers:
            identifiers.append(value)

    for value in identifiers:
        lead = (
            db.query(Lead)
            .filter(Lead.phone == value)
            .order_by(Lead.id.desc())
            .first()
        )
        if lead:
            return lead

    return None


def get_or_create_result_task_for_lead(db: Session, lead: Lead, payload: dict) -> CallTask:
    """Create a technical completed task when old quick-queue task was deleted."""
    uuid = _first_non_empty(payload.get("uuid"), payload.get("dialer_call_id"), payload.get("phone"))
    phone = _first_non_empty(payload.get("phone"), payload.get("uuid"), lead.phone)

    task = CallTask(
        campaign_id=lead.campaign_id,
        lead_id=lead.id,
        phone=phone or lead.phone,
        objective="Результат звонка получен без активной задачи очереди",
        status=TaskStatus.completed.value,
        priority=lead.priority or "normal",
        scheduled_at=datetime.utcnow(),
        queued_at=datetime.utcnow(),
        dispatched_at=datetime.utcnow(),
        dialer_call_id=str(uuid or phone or lead.phone),
        attempt_count=max((lead.attempts_count or 0) + 1, 1),
        error_message="Создано автоматически: результат пришёл, но исходная задача очереди не найдена.",
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


def process_conversation_result_by_uuid(db: Session, payload: dict) -> dict:
    """Process result payload from voice bot.

    Supported:
      {"phone":"+79130900490","uuid":"","status":"no_answer"}
      {"phone":"+79130900490","uuid":"79130900490","status":"answered","text":"..."}
    """
    uuid = _first_non_empty(payload.get("uuid"), payload.get("dialer_call_id"), payload.get("phone"))
    phone = _first_non_empty(payload.get("phone"), payload.get("uuid"))
    transcript = first_transcript_from_payload(payload)

    task = find_task_by_uuid_or_phone(db, uuid, phone)
    created_orphan_task = False

    if not task:
        lead = find_lead_by_phone(db, phone)
        if not lead:
            return {"ok": False, "reason": "task_not_found_by_uuid_or_phone", "uuid": uuid, "phone": phone}
        task = get_or_create_result_task_for_lead(db, lead, payload)
        created_orphan_task = True

    normalized_payload = {
        "event": payload.get("event") or "conversation.finished",
        "external_task_id": task.id,
        "dialer_call_id": str(uuid or task.dialer_call_id or task.phone),
        "phone": phone or task.phone,
        "status": payload.get("status") or "answered",
        "duration_sec": payload.get("duration_sec"),
        "time_call": payload.get("time_call"),
        "chat": payload.get("chat"),
        "started_at": payload.get("started_at"),
        "ended_at": payload.get("ended_at"),
        "recording_url": payload.get("recording_url"),
        "transcript": transcript,
        "summary": payload.get("summary") or transcript or f"Статус звонка: {payload.get('status') or 'answered'}",
        "extracted": payload.get("extracted") or {},
        "failure_reason": payload.get("failure_reason"),
        "raw_conversation_payload": payload,
    }
    result = process_dialer_result(db, normalized_payload)
    result.update({
        "matched_task_id": task.id,
        "uuid": uuid,
        "phone": phone,
        "created_orphan_task": created_orphan_task,
    })
    return result
