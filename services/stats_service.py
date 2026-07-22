from datetime import datetime, timedelta
from sqlalchemy.orm import Session
from sqlalchemy import func

from db.models import Campaign, Lead, CallTask, CallAttempt, CallResult, TaskStatus, AttemptStatus, LeadStatus
from utils.datetime import utc_naive_to_local


QUEUE_STATUSES = [
    TaskStatus.created.value,
    TaskStatus.scheduled.value,
    TaskStatus.queued.value,
    TaskStatus.retry_scheduled.value,
]

# Исходы попыток, которые показываем в разбивке (порядок = порядок вывода).
OUTCOME_ORDER = ["answered", "no_answer", "busy", "voicemail", "rejected", "short_call", "failed"]
OUTCOME_COLOR = {
    "answered": "var(--green)",
    "no_answer": "var(--amber)",
    "busy": "var(--amber)",
    "voicemail": "var(--blue)",
    "rejected": "var(--red)",
    "short_call": "var(--purple)",
    "failed": "var(--red)",
    "other": "var(--text3)",
}

# interest_level от AI, который считаем «заинтересован».
POSITIVE_INTEREST = {"hot", "warm", "high", "medium", "interested", "горячий", "тёплый", "теплый"}


def _fmt_duration(seconds) -> str:
    seconds = int(seconds or 0)
    if seconds <= 0:
        return "0с"
    hours, rem = divmod(seconds, 3600)
    minutes, secs = divmod(rem, 60)
    parts = []
    if hours:
        parts.append(f"{hours}ч")
    if minutes:
        parts.append(f"{minutes}м")
    if secs and not hours:
        parts.append(f"{secs}с")
    return " ".join(parts) or "0с"


def _pct(part, whole) -> float:
    return round(part / whole * 100, 1) if whole else 0


def _scaled_bars(rows, key_calls="calls", key_done="done", max_px=120):
    peak = max([r[key_calls] for r in rows] + [1])
    for row in rows:
        row["calls_h"] = max(4, int(row[key_calls] / peak * max_px)) if row[key_calls] else 4
        row["done_h"] = max(4, int(row[key_done] / peak * max_px)) if row[key_done] else 4
    return rows


def _hourly(local_attempts):
    result = []
    for hour in range(8, 20):
        calls = [a for local_dt, a in local_attempts if local_dt.hour == hour]
        done = [a for a in calls if a.status == AttemptStatus.answered.value]
        result.append({"hour": hour, "calls": len(calls), "done": len(done)})
    return _scaled_bars(result)


def _daily(local_attempts, start_day, end_day):
    if start_day == end_day:
        return []
    days = []
    cursor = start_day
    while cursor <= end_day and len(days) <= 92:
        day_attempts = [a for local_dt, a in local_attempts if local_dt.date() == cursor]
        done = [a for a in day_attempts if a.status == AttemptStatus.answered.value]
        days.append({
            "label": cursor.strftime("%d.%m"),
            "calls": len(day_attempts),
            "done": len(done),
        })
        cursor += timedelta(days=1)
    return _scaled_bars(days)


def dashboard_stats(db: Session, period_start: datetime | None = None, period_end: datetime | None = None) -> dict:
    """Comprehensive dashboard statistics for a UTC period (end exclusive)."""
    if period_start is None:
        period_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)

    # --- Период: попытки звонков (одна выборка, всё остальное считаем в Python) ---
    aq = db.query(
        CallAttempt.status, CallAttempt.duration_sec, CallAttempt.created_at, CallAttempt.campaign_id
    ).filter(CallAttempt.created_at >= period_start)
    if period_end is not None:
        aq = aq.filter(CallAttempt.created_at < period_end)
    attempts = aq.all()
    local_attempts = [(utc_naive_to_local(a.created_at), a) for a in attempts if a.created_at]

    calls = len(attempts)
    answered = sum(1 for a in attempts if a.status == AttemptStatus.answered.value)
    answer_rate = _pct(answered, calls)
    answered_durations = [int(a.duration_sec) for a in attempts if a.status == AttemptStatus.answered.value and a.duration_sec]
    total_talk = sum(int(a.duration_sec or 0) for a in attempts)
    avg_duration = round(sum(answered_durations) / len(answered_durations)) if answered_durations else 0

    # Разбивка по исходам
    outcome_counts: dict[str, int] = {}
    for a in attempts:
        outcome_counts[a.status] = outcome_counts.get(a.status, 0) + 1
    other = sum(v for k, v in outcome_counts.items() if k not in OUTCOME_ORDER)
    outcomes = []
    for status in OUTCOME_ORDER:
        count = outcome_counts.get(status, 0)
        if count:
            outcomes.append({"status": status, "count": count, "pct": _pct(count, calls), "color": OUTCOME_COLOR[status]})
    if other:
        outcomes.append({"status": "other", "count": other, "pct": _pct(other, calls), "color": OUTCOME_COLOR["other"]})

    # --- Период: результаты (квалификация) ---
    rq = db.query(CallResult.interest_level, CallResult.qualification_score, CallResult.created_at).filter(
        CallResult.created_at >= period_start
    )
    if period_end is not None:
        rq = rq.filter(CallResult.created_at < period_end)
    results = rq.all()
    qualified = len(results)
    interested = sum(1 for r in results if (r.interest_level or "").strip().lower() in POSITIVE_INTEREST)
    scores = [r.qualification_score for r in results if r.qualification_score is not None]
    avg_score = round(sum(scores) / len(scores)) if scores else 0
    conversion = _pct(interested, answered)

    interest_counts: dict[str, int] = {}
    for r in results:
        level = (r.interest_level or "не указан").strip() or "не указан"
        interest_counts[level] = interest_counts.get(level, 0) + 1
    interest = sorted(({"level": k, "count": v} for k, v in interest_counts.items()), key=lambda x: -x["count"])

    # --- Воронка ---
    funnel = [
        {"label": "Звонков совершено", "count": calls, "pct": 100 if calls else 0, "color": "var(--blue)"},
        {"label": "Дозвонились", "count": answered, "pct": round(_pct(answered, calls)), "color": "var(--green)"},
        {"label": "Получен результат", "count": qualified, "pct": round(_pct(qualified, calls)), "color": "var(--purple)"},
        {"label": "Заинтересованы", "count": interested, "pct": round(_pct(interested, calls)), "color": "var(--amber)"},
    ]

    # --- Графики (в локальном поясе) ---
    hourly = _hourly(local_attempts)
    start_day = utc_naive_to_local(period_start).date()
    last_moment = period_end - timedelta(seconds=1) if period_end else period_start
    end_day = utc_naive_to_local(last_moment).date()
    daily = _daily(local_attempts, start_day, end_day)

    # --- Топ групп обзвона за период ---
    camp_agg: dict[int, dict] = {}
    for a in attempts:
        entry = camp_agg.setdefault(a.campaign_id, {"calls": 0, "answered": 0})
        entry["calls"] += 1
        if a.status == AttemptStatus.answered.value:
            entry["answered"] += 1
    top_ids = sorted(camp_agg, key=lambda cid: -camp_agg[cid]["calls"])[:6]
    names = dict(db.query(Campaign.id, Campaign.name).filter(Campaign.id.in_(top_ids)).all()) if top_ids else {}
    top_campaigns = [{
        "name": names.get(cid, f"Группа #{cid}"),
        "calls": camp_agg[cid]["calls"],
        "answered": camp_agg[cid]["answered"],
        "rate": round(_pct(camp_agg[cid]["answered"], camp_agg[cid]["calls"])),
    } for cid in top_ids]

    # --- Текущее состояние (не зависит от периода) ---
    queue_rows = dict(
        db.query(CallTask.status, func.count(CallTask.id)).filter(CallTask.status.in_(QUEUE_STATUSES)).group_by(CallTask.status).all()
    )
    queue_count = sum(queue_rows.values())
    queue_breakdown = [{"status": s, "count": queue_rows[s]} for s in QUEUE_STATUSES if queue_rows.get(s)]

    lead_rows = dict(db.query(Lead.status, func.count(Lead.id)).group_by(Lead.status).all())
    total_leads = sum(lead_rows.values())
    lead_status = sorted(({"status": k, "count": v} for k, v in lead_rows.items()), key=lambda x: -x["count"])
    hot = lead_rows.get(LeadStatus.hot.value, 0)
    transferred = lead_rows.get(LeadStatus.transferred_to_manager.value, 0)
    active_campaigns = db.query(func.count(Campaign.id)).filter(
        Campaign.status == "active", Campaign.archived_at.is_(None)
    ).scalar() or 0

    return {
        # KPI за период
        "calls": calls,
        "answered": answered,
        "answer_rate": answer_rate,
        "avg_duration": avg_duration,
        "avg_duration_fmt": _fmt_duration(avg_duration),
        "total_talk_fmt": _fmt_duration(total_talk),
        "qualified": qualified,
        "interested": interested,
        "conversion": conversion,
        "avg_score": avg_score,
        # разбивки
        "outcomes": outcomes,
        "funnel": funnel,
        "interest": interest,
        "hourly": hourly,
        "daily": daily,
        "top_campaigns": top_campaigns,
        # текущее состояние
        "queue_count": queue_count,
        "queue_breakdown": queue_breakdown,
        "lead_status": lead_status,
        "total_leads": total_leads,
        "hot_leads": hot,
        "transferred": transferred,
        "active_campaigns": active_campaigns,
    }
