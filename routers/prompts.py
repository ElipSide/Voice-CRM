from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from db.session import get_db
from services.prompt_service import (
    list_request_prompts,
    list_unique_prompts,
    get_task_prompt,
    prompt_stats,
)

router = APIRouter()


@router.get("", summary="Список промптов, использованных в запросах звонилки")
def list_prompts(
    source: str = Query("task", pattern="^(task|attempt)$", description="Источник снапшота: task или attempt"),
    campaign_id: int | None = Query(None, description="Фильтр по группе обзвона"),
    requested_only: bool = Query(False, description="Только промпты, реально запрошенные звонилкой (для source=task)"),
    q: str | None = Query(None, description="Поиск подстроки в тексте промпта"),
    include_text: bool = Query(True, description="Включать полный текст промпта в ответ"),
    limit: int = Query(200, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    """Все промпты, которые CRM сформировала и сохранила для звонков.

    Каждый звонок снапшотит точный текст промпта в `call_tasks.prompt_snapshot_text`
    (и в `call_attempts.prompt_snapshot_text` для конкретных попыток). Этот endpoint
    возвращает эти снапшоты вместе с метаданными: группа обзвона, лид, телефон, статус и
    факт запроса промпта звонилкой.
    """
    return list_request_prompts(
        db,
        source=source,
        campaign_id=campaign_id,
        requested_only=requested_only,
        q=q,
        include_text=include_text,
        limit=limit,
        offset=offset,
    )


@router.get("/unique", summary="Уникальные тексты промптов с количеством использований")
def unique_prompts(
    source: str = Query("task", pattern="^(task|attempt)$"),
    campaign_id: int | None = Query(None),
    requested_only: bool = Query(False),
    db: Session = Depends(get_db),
):
    """Дедупликация снапшотов по точному тексту с подсчётом использований."""
    return list_unique_prompts(
        db,
        source=source,
        campaign_id=campaign_id,
        requested_only=requested_only,
    )


@router.get("/stats", summary="Сводка по промптам")
def prompts_stats(db: Session = Depends(get_db)):
    """Счётчики для шапки страницы промптов."""
    return prompt_stats(db)


@router.get("/{task_id}", summary="Промпт конкретной задачи звонка")
def task_prompt(task_id: int, db: Session = Depends(get_db)):
    """Полный текст промпта по id задачи (call_tasks.id == prompt_id)."""
    return get_task_prompt(db, task_id)
