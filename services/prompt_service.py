from __future__ import annotations

"""Prompts used in dialer requests.

The CRM never sends ad-hoc prompts. For every call it builds a prompt and saves
the exact text as a snapshot:

  - call_tasks.prompt_snapshot_text  -> the prompt built for a call task.
    call_tasks.prompt_requested_at    -> when the dialer actually fetched it via
                                         GET /api/dialer/prompts/{id}.
  - call_attempts.prompt_snapshot_text -> the prompt frozen on a concrete attempt.

So "all prompts used in requests" = the prompt snapshots stored on call_tasks
(optionally only those the dialer really requested) and on call_attempts. The
source templates live in scripts.prompt_text.

This module aggregates those snapshots for the API and the web page.
"""

from hashlib import sha1
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from db.models import CallTask, CallAttempt, Campaign, Lead, Script


def _lead_title(lead: Lead | None) -> str | None:
    if not lead:
        return None
    return lead.company_name or lead.contact_name or f"Лид #{lead.id}"


def _prompt_hash(text: str | None) -> str | None:
    if not text:
        return None
    return sha1(text.strip().encode("utf-8")).hexdigest()


def _task_to_dict(task: CallTask, *, include_text: bool = True) -> dict[str, Any]:
    text = task.prompt_snapshot_text
    data: dict[str, Any] = {
        "source": "task",
        "task_id": task.id,
        "campaign_id": task.campaign_id,
        "lead_id": task.lead_id,
        "lead_title": _lead_title(task.lead),
        "phone": task.phone,
        "status": task.status,
        "objective": task.objective,
        "prompt_hash": _prompt_hash(text),
        "prompt_length": len(text or ""),
        "requested_by_dialer": task.prompt_requested_at is not None,
        "prompt_requested_at": task.prompt_requested_at,
        "created_at": task.created_at,
        "updated_at": task.updated_at,
    }
    if include_text:
        data["prompt"] = text
    return data


def _attempt_to_dict(attempt: CallAttempt, *, include_text: bool = True) -> dict[str, Any]:
    text = attempt.prompt_snapshot_text
    data: dict[str, Any] = {
        "source": "attempt",
        "attempt_id": attempt.id,
        "attempt_number": attempt.attempt_number,
        "task_id": attempt.task_id,
        "campaign_id": attempt.campaign_id,
        "lead_id": attempt.lead_id,
        "lead_title": _lead_title(attempt.lead),
        "phone": attempt.lead.phone if attempt.lead else None,
        "status": attempt.status,
        "dialer_call_id": attempt.dialer_call_id,
        "prompt_hash": _prompt_hash(text),
        "prompt_length": len(text or ""),
        "created_at": attempt.created_at,
    }
    if include_text:
        data["prompt"] = text
    return data


def list_request_prompts(
    db: Session,
    *,
    source: str = "task",
    campaign_id: int | None = None,
    requested_only: bool = False,
    q: str | None = None,
    include_text: bool = True,
    limit: int = 200,
    offset: int = 0,
) -> dict[str, Any]:
    """List individual prompt snapshots used in dialer requests.

    source: "task" (default) or "attempt".
    requested_only: keep only tasks the dialer actually fetched (task source only).
    q: case-insensitive substring filter over the prompt text.
    """
    if source == "attempt":
        query = db.query(CallAttempt).filter(
            CallAttempt.prompt_snapshot_text.isnot(None),
            func.length(func.trim(CallAttempt.prompt_snapshot_text)) > 0,
        )
        if campaign_id:
            query = query.filter(CallAttempt.campaign_id == campaign_id)
        if q and q.strip():
            query = query.filter(CallAttempt.prompt_snapshot_text.ilike(f"%{q.strip()}%"))
        total = query.count()
        rows = query.order_by(CallAttempt.id.desc()).offset(offset).limit(limit).all()
        items = [_attempt_to_dict(row, include_text=include_text) for row in rows]
    else:
        query = db.query(CallTask).filter(
            CallTask.prompt_snapshot_text.isnot(None),
            func.length(func.trim(CallTask.prompt_snapshot_text)) > 0,
        )
        if campaign_id:
            query = query.filter(CallTask.campaign_id == campaign_id)
        if requested_only:
            query = query.filter(CallTask.prompt_requested_at.isnot(None))
        if q and q.strip():
            query = query.filter(CallTask.prompt_snapshot_text.ilike(f"%{q.strip()}%"))
        total = query.count()
        rows = query.order_by(CallTask.id.desc()).offset(offset).limit(limit).all()
        items = [_task_to_dict(row, include_text=include_text) for row in rows]

    return {
        "ok": True,
        "source": source,
        "total": total,
        "count": len(items),
        "limit": limit,
        "offset": offset,
        "items": items,
    }


def list_unique_prompts(
    db: Session,
    *,
    source: str = "task",
    campaign_id: int | None = None,
    requested_only: bool = False,
) -> dict[str, Any]:
    """Deduplicate prompt snapshots by exact text, with usage counts.

    Useful to answer "which distinct prompts were actually used in requests".
    """
    model = CallAttempt if source == "attempt" else CallTask
    query = db.query(model).filter(
        model.prompt_snapshot_text.isnot(None),
        func.length(func.trim(model.prompt_snapshot_text)) > 0,
    )
    if campaign_id:
        query = query.filter(model.campaign_id == campaign_id)
    if source != "attempt" and requested_only:
        query = query.filter(model.prompt_requested_at.isnot(None))

    grouped: dict[str, dict[str, Any]] = {}
    for row in query.order_by(model.id.desc()).all():
        text = (row.prompt_snapshot_text or "").strip()
        if not text:
            continue
        key = _prompt_hash(text)
        bucket = grouped.get(key)
        if not bucket:
            bucket = {
                "prompt_hash": key,
                "prompt": text,
                "prompt_length": len(text),
                "usage_count": 0,
                "campaign_ids": set(),
                "first_used_at": row.created_at,
                "last_used_at": row.created_at,
            }
            grouped[key] = bucket
        bucket["usage_count"] += 1
        if row.campaign_id:
            bucket["campaign_ids"].add(row.campaign_id)
        if row.created_at:
            if not bucket["first_used_at"] or row.created_at < bucket["first_used_at"]:
                bucket["first_used_at"] = row.created_at
            if not bucket["last_used_at"] or row.created_at > bucket["last_used_at"]:
                bucket["last_used_at"] = row.created_at

    items = sorted(grouped.values(), key=lambda item: item["usage_count"], reverse=True)
    for item in items:
        item["campaign_ids"] = sorted(item.pop("campaign_ids"))

    return {
        "ok": True,
        "source": source,
        "unique_count": len(items),
        "items": items,
    }


def get_task_prompt(db: Session, task_id: int) -> dict[str, Any]:
    task = db.query(CallTask).filter(CallTask.id == task_id).first()
    if not task:
        return {"ok": False, "reason": "task_not_found", "task_id": task_id}
    data = _task_to_dict(task, include_text=True)
    data["ok"] = True
    return data


def prompt_stats(db: Session) -> dict[str, Any]:
    """Summary counters for the prompts page header."""
    task_total = db.query(func.count(CallTask.id)).filter(
        CallTask.prompt_snapshot_text.isnot(None),
        func.length(func.trim(CallTask.prompt_snapshot_text)) > 0,
    ).scalar() or 0
    task_requested = db.query(func.count(CallTask.id)).filter(
        CallTask.prompt_requested_at.isnot(None),
    ).scalar() or 0
    attempt_total = db.query(func.count(CallAttempt.id)).filter(
        CallAttempt.prompt_snapshot_text.isnot(None),
        func.length(func.trim(CallAttempt.prompt_snapshot_text)) > 0,
    ).scalar() or 0
    scripts_total = db.query(func.count(Script.id)).scalar() or 0

    unique_tasks = list_unique_prompts(db, source="task")["unique_count"]

    return {
        "ok": True,
        "task_prompts": task_total,
        "task_prompts_requested": task_requested,
        "attempt_prompts": attempt_total,
        "unique_task_prompts": unique_tasks,
        "script_templates": scripts_total,
    }
