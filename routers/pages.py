from datetime import datetime, timedelta
from fastapi import APIRouter, Request, HTTPException, Form
from fastapi.templating import Jinja2Templates
from starlette.responses import RedirectResponse
from sqlalchemy import func, or_, cast, String
from config import settings
from db.session import new_session
from db.models import (
    Campaign,
    Lead,
    CallTask,
    CallAttempt,
    CallResult,
    StopList,
    Script,
    DialerNumber,
    CampaignEvent,
    TaskStatus,
    LeadStatus,
    AttemptStatus,
)
from services.stats_service import dashboard_stats
from services.retry_settings_service import get_retry_settings
from services.declarer_service import search_declarers
from services.prompt_service import list_request_prompts, prompt_stats
from services.auth_service import check_credentials, set_auth_cookie, clear_auth_cookie
from utils.datetime import utcnow, utc_naive_to_local, local_naive_to_utc_naive, now_local, datetime_local_value_from_utc, min_datetime_local

router = APIRouter()
templates = Jinja2Templates(directory="Front/templates")

STATUS_LABELS = {
    "draft": "Черновик",
    "active": "Активна",
    "paused": "Пауза",
    "finished": "Завершена",
    "cancelled": "Остановлена",
    "new": "Новый",
    "queued": "В очереди",
    "in_progress": "В работе",
    "interested": "Есть интерес",
    "hot": "Горячий",
    "not_interested": "Не интересно",
    "callback_requested": "Перезвон",
    "do_not_call": "Не звонить",
    "dead": "Закрыт",
    "transferred_to_manager": "Передан менеджеру",
    "invalid": "Неверный",
    "created": "Создана",
    "scheduled": "Запланирована",
    "dispatching": "Отправка",
    "sent_to_dialer": "У звонилки",
    "calling": "Звонок",
    "completed": "Готово",
    "retry_scheduled": "Перезвон",
    "failed": "Ошибка",
    "rejected": "Сбросил",
    "busy": "Занято",
    "no_answer": "Не ответил",
    "answered": "Ответил",
    "voicemail": "Автоответчик",
    "short_call": "Короткий",
    "low": "Низкий",
    "normal": "Обычный",
    "high": "Высокий",
}

BADGE_CLASSES = {
    "active": "badge-green",
    "answered": "badge-green",
    "completed": "badge-green",
    "hot": "badge-green",
    "interested": "badge-green",
    "transferred_to_manager": "badge-green",
    "calling": "badge-green",
    "sent_to_dialer": "badge-blue",
    "dispatching": "badge-blue",
    "queued": "badge-blue",
    "scheduled": "badge-blue",
    "created": "badge-blue",
    "new": "badge-blue",
    "retry_scheduled": "badge-amber",
    "paused": "badge-amber",
    "callback_requested": "badge-amber",
    "busy": "badge-amber",
    "failed": "badge-red",
    "cancelled": "badge-red",
    "do_not_call": "badge-red",
    "dead": "badge-red",
    "invalid": "badge-red",
    "rejected": "badge-red",
    "no_answer": "badge-red",
    "short_call": "badge-red",
    "high": "badge-red",
    "normal": "badge-purple",
    "low": "badge-gray",
}


def status_label(value):
    return STATUS_LABELS.get(str(value), str(value) if value is not None else "—")


def badge_class(value):
    return BADGE_CLASSES.get(str(value), "badge-gray")


def fmt_dt(value):
    if not value:
        return "—"
    try:
        local_value = utc_naive_to_local(value, settings.DEFAULT_TIMEZONE)
        return local_value.strftime("%d.%m.%Y %H:%M")
    except AttributeError:
        return str(value)


def fmt_time(value):
    if not value:
        return "—"
    try:
        return value.strftime("%H:%M")
    except AttributeError:
        return str(value)


def short(value, n=90):
    if not value:
        return "—"
    text = str(value).strip()
    return text if len(text) <= n else text[: n - 1] + "…"


def to_datetime_local(value):
    try:
        return datetime_local_value_from_utc(value, settings.DEFAULT_TIMEZONE)
    except Exception:
        return ""


def build_campaign_next_slots(db):
    now = utcnow()
    rows = db.query(CallTask.campaign_id, func.max(CallTask.scheduled_at)).group_by(CallTask.campaign_id).all()
    mapping = {}
    for campaign_id, latest in rows:
        base = latest if latest and latest > now else now
        mapping[campaign_id] = to_datetime_local((base + timedelta(minutes=5)).replace(second=0, microsecond=0))
    return mapping


def build_global_next_slot(db, campaign_id: int | None = None):
    query = db.query(func.max(CallTask.scheduled_at))
    if campaign_id:
        query = query.filter(CallTask.campaign_id == campaign_id)
    latest = query.scalar()
    now = utcnow()
    base = latest if latest and latest > now else now
    return to_datetime_local((base + timedelta(minutes=5)).replace(second=0, microsecond=0))


templates.env.filters["status_label"] = status_label
templates.env.filters["badge_class"] = badge_class
templates.env.filters["dt"] = fmt_dt
templates.env.filters["dt_local"] = to_datetime_local
templates.env.filters["time"] = fmt_time
templates.env.filters["short"] = short


def base_context(db, request: Request, active: str) -> dict:
    queue_count = db.query(func.count(CallTask.id)).filter(CallTask.status.in_([
        TaskStatus.created.value,
        TaskStatus.scheduled.value,
        TaskStatus.queued.value,
        TaskStatus.retry_scheduled.value,
    ])).scalar() or 0
    hot_count = db.query(func.count(Lead.id)).filter(Lead.status.in_([
        LeadStatus.hot.value,
        LeadStatus.interested.value,
        LeadStatus.transferred_to_manager.value,
    ])).scalar() or 0
    return {"request": request, "active": active, "nav_queue_count": queue_count, "nav_hot_count": hot_count, "timezone_label": settings.DEFAULT_TIMEZONE, "min_datetime_local": min_datetime_local(settings.DEFAULT_TIMEZONE), "base_path": settings.APP_ROOT_PATH.rstrip("/")}


def task_name(task: CallTask) -> str:
    if not task:
        return "—"
    lead = task.lead
    return lead.company_name or lead.contact_name or f"Лид #{lead.id}"




def lead_stats_from_attempts(attempts: list[CallAttempt]) -> dict:
    by_status: dict[str, int] = {}
    duration = 0
    for attempt in attempts:
        status = attempt.status or "unknown"
        by_status[status] = by_status.get(status, 0) + 1
        duration += int(attempt.duration_sec or 0)
    return {
        "total": len(attempts),
        "answered": by_status.get(AttemptStatus.answered.value, 0),
        "no_answer": by_status.get(AttemptStatus.no_answer.value, 0),
        "busy": by_status.get(AttemptStatus.busy.value, 0),
        "failed": by_status.get(AttemptStatus.failed.value, 0),
        "voicemail": by_status.get(AttemptStatus.voicemail.value, 0),
        "rejected": by_status.get(AttemptStatus.rejected.value, 0),
        "short_call": by_status.get(AttemptStatus.short_call.value, 0),
        "duration_sec": duration,
        "by_status": by_status,
    }


def safe_next(next: str | None) -> str:
    """Return a redirect target guaranteed to stay inside this app's prefix.

    `next` may be missing, point at "/" (lost prefix), or be an external URL.
    In every such case fall back to the app root with the /crm_call prefix.
    """
    root = settings.APP_ROOT_PATH.rstrip("/")
    home = (root + "/") if root else "/"
    if not next:
        return home
    # Reject absolute/protocol-relative URLs (open-redirect protection).
    if not next.startswith("/") or next.startswith("//"):
        return home
    if root:
        if next == root or next.startswith(root + "/"):
            return next
        return home
    return next


@router.get("/login")
def login_page(request: Request, next: str | None = None):
    return templates.TemplateResponse("login.html", {
        "request": request,
        "error": None,
        "next": safe_next(next),
        "base_path": settings.APP_ROOT_PATH.rstrip("/"),
    })


@router.post("/login")
def login_submit(
    request: Request,
    login: str = Form(...),
    password: str = Form(...),
    next: str | None = Form(default=None),
):
    if not check_credentials(login, password):
        return templates.TemplateResponse("login.html", {
            "request": request,
            "error": "Неверный логин или пароль",
            "next": safe_next(next),
            "base_path": settings.APP_ROOT_PATH.rstrip("/"),
        }, status_code=401)

    redirect_to = safe_next(next)
    response = RedirectResponse(url=redirect_to, status_code=303)
    set_auth_cookie(response, login)
    return response


@router.get("/logout")
def logout():
    login_path = f"{settings.APP_ROOT_PATH.rstrip('/')}/login" if settings.APP_ROOT_PATH else "/login"
    response = RedirectResponse(url=login_path, status_code=303)
    clear_auth_cookie(response)
    return response


@router.get("/")
def dashboard_page(request: Request, date_from: str | None = None, date_to: str | None = None):
    db = new_session()
    try:
        ctx = base_context(db, request, "dashboard")

        def parse_day(value: str | None) -> datetime | None:
            if not value:
                return None
            try:
                return datetime.strptime(value, "%Y-%m-%d")
            except ValueError:
                return None

        today_local = now_local().replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=None)
        start_local = parse_day(date_from) or today_local
        end_local = parse_day(date_to) or start_local
        if end_local < start_local:
            start_local, end_local = end_local, start_local
        period_start = local_naive_to_utc_naive(start_local)
        period_end = local_naive_to_utc_naive(end_local + timedelta(days=1))

        if start_local == today_local and end_local == today_local:
            period_label = "сегодня"
        elif start_local == end_local:
            period_label = start_local.strftime("%d.%m.%Y")
        else:
            period_label = f"{start_local.strftime('%d.%m')} – {end_local.strftime('%d.%m.%Y')}"

        quick_dates = {
            "today": today_local.strftime("%Y-%m-%d"),
            "yesterday": (today_local - timedelta(days=1)).strftime("%Y-%m-%d"),
            "week_ago": (today_local - timedelta(days=6)).strftime("%Y-%m-%d"),
            "month_ago": (today_local - timedelta(days=29)).strftime("%Y-%m-%d"),
        }

        stats = dashboard_stats(db, period_start, period_end)
        active_call = db.query(CallTask).filter(CallTask.status.in_([
            TaskStatus.dispatching.value,
            TaskStatus.sent_to_dialer.value,
            TaskStatus.calling.value,
        ])).order_by(CallTask.updated_at.desc()).first()
        tasks = db.query(CallTask).filter(CallTask.status.in_([
            TaskStatus.scheduled.value, TaskStatus.queued.value, TaskStatus.retry_scheduled.value,
        ])).order_by(CallTask.scheduled_at.asc().nullsfirst(), CallTask.id.desc()).limit(8).all()
        recent_attempts = db.query(CallAttempt).order_by(CallAttempt.id.desc()).limit(10).all()
        numbers = db.query(DialerNumber).order_by(DialerNumber.id.desc()).limit(5).all()

        # «Требует действий сейчас» — агрегат для операционки: горячие лиды,
        # перезвоны, недозвоны и перегретые номера в одном списке.
        def _lname(lead):
            return lead.company_name or lead.contact_name or f"Лид #{lead.id}"
        action_items = []
        for l in db.query(Lead).filter(Lead.status == LeadStatus.hot.value).order_by(Lead.updated_at.desc()).limit(4).all():
            action_items.append({"tone": "green", "icon": "★", "title": f"Горячий лид: {_lname(l)}", "subtitle": (l.last_call_summary or "готов к передаче менеджеру")[:70], "badge": "hot", "badge_cls": "badge-green", "meta": "", "href": f"/leads/{l.id}/card", "btn": "Открыть"})
        for l in db.query(Lead).filter(Lead.status == LeadStatus.callback_requested.value).order_by(Lead.updated_at.desc()).limit(3).all():
            action_items.append({"tone": "blue", "icon": "↻", "title": f"Перезвон: {_lname(l)}", "subtitle": (l.equipment_interest or "клиент просил перезвонить")[:70], "badge": "callback", "badge_cls": "badge-blue", "meta": "", "href": f"/leads/{l.id}/card", "btn": "Открыть"})
        for t in db.query(CallTask).filter(CallTask.status == TaskStatus.retry_scheduled.value).order_by(CallTask.scheduled_at.asc().nullsfirst()).limit(4).all():
            action_items.append({"tone": "amber", "icon": "↻", "title": f"Недозвон: {_lname(t.lead)}", "subtitle": f"{t.attempt_count} попыток · запланирован перезвон", "badge": "retry", "badge_cls": "badge-amber", "meta": (utc_naive_to_local(t.scheduled_at).strftime("%H:%M") if t.scheduled_at else "—"), "task_id": t.id, "btn": "Позвонить"})
        for n in db.query(DialerNumber).filter(DialerNumber.health_score < 60).order_by(DialerNumber.health_score.asc()).limit(2).all():
            action_items.append({"tone": "red", "icon": "⚠", "title": f"Номер {n.phone} перегрет", "subtitle": f"Здоровье {n.health_score}% · {n.calls_today} звонков сегодня", "badge": "number", "badge_cls": "badge-red", "meta": "", "href": "/numbers-page", "btn": "Заменить"})
        action_items = action_items[:7]

        ctx.update({
            "stats": stats,
            "active_call": active_call,
            "tasks": tasks,
            "recent_attempts": recent_attempts,
            "numbers": numbers,
            "action_items": action_items,
            "period_label": period_label,
            "sel_date_from": start_local.strftime("%Y-%m-%d"),
            "sel_date_to": end_local.strftime("%Y-%m-%d"),
            "quick_dates": quick_dates,
        })
        return templates.TemplateResponse("dashboard.html", ctx)
    finally:
        db.close()


QUEUE_SORT_COLUMNS = {
    "id": CallTask.id,
    "phone": CallTask.phone,
    "objective": CallTask.objective,
    "priority": CallTask.priority,
    "status": CallTask.status,
    "attempts": CallTask.attempt_count,
    "scheduled": CallTask.scheduled_at,
}


@router.get("/queue")
def queue_page(
    request: Request,
    campaign_id: int | None = None,
    status: str | None = None,
    q: str | None = None,
    sort: str | None = None,
    dir: str | None = None,
):
    db = new_session()
    try:
        ctx = base_context(db, request, "queue")
        query = db.query(CallTask)
        # Contractor search/sort lives on the Lead, so join it when needed.
        needs_lead = bool((q and q.strip()) or sort == "contractor")
        if needs_lead:
            query = query.outerjoin(Lead, CallTask.lead_id == Lead.id)
        if campaign_id:
            query = query.filter(CallTask.campaign_id == campaign_id)
        if status:
            query = query.filter(CallTask.status == status)
        if q and q.strip():
            pattern = f"%{q.strip()}%"
            query = query.filter(or_(
                cast(CallTask.id, String).ilike(pattern),
                CallTask.phone.ilike(pattern),
                CallTask.objective.ilike(pattern),
                CallTask.priority.ilike(pattern),
                CallTask.status.ilike(pattern),
                cast(CallTask.attempt_count, String).ilike(pattern),
                cast(CallTask.scheduled_at, String).ilike(pattern),
                Lead.company_name.ilike(pattern),
                Lead.contact_name.ilike(pattern),
            ))
        direction = "desc" if (dir or "").lower() == "desc" else "asc"
        if sort == "contractor":
            sort_col = func.coalesce(Lead.company_name, Lead.contact_name)
        else:
            sort_col = QUEUE_SORT_COLUMNS.get(sort or "")
        if sort_col is not None:
            ordering = sort_col.desc() if direction == "desc" else sort_col.asc()
            query = query.order_by(ordering, CallTask.id.desc())
        else:
            query = query.order_by(CallTask.priority.desc(), CallTask.scheduled_at.asc().nullsfirst(), CallTask.id.desc())
        tasks = query.limit(300).all()
        campaigns = db.query(Campaign).filter(Campaign.archived_at.is_(None)).order_by(Campaign.id.desc()).all()
        scripts = db.query(Script).filter(Script.status == "active").order_by(Script.id.desc()).all()
        status_counts = dict(db.query(CallTask.status, func.count(CallTask.id)).group_by(CallTask.status).all())
        campaign_next_slots = build_campaign_next_slots(db)
        next_slot = build_global_next_slot(db, campaign_id)
        ctx.update({
            "tasks": tasks,
            "campaigns": campaigns,
            "scripts": scripts,
            "selected_campaign_id": campaign_id,
            "selected_status": status,
            "q": q or "",
            "selected_sort": sort or "",
            "selected_dir": direction,
            "status_counts": status_counts,
            "campaign_next_slots": campaign_next_slots,
            "next_slot": next_slot,
            "retry_settings": get_retry_settings(),
        })
        return templates.TemplateResponse("queue.html", ctx)
    finally:
        db.close()


@router.get("/companies-page")
def companies_page(request: Request, q: str | None = None):
    db = new_session()
    try:
        ctx = base_context(db, request, "companies")
        if q and q.strip():
            result = search_declarers(q, limit=200)
        else:
            result = {"ok": True, "items": [], "error": None}
        ctx.update({
            "items": result.get("items", []),
            "q": q or "",
            "source_ok": result.get("ok"),
            "source_error": result.get("error"),
        })
        return templates.TemplateResponse("companies.html", ctx)
    finally:
        db.close()



@router.get("/docs-page")
def docs_page(request: Request):
    db = new_session()
    try:
        ctx = base_context(db, request, "docs")
        return templates.TemplateResponse("api_docs.html", ctx)
    finally:
        db.close()


@router.get("/campaigns-page")
def campaigns_page(request: Request):
    db = new_session()
    try:
        ctx = base_context(db, request, "campaigns")
        campaigns = db.query(Campaign).filter(Campaign.archived_at.is_(None)).order_by(Campaign.id.desc()).all()
        scripts = db.query(Script).order_by(Script.id.desc()).all()
        def build_rows(items):
            return [{
                "item": c,
                "leads": db.query(func.count(Lead.id)).filter(Lead.campaign_id == c.id).scalar() or 0,
                "tasks": db.query(func.count(CallTask.id)).filter(CallTask.campaign_id == c.id).scalar() or 0,
                "done": db.query(func.count(CallTask.id)).filter(CallTask.campaign_id == c.id, CallTask.status == TaskStatus.completed.value).scalar() or 0,
            } for c in items]

        campaign_rows = build_rows(campaigns)
        archived_campaigns = db.query(Campaign).filter(Campaign.archived_at.isnot(None)).order_by(Campaign.archived_at.desc()).all()
        archived_rows = build_rows(archived_campaigns)
        ctx.update({"campaigns": campaigns, "campaign_rows": campaign_rows, "archived_rows": archived_rows, "scripts": scripts})
        return templates.TemplateResponse("campaigns.html", ctx)
    finally:
        db.close()


@router.get("/campaigns/{campaign_id}/control")
def campaign_control_page(campaign_id: int, request: Request):
    db = new_session()
    try:
        campaign = db.query(Campaign).filter(Campaign.id == campaign_id).first()
        if not campaign:
            raise HTTPException(404, "Campaign not found")
        ctx = base_context(db, request, "campaigns")
        tasks = db.query(CallTask).filter(CallTask.campaign_id == campaign_id).order_by(CallTask.scheduled_at.asc().nullsfirst()).limit(120).all()
        leads = db.query(Lead).filter(Lead.campaign_id == campaign_id).order_by(Lead.id.desc()).limit(120).all()
        attempts = db.query(CallAttempt).filter(CallAttempt.campaign_id == campaign_id).order_by(CallAttempt.id.desc()).limit(80).all()
        events = db.query(CampaignEvent).filter(CampaignEvent.campaign_id == campaign_id).order_by(CampaignEvent.id.desc()).limit(40).all()
        results = db.query(CallResult).filter(CallResult.campaign_id == campaign_id).order_by(CallResult.id.desc()).limit(20).all()
        local_stats = {
            "leads": db.query(func.count(Lead.id)).filter(Lead.campaign_id == campaign_id).scalar() or 0,
            "tasks": db.query(func.count(CallTask.id)).filter(CallTask.campaign_id == campaign_id).scalar() or 0,
            "completed": db.query(func.count(CallTask.id)).filter(CallTask.campaign_id == campaign_id, CallTask.status == TaskStatus.completed.value).scalar() or 0,
            "queue": db.query(func.count(CallTask.id)).filter(CallTask.campaign_id == campaign_id, CallTask.status.in_([TaskStatus.created.value, TaskStatus.scheduled.value, TaskStatus.queued.value, TaskStatus.retry_scheduled.value])).scalar() or 0,
            "hot": db.query(func.count(Lead.id)).filter(Lead.campaign_id == campaign_id, Lead.status.in_([LeadStatus.hot.value, LeadStatus.interested.value, LeadStatus.transferred_to_manager.value])).scalar() or 0,
        }
        ctx.update({"campaign": campaign, "tasks": tasks, "leads": leads, "attempts": attempts, "events": events, "results": results, "local_stats": local_stats, "scripts": db.query(Script).order_by(Script.id.desc()).all()})
        return templates.TemplateResponse("campaign_control.html", ctx)
    finally:
        db.close()


@router.get("/leads-page")
def leads_page(request: Request, campaign_id: int | None = None, status: str | None = None):
    db = new_session()
    try:
        ctx = base_context(db, request, "leads")
        query = db.query(Lead)
        if campaign_id:
            query = query.filter(Lead.campaign_id == campaign_id)
        if status:
            query = query.filter(Lead.status == status)
        leads = query.order_by(Lead.id.desc()).limit(300).all()
        campaigns = db.query(Campaign).filter(Campaign.archived_at.is_(None)).order_by(Campaign.id.desc()).all()
        campaign_next_slots = build_campaign_next_slots(db)
        next_slot = build_global_next_slot(db, campaign_id)
        ctx.update({"leads": leads, "campaigns": campaigns, "selected_campaign_id": campaign_id, "selected_status": status, "campaign_next_slots": campaign_next_slots, "next_slot": next_slot})
        return templates.TemplateResponse("leads.html", ctx)
    finally:
        db.close()


@router.get("/leads/{lead_id}/card")
def lead_card_page(lead_id: int, request: Request):
    db = new_session()
    try:
        lead = db.query(Lead).filter(Lead.id == lead_id).first()
        if not lead:
            raise HTTPException(404, "Lead not found")
        ctx = base_context(db, request, "leads")
        tasks = db.query(CallTask).filter(CallTask.lead_id == lead_id).order_by(CallTask.id.desc()).all()
        attempts = db.query(CallAttempt).filter(CallAttempt.lead_id == lead_id).order_by(CallAttempt.id.desc()).all()
        results = db.query(CallResult).filter(CallResult.lead_id == lead_id).order_by(CallResult.id.desc()).all()
        lead_stats = lead.call_stats_json or lead_stats_from_attempts(attempts)
        real_attempts_count = lead.total_calls_count or lead_stats.get("total") or len(attempts)
        next_call_at = None
        for task in sorted(tasks, key=lambda item: item.scheduled_at or item.created_at):
            if task.status in [TaskStatus.created.value, TaskStatus.scheduled.value, TaskStatus.queued.value, TaskStatus.retry_scheduled.value, TaskStatus.paused.value]:
                next_call_at = task.scheduled_at
                break
        ctx.update({
            "lead": lead,
            "tasks": tasks,
            "attempts": attempts,
            "results": results,
            "lead_stats": lead_stats,
            "real_attempts_count": real_attempts_count,
            "next_call_at": next_call_at or lead.next_call_at,
        })
        return templates.TemplateResponse("lead_card.html", ctx)
    finally:
        db.close()


@router.get("/calls-page")
def calls_page(request: Request, status: str | None = None):
    db = new_session()
    try:
        ctx = base_context(db, request, "calls")
        query = db.query(CallAttempt)
        if status:
            query = query.filter(CallAttempt.status == status)
        attempts = query.order_by(CallAttempt.id.desc()).limit(300).all()
        ctx.update({"attempts": attempts, "selected_status": status})
        return templates.TemplateResponse("calls.html", ctx)
    finally:
        db.close()


@router.get("/scripts-page")
def scripts_page(request: Request):
    db = new_session()
    try:
        ctx = base_context(db, request, "scripts")
        scripts = db.query(Script).order_by(Script.id.desc()).all()
        ctx.update({"scripts": scripts})
        return templates.TemplateResponse("scripts.html", ctx)
    finally:
        db.close()


@router.get("/prompts-page")
def prompts_page(
    request: Request,
    source: str = "task",
    campaign_id: int | None = None,
    requested_only: int | None = None,
    q: str | None = None,
):
    db = new_session()
    try:
        ctx = base_context(db, request, "prompts")
        source = "attempt" if source == "attempt" else "task"
        result = list_request_prompts(
            db,
            source=source,
            campaign_id=campaign_id,
            requested_only=bool(requested_only),
            q=q,
            include_text=True,
            limit=300,
        )
        campaigns = db.query(Campaign).filter(Campaign.archived_at.is_(None)).order_by(Campaign.id.desc()).all()
        ctx.update({
            "prompts": result.get("items", []),
            "prompt_total": result.get("total", 0),
            "stats": prompt_stats(db),
            "campaigns": campaigns,
            "source": source,
            "selected_campaign_id": campaign_id,
            "requested_only": bool(requested_only),
            "q": q or "",
        })
        return templates.TemplateResponse("prompts.html", ctx)
    finally:
        db.close()


@router.get("/numbers-page")
def numbers_page(request: Request):
    db = new_session()
    try:
        ctx = base_context(db, request, "numbers")
        numbers = db.query(DialerNumber).order_by(DialerNumber.id.desc()).all()
        ctx.update({"numbers": numbers})
        return templates.TemplateResponse("numbers.html", ctx)
    finally:
        db.close()


@router.get("/settings-page")
def settings_page(request: Request):
    db = new_session()
    try:
        ctx = base_context(db, request, "settings")
        campaigns = db.query(Campaign).filter(Campaign.archived_at.is_(None)).order_by(Campaign.id.desc()).limit(10).all()
        ctx.update({"campaigns": campaigns})
        return templates.TemplateResponse("settings.html", ctx)
    finally:
        db.close()


@router.get("/stop-list-page")
def stop_list_page(request: Request):
    db = new_session()
    try:
        ctx = base_context(db, request, "stop")
        items = db.query(StopList).order_by(StopList.id.desc()).all()
        ctx.update({"items": items})
        return templates.TemplateResponse("stop_list.html", ctx)
    finally:
        db.close()

