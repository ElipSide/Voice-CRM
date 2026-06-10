from fastapi import APIRouter, Request, Depends
from schemas.dialer import DialerWebhook, DialerConversationResult
from tasks.result_tasks import process_call_result_task
from sqlalchemy.orm import Session
from db.session import get_db
from services.result_service import process_conversation_result_by_uuid
from services.dialer_service import mark_prompt_requested
from db.models import CallTask

router = APIRouter()


@router.post("/webhook")
async def dialer_webhook(data: DialerWebhook, request: Request):
    payload = data.model_dump()
    # Можно проверить подпись webhook-а через заголовок, например X-Webhook-Secret.
    process_call_result_task.delay(payload)
    return {"ok": True, "accepted": True}



@router.post("/conversation-result", summary="Принять финальный результат разговора от звонилки")
async def dialer_conversation_result(data: DialerConversationResult, db: Session = Depends(get_db)):
    """Receive final result from voice bot.

    Public URL:
      https://csort-news.ru/crm_call/api/dialer/conversation-result

    Example:
      {"phone":"+79130900490","uuid":"","status":"no_answer"}
    """
    payload = data.model_dump()
    result = process_conversation_result_by_uuid(db, payload)
    return {"ok": bool(result.get("ok")), "accepted": bool(result.get("ok")), "result": result}


@router.post("/result", summary="Alias: принять финальный результат разговора")
async def dialer_result_alias(data: DialerConversationResult, db: Session = Depends(get_db)):
    """Alias for /conversation-result."""
    payload = data.model_dump()
    result = process_conversation_result_by_uuid(db, payload)
    return {"ok": bool(result.get("ok")), "accepted": bool(result.get("ok")), "result": result}



@router.get("/prompts/{prompt_id}", summary="Отдать промпт звонка по ID")
async def dialer_prompt(prompt_id: int, db: Session = Depends(get_db)):
    """Return prompt text by id for the voice bot.

    Start-call payload contains only prompt_id/prompt_url. The dialer calls this
    endpoint before speaking, so prompts stay stored only in CRM.
    """
    task = db.query(CallTask).filter(CallTask.id == prompt_id).first()
    if not task:
        return {"ok": False, "reason": "prompt_task_not_found", "prompt_id": str(prompt_id)}
    prompt = mark_prompt_requested(db, task)
    return {
        "ok": True,
        "prompt_id": str(task.id),
        "phone": task.phone,
        "prompt": prompt,
    }


@router.get("/prompt/{prompt_id}", summary="Alias: отдать промпт звонка по ID")
async def dialer_prompt_alias(prompt_id: int, db: Session = Depends(get_db)):
    return await dialer_prompt(prompt_id, db)
