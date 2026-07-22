"""Разбор CSV со списком компаний для массовой постановки в очередь.

Колонки определяются автоматически по названиям заголовков, поэтому подходят
выгрузки разного формата. Всё, что не распознано как телефон/компания/регион и
т.п., попадает в extras — и дальше уходит в промпт и в данные для звонилки.
"""
from __future__ import annotations

import csv
import io
import re

from utils.phone import normalize_phone, is_valid_phone


# Алиасы заголовков (в нижнем регистре). Первое совпадение выигрывает.
ALIASES: dict[str, set[str]] = {
    "phone": {"телефон", "телефоны", "тел", "номер", "номера", "phone", "phones"},
    "company": {"компания", "наименование", "организация", "контрагент", "название", "company", "name"},
    "inn": {"инн", "inn"},
    "region": {"регион", "область", "край", "region"},
    "email": {"email", "e-mail", "почта", "mail"},
    "address": {"адрес", "address"},
    "contact": {"контакт", "фио", "контактное лицо", "contact"},
}

MAX_INFO_CHARS = 900
MAX_VAR_CHARS = 200


def _unwrap(value: str | None) -> str:
    """Снять Excel-обёртку ="значение" и лишние кавычки."""
    text = (value or "").strip()
    match = re.match(r'^="?(.*?)"?$', text, re.S)
    if match:
        text = match.group(1)
    return text.strip().strip('"').strip()


def _detect_columns(headers: list[str]) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for header in headers or []:
        key = (header or "").strip().lower()
        if not key:
            continue
        for field, names in ALIASES.items():
            if field in mapping:
                continue
            if key in names or any(key.startswith(name) for name in names):
                mapping[field] = header
                break
    return mapping


def _split_phones(raw: str) -> list[str]:
    phones: list[str] = []
    for chunk in re.split(r"[;,/\n]", raw or ""):
        phone = normalize_phone(chunk)
        if phone and is_valid_phone(phone) and phone not in phones:
            phones.append(phone)
    return phones


def parse_companies_csv(content: bytes) -> dict:
    """bytes CSV -> {headers, mapping, delimiter, records}."""
    text = content.decode("utf-8-sig", errors="replace")
    sample = text[:5000]
    delimiter = ";" if sample.count(";") >= sample.count(",") else ","

    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    headers = [h for h in (reader.fieldnames or []) if h]
    mapping = _detect_columns(headers)
    mapped_headers = set(mapping.values())

    records = []
    for raw_row in reader:
        row = {key: _unwrap(value) for key, value in raw_row.items() if key}
        if not any(row.values()):
            continue
        records.append({
            "company": row.get(mapping.get("company", ""), ""),
            "phones": _split_phones(row.get(mapping.get("phone", ""), "")),
            "region": row.get(mapping.get("region", ""), ""),
            "inn": row.get(mapping.get("inn", ""), ""),
            "email": row.get(mapping.get("email", ""), ""),
            "address": row.get(mapping.get("address", ""), ""),
            "contact": row.get(mapping.get("contact", ""), ""),
            # Прочие колонки файла — контекст для промпта и переменные для бота.
            "extras": {k: v for k, v in row.items() if k not in mapped_headers and v},
        })
    return {"headers": headers, "mapping": mapping, "delimiter": delimiter, "records": records}


def _is_noise(value: str) -> bool:
    """Ссылки и слишком длинные значения боту в разговоре не нужны."""
    text = (value or "").strip()
    return text.lower().startswith(("http://", "https://", "www.")) or len(text) > 300


def build_info_text(record: dict) -> str | None:
    """Текстовый блок «Дополнительная информация» для промпта."""
    parts = []
    if record.get("region"):
        parts.append(f"Регион: {record['region']}")
    for key, value in (record.get("extras") or {}).items():
        if _is_noise(value):
            continue
        parts.append(f"{key}: {value}")
    if not parts:
        return None
    text = ". ".join(parts)
    return text[:MAX_INFO_CHARS]


def build_info_vars(record: dict) -> dict:
    """Пары ключ→значение, которые уходят звонилке в объекте info."""
    data: dict[str, str] = {}
    if record.get("company"):
        data["company"] = record["company"][:MAX_VAR_CHARS]
    if record.get("inn"):
        data["inn"] = record["inn"][:MAX_VAR_CHARS]
    if record.get("region"):
        data["region"] = record["region"][:MAX_VAR_CHARS]
    if record.get("contact"):
        data["name"] = record["contact"][:MAX_VAR_CHARS]
    for key, value in (record.get("extras") or {}).items():
        if _is_noise(value):
            continue
        data[key.strip()[:60]] = str(value)[:MAX_VAR_CHARS]
    return data
