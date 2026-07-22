from __future__ import annotations

import asyncio
import uuid
from datetime import datetime
from fastapi import BackgroundTasks, FastAPI
from pydantic import BaseModel
import httpx

app = FastAPI(title="Mock Dialer")


class StartCallRequest(BaseModel):
    # Minimal production-compatible payload
    phone: str
    # Current CRM payload: prompt reference + info variables
    prompt_id: str | None = None
    prompt_url: str | None = None
    info: dict | None = None
    # Optional fields for extended local tests
    external_task_id: str | None = None
    campaign_id: str | None = None
    lead_id: str | None = None
    contact_name: str | None = None
    company_name: str | None = None
    objective: str | None = None
    script: dict | None = None
    callback_url: str | None = None


async def send_finished_webhook(payload: StartCallRequest, call_id: str):
    if not payload.callback_url or not payload.external_task_id:
        return
    await asyncio.sleep(3)
    status = "answered"
    if payload.phone.endswith("1"):
        status = "answered"
    elif payload.phone.endswith("2"):
        status = "no_answer"
    elif payload.phone.endswith("3"):
        status = "busy"
    elif payload.phone.endswith("4"):
        status = "do_not_call"

    body = {
        "event": "call.finished",
        "external_task_id": payload.external_task_id,
        "dialer_call_id": call_id,
        "lead_id": payload.lead_id,
        "phone": payload.phone,
        "status": status,
        "duration_sec": 184 if status == "answered" else 0,
        "started_at": datetime.utcnow().isoformat(),
        "ended_at": datetime.utcnow().isoformat(),
        "recording_url": f"https://mock-dialer.local/records/{call_id}.mp3" if status == "answered" else None,
        "transcript": "Здравствуйте, предлагаем оборудование. Клиент просит коммерческое предложение." if status == "answered" else None,
        "summary": "Клиент заинтересован, просит КП и условия лизинга." if status == "answered" else None,
        "extracted": {
            "interest_level": "hot",
            "equipment_type": (payload.script or {}).get("variables", {}).get("equipment_type") or "оборудование",
            "budget": "3-5 млн",
            "purchase_timeline": "лето",
            "decision_maker_name": payload.contact_name or "Александр",
            "decision_maker_role": "директор",
            "objections": ["дорого", "нужен лизинг"],
            "next_action": "manager_call",
            "qualification_score": 86,
        } if status == "answered" else {},
    }
    async with httpx.AsyncClient(timeout=20) as client:
        try:
            await client.post(payload.callback_url, json=body)
        except Exception as exc:
            print(f"Webhook delivery failed: {exc}")


@app.post("/routing/voice_bot/start_call")
@app.post("/routing/icall/make_call")
@app.post("/api/calls/start")
async def start_call(data: StartCallRequest, background_tasks: BackgroundTasks):
    call_id = f"mock_{uuid.uuid4().hex[:12]}"
    background_tasks.add_task(send_finished_webhook, data, call_id)
    # Production voice_bot endpoint answers {"status": "calling", "uuid": ...};
    # "success" is kept for the legacy paths.
    return {"status": "calling", "uuid": call_id, "phone": data.phone, "call_id": call_id}


@app.post("/api/calls/{call_id}/cancel")
async def cancel_call(call_id: str):
    return {"success": True, "call_id": call_id, "status": "cancelled"}


@app.get("/api/calls/{call_id}")
async def get_call(call_id: str):
    return {"success": True, "call_id": call_id, "status": "finished"}
