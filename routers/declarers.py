from fastapi import APIRouter, Query

from services.declarer_service import search_declarers, get_declarer

router = APIRouter()


@router.get("/search", summary="Найти компании в declarers")
def search(
    q: str | None = Query(default=None),
    limit: int | None = Query(default=None, ge=1, le=100000),
    offset: int = Query(default=0, ge=0),
    all_items: bool = Query(default=False, alias="all"),
):
    # all=true intentionally loads the full list from declarers.
    effective_limit = None if all_items else (limit or 100)
    return search_declarers(q, limit=effective_limit, offset=offset)


@router.get("/{declarer_id}", summary="Получить полную карточку компании declarers")
def detail(declarer_id: int):
    item = get_declarer(declarer_id)
    if not item:
        return {"ok": False, "item": None, "error": "Компания не найдена или источник не настроен"}
    return {"ok": True, "item": item}
