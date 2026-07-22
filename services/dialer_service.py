from __future__ import annotations

from datetime import datetime
from typing import Any

import httpx
from sqlalchemy.orm import Session

from config import settings
from db.models import CallTask, Lead, Campaign, Script


class DialerError(RuntimeError):
    pass


def build_url(path: str, base_url: str | None = None) -> str:
    if path.startswith("http://") or path.startswith("https://"):
        return path
    final_base = (base_url or settings.DIALER_BASE_URL).rstrip("/")
    return final_base + path


def build_status_url(path: str) -> str:
    base_url = settings.DIALER_STATUS_BASE_URL.strip() or settings.DIALER_BASE_URL
    return build_url(path, base_url=base_url)


def _headers() -> dict:
    headers = {}
    if settings.DIALER_API_KEY and settings.DIALER_API_KEY not in ["", "none", "change-me"]:
        headers["Authorization"] = f"Bearer {settings.DIALER_API_KEY}"
    return headers


def _clean_phone(value: str) -> str:
    return "".join(ch for ch in str(value or "") if ch.isdigit())


def build_prompt(task: CallTask) -> str:
    """Build prompt for the dialer from CRM data.

    Priority:
    1. task's own script (chosen when the task was added to the queue);
    2. campaign script prompt_text;
    3. task objective;
    4. default prompt from .env.
    """
    campaign: Campaign | None = task.campaign
    script: Script | None = task.script or (campaign.script if campaign else None)

    if script and script.prompt_text and script.prompt_text.strip():
        prompt = script.prompt_text.strip()
    elif task.objective and task.objective.strip():
        prompt = task.objective.strip()
    else:
        prompt = settings.DIALER_DEFAULT_PROMPT.strip()

    lead: Lead | None = task.lead
    if lead:
        context_parts = []
        if lead.company_name:
            context_parts.append(f"Компания/контрагент: {lead.company_name}")
        if lead.contact_name:
            context_parts.append(f"Контакт: {lead.contact_name}")
        if lead.region:
            context_parts.append(f"Регион: {lead.region}")
        if lead.equipment_interest:
            context_parts.append(f"Интересующее оборудование: {lead.equipment_interest}")

        if context_parts:
            prompt = prompt + "\n\nКонтекст CRM:\n" + "\n".join(f"- {item}" for item in context_parts)

    if task.info and task.info.strip():
        prompt = prompt + "\n\nДополнительная информация:\n" + task.info.strip()

    return prompt




def get_or_create_prompt_snapshot(db: Session, task: CallTask) -> str:
    """Build prompt once and persist the exact text used for a call task."""
    if task.prompt_snapshot_text and task.prompt_snapshot_text.strip():
        return task.prompt_snapshot_text

    prompt = build_prompt(task)
    task.prompt_snapshot_text = prompt
    db.add(task)
    db.commit()
    db.refresh(task)
    return prompt


def mark_prompt_requested(db: Session, task: CallTask) -> str:
    """Persist prompt access time and return saved prompt snapshot."""
    prompt = get_or_create_prompt_snapshot(db, task)
    task.prompt_requested_at = datetime.utcnow()
    db.add(task)
    db.commit()
    db.refresh(task)
    return prompt


def build_prompt_reference_payload(task: CallTask) -> dict:
    """Send only prompt id/url to the dialer, not the prompt text."""
    prompt_id = str(task.id)
    return {
        settings.DIALER_PROMPT_ID_FIELD: prompt_id,
        settings.DIALER_PROMPT_URL_FIELD: f"{settings.APP_BASE_URL.rstrip('/')}/api/dialer/prompts/{prompt_id}",
    }


def build_start_call_payload(db: Session, task: CallTask) -> dict:
    """Payload for dialer endpoint.

    Default mode does not send prompt text. It sends only:
      {"phone": "...", "prompt_id": "...", "prompt_url": "..."}

    Dialer then calls prompt_url to read the prompt from CRM. The prompt text
    is still snapshotted in DB before the call is sent.
    """
    prompt = get_or_create_prompt_snapshot(db, task)
    payload = {"phone": _clean_phone(task.phone)}
    # Dialer requires prompt_id + prompt_url references and an info object on every call.
    payload.update(build_prompt_reference_payload(task))
    payload["info"] = task.info_vars or {}
    if settings.DIALER_SEND_PROMPT_TEXT:
        payload[settings.DIALER_PROMPT_FIELD] = prompt
    return payload


def build_extended_start_call_payload(db: Session, task: CallTask) -> dict:
    """Extended payload for a dialer that accepts CRM metadata."""
    prompt = get_or_create_prompt_snapshot(db, task)
    lead: Lead = task.lead
    campaign: Campaign = task.campaign
    script: Script | None = campaign.script
    script_id = f"script_{script.id}" if script else None
    variables = {
        "equipment_type": lead.equipment_interest,
        "company_name": lead.company_name,
        "contact_name": lead.contact_name,
        "region": lead.region,
    }
    return {
        "external_task_id": str(task.id),
        "campaign_id": str(task.campaign_id),
        "lead_id": str(task.lead_id),
        "phone": _clean_phone(task.phone),
        # Dialer requires prompt_id + prompt_url on every call; prompt text is optional on top.
        **build_prompt_reference_payload(task),
        **({settings.DIALER_PROMPT_FIELD: prompt} if settings.DIALER_SEND_PROMPT_TEXT else {}),
        "info": task.info_vars or {},
        "contact_name": lead.contact_name,
        "company_name": lead.company_name,
        "objective": task.objective,
        "script": {
            "script_id": script_id,
            "prompt_text": prompt if (script and settings.DIALER_SEND_PROMPT_TEXT) else None,
            "variables": variables,
        },
        "callback_url": f"{settings.APP_BASE_URL.rstrip('/')}/api/dialer/webhook",
    }


def _status_list(value: str) -> set[str]:
    return {item.strip().lower() for item in value.split(",") if item.strip()}


def _extract_status(payload: Any) -> str:
    if isinstance(payload, dict):
        for key in ("status", "state", "dialer_status", "result"):
            if payload.get(key) is not None:
                return str(payload.get(key)).strip().lower()
    return str(payload).strip().strip('"').lower()


def _read_status_url(url: str) -> tuple[Any, str]:
    with httpx.Client(timeout=settings.DIALER_TIMEOUT_SECONDS) as client:
        response = client.get(url, headers=_headers())
        response.raise_for_status()
        content_type = response.headers.get("content-type", "")
        payload = response.json() if "application/json" in content_type else response.text
        return payload, url


def get_dialer_status() -> dict:
    """Read dialer availability before starting a call.

    Primary status URL is DIALER_STATUS_PATH. If it returns 404, CRM tries
    DIALER_STATUS_FALLBACK_PATH. This protects us from accidental config like
    /routing/voice_bot/status while the real endpoint is /routing/icall/status.
    """
    primary_url = build_status_url(settings.DIALER_STATUS_PATH)
    fallback_path = getattr(settings, "DIALER_STATUS_FALLBACK_PATH", "")
    fallback_url = build_status_url(fallback_path) if fallback_path else ""

    try:
        payload, used_url = _read_status_url(primary_url)
    except httpx.HTTPStatusError as exc:
        status_code = exc.response.status_code if exc.response is not None else None
        if status_code == 404 and fallback_url and fallback_url != primary_url:
            try:
                payload, used_url = _read_status_url(fallback_url)
            except Exception as fallback_exc:
                raise DialerError(f"Dialer status check failed: {fallback_exc}") from fallback_exc
        else:
            raise DialerError(f"Dialer status check failed: {exc}") from exc
    except Exception as exc:
        raise DialerError(f"Dialer status check failed: {exc}") from exc

    state = _extract_status(payload)
    free_statuses = _status_list(settings.DIALER_FREE_STATUSES)
    busy_statuses = _status_list(settings.DIALER_BUSY_STATUSES)

    if state in free_statuses:
        availability = "free"
    elif state in busy_statuses:
        availability = "busy"
    else:
        availability = "unknown"

    return {
        "state": state,
        "availability": availability,
        "raw": payload,
        "url": used_url,
    }


def is_dialer_free() -> bool:
    return get_dialer_status()["availability"] == "free"


def start_call(db: Session, task: CallTask) -> dict:
    url = build_url(settings.DIALER_START_CALL_PATH)
    payload = build_extended_start_call_payload(db, task) if settings.DIALER_SEND_EXTENDED_PAYLOAD else build_start_call_payload(db, task)

    try:
        with httpx.Client(timeout=settings.DIALER_TIMEOUT_SECONDS) as client:
            response = client.post(url, json=payload, headers=_headers())
            response.raise_for_status()
            data = response.json()
    except httpx.HTTPStatusError as exc:
        body = exc.response.text if exc.response is not None else ""
        raise DialerError(
            f"Dialer start_call failed: {exc}. Sent payload: {payload}. Response body: {body}"
        ) from exc
    except Exception as exc:
        raise DialerError(f"Dialer start_call failed: {exc}") from exc

    status = str(data.get("status", "")).lower()
    # The current voice-bot endpoint returns: {"status":"calling","uuid":"<phone_or_call_id>"}.
    # "success" is also supported for backward compatibility.
    accepted_statuses = {"success", "calling", "accepted", "started"}
    if data.get("success") is False or (status and status not in accepted_statuses):
        raise DialerError(f"Dialer rejected call: {data}")
    if data.get("uuid") and not data.get("dialer_call_id"):
        data["dialer_call_id"] = data["uuid"]
    return data


def cancel_call(call_id: str) -> dict:
    path = settings.DIALER_CANCEL_CALL_PATH.format(call_id=call_id)
    url = build_url(path)
    with httpx.Client(timeout=settings.DIALER_TIMEOUT_SECONDS) as client:
        response = client.post(url, headers=_headers())
        response.raise_for_status()
        return response.json()


def get_call_status(call_id: str) -> dict:
    path = settings.DIALER_STATUS_PATH.format(call_id=call_id)
    url = build_status_url(path)
    with httpx.Client(timeout=settings.DIALER_TIMEOUT_SECONDS) as client:
        response = client.get(url, headers=_headers())
        response.raise_for_status()
        return response.json()
