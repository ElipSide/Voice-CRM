from __future__ import annotations

import json
from functools import lru_cache
from typing import Any
from urllib.parse import quote_plus

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from config import settings
from utils.phone import normalize_phone
from utils.okved import okved_activity


def _build_url_from_parts() -> str | None:
    if not settings.DECLARERS_DB_HOST or not settings.DECLARERS_DB_NAME or not settings.DECLARERS_DB_USER:
        return None
    user = quote_plus(settings.DECLARERS_DB_USER)
    password = quote_plus(settings.DECLARERS_DB_PASSWORD or "")
    host = settings.DECLARERS_DB_HOST
    port = settings.DECLARERS_DB_PORT
    db_name = settings.DECLARERS_DB_NAME
    return f"postgresql+psycopg2://{user}:{password}@{host}:{port}/{db_name}"


def declarers_database_url() -> str | None:
    if settings.DECLARERS_DATABASE_URL and settings.DECLARERS_DATABASE_URL.strip():
        return settings.DECLARERS_DATABASE_URL.strip()
    return _build_url_from_parts()


@lru_cache(maxsize=1)
def get_declarers_engine() -> Engine | None:
    if not settings.DECLARERS_DB_ENABLED:
        return None
    url = declarers_database_url()
    if not url:
        return None
    return create_engine(url, pool_pre_ping=True, pool_recycle=1800)


def _json_value(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, (dict, list)):
        return value
    if isinstance(value, str):
        try:
            return json.loads(value)
        except Exception:
            return value
    return value


def _stringify(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, dict):
        preferred = [
            "short", "short_name", "name", "full", "full_name", "value", "text", "ru", "rus", "display", "title"
        ]
        for key in preferred:
            if key in value and value[key]:
                result = _stringify(value[key])
                if result:
                    return result
        parts = [_stringify(v) for v in value.values()]
        return ", ".join([p for p in parts if p][:3])
    if isinstance(value, list):
        parts = [_stringify(v) for v in value]
        return ", ".join([p for p in parts if p][:3])
    return str(value).strip()


def _walk(value: Any):
    if value is None:
        return
    if isinstance(value, dict):
        for item in value.values():
            yield from _walk(item)
    elif isinstance(value, list):
        for item in value:
            yield from _walk(item)
    else:
        yield value



def _find_key_value(value: Any, key_markers: tuple[str, ...]) -> str | None:
    """Find a readable value in nested JSON by key fragments."""
    value = _json_value(value)
    if isinstance(value, dict):
        for key, item in value.items():
            key_lower = str(key).lower()
            if any(marker in key_lower for marker in key_markers):
                result = _stringify(item)
                if result:
                    return result
        for item in value.values():
            result = _find_key_value(item, key_markers)
            if result:
                return result
    elif isinstance(value, list):
        for item in value:
            result = _find_key_value(item, key_markers)
            if result:
                return result
    return None


def extract_region(address: Any) -> str | None:
    """Extract region/subject from arbitrary address JSON."""
    address = _json_value(address)
    result = _find_key_value(address, (
        "region", "регион", "subject", "субъект", "area", "область", "край", "republic"
    ))
    if result:
        return result

    text_value = _stringify(address)
    if not text_value:
        return None
    # Fallback: use first meaningful address part.
    parts = [part.strip() for part in text_value.split(",") if part.strip()]
    return parts[0] if parts else text_value

def extract_phone(contacts: Any) -> str | None:
    contacts = _json_value(contacts)
    candidates: list[str] = []
    for item in _walk(contacts):
        raw = str(item or "").strip()
        if not raw:
            continue
        digits = "".join(ch for ch in raw if ch.isdigit())
        if len(digits) >= 10:
            candidates.append(digits)
    for candidate in candidates:
        normalized = normalize_phone(candidate)
        if normalized:
            return normalized
    return None


def declarer_to_dict(row: Any, full: bool = False) -> dict:
    mapping = row._mapping if hasattr(row, "_mapping") else row
    name_json = _json_value(mapping.get("name"))
    address_json = _json_value(mapping.get("address"))
    contacts_json = _json_value(mapping.get("contacts"))
    opf_json = _json_value(mapping.get("opf"))
    state_json = _json_value(mapping.get("state"))
    finance_json = _json_value(mapping.get("finance")) if "finance" in mapping else None
    executor_json = _json_value(mapping.get("executor")) if "executor" in mapping else None
    employees_json = _json_value(mapping.get("employees")) if "employees" in mapping else None

    item = {
        "id": mapping.get("id"),
        "name": _stringify(name_json) or f"Компания #{mapping.get('id')}",
        "inn": mapping.get("inn"),
        "region": extract_region(address_json),
        "ogrn": mapping.get("ogrn"),
        "phone": extract_phone(contacts_json),
        "address": _stringify(address_json),
        "okved": mapping.get("okved"),
        "activity": okved_activity(mapping.get("okved")),
        "opf": _stringify(opf_json),
        "state": _stringify(state_json),
        "source_table": mapping.get("source_table"),
        "branch_count": mapping.get("branch_count"),
        "branch_type": mapping.get("branch_type"),
        "applicant_type": mapping.get("applicant_type") if "applicant_type" in mapping else None,
        "bitrix_id": mapping.get("bitrix_id") if "bitrix_id" in mapping else None,
    }

    if full:
        item.update({
            "name_json": name_json,
            "address_json": address_json,
            "contacts": contacts_json,
            "finance": finance_json,
            "executor": executor_json,
            "employees": employees_json,
            "opf_json": opf_json,
            "state_json": state_json,
        })

    item["search_label"] = " · ".join([x for x in [item["name"], item.get("inn"), item.get("region")] if x])
    return item


def safe_table_name(value: str | None) -> str:
    raw = (value or "declarers").strip()
    allowed = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_\".")
    if not raw or any(ch not in allowed for ch in raw):
        return "declarers"
    return raw


def search_declarers(query: str | None = None, limit: int | None = 50, offset: int = 0) -> dict:
    engine = get_declarers_engine()
    if not engine:
        return {"ok": False, "items": [], "error": "Источник declarers не настроен. Заполните DECLARERS_* в .env."}

    if limit is None:
        final_limit = None
    else:
        final_limit = max(1, int(limit or 50))
    offset = max(0, int(offset or 0))
    table_name = safe_table_name(settings.DECLARERS_TABLE_NAME)
    q = (query or "").strip()
    params = {"offset": offset}
    if final_limit is not None:
        params["limit"] = final_limit

    where_sql = ""
    if q:
        params["q"] = f"%{q}%"
        where_sql = """
        WHERE inn ILIKE :q
           OR COALESCE(ogrn, '') ILIKE :q
           OR COALESCE(okved, '') ILIKE :q
           OR COALESCE(bitrix_id, '') ILIKE :q
           OR name::text ILIKE :q
           OR COALESCE(address::text, '') ILIKE :q
           OR COALESCE(contacts::text, '') ILIKE :q
        """

    limit_sql = "LIMIT :limit OFFSET :offset" if final_limit is not None else ""
    sql = text(f"""
        SELECT id, name, address, contacts, bitrix_id, okved, inn, ogrn, state, branch_count, branch_type, opf, source_table
        FROM {table_name}
        {where_sql}
        ORDER BY id DESC
        {limit_sql}
    """)

    try:
        with engine.connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return {"ok": True, "items": [declarer_to_dict(row) for row in rows], "error": None}
    except SQLAlchemyError as exc:
        return {"ok": False, "items": [], "error": str(exc)}


def get_declarer(declarer_id: int | str) -> dict | None:
    engine = get_declarers_engine()
    if not engine:
        return None
    table_name = safe_table_name(settings.DECLARERS_TABLE_NAME)
    sql = text(f"""
        SELECT id, name, address, contacts, finance, bitrix_id, okved, inn, executor, applicant_type,
               source_table, employees, ogrn, state, branch_count, branch_type, opf
        FROM {table_name}
        WHERE id = :id
        LIMIT 1
    """)
    try:
        with engine.connect() as conn:
            row = conn.execute(sql, {"id": int(declarer_id)}).first()
        return declarer_to_dict(row, full=True) if row else None
    except Exception:
        return None
