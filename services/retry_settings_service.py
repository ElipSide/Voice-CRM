from __future__ import annotations

import json
from pathlib import Path
from typing import Any

DEFAULT_RETRY_SETTINGS: dict[str, Any] = {
    "max_attempts": 5,
    "rules": {
        "no_answer": {"enabled": True, "retry_after_minutes": 120, "label": "Не ответил"},
        "busy": {"enabled": True, "retry_after_minutes": 15, "label": "Занято"},
        "failed": {"enabled": True, "retry_after_minutes": 30, "label": "Ошибка"},
        "short_call": {"enabled": True, "retry_after_minutes": 60, "label": "Короткий звонок"},
        "rejected": {"enabled": True, "retry_after_minutes": 1440, "label": "Сбросил"},
        "voicemail": {"enabled": True, "retry_after_minutes": 180, "label": "Автоответчик"},
    },
}

SETTINGS_PATH = Path("storage/retry_settings.json")


def _merge_with_defaults(value: dict[str, Any] | None) -> dict[str, Any]:
    result = json.loads(json.dumps(DEFAULT_RETRY_SETTINGS))
    if not value:
        return result
    if isinstance(value.get("max_attempts"), int):
        result["max_attempts"] = value["max_attempts"]
    incoming_rules = value.get("rules") or {}
    for status, rule in incoming_rules.items():
        if status not in result["rules"] or not isinstance(rule, dict):
            continue
        result["rules"][status].update({
            "enabled": bool(rule.get("enabled", result["rules"][status]["enabled"])),
            "retry_after_minutes": int(rule.get("retry_after_minutes", result["rules"][status]["retry_after_minutes"])),
        })
    return result


def get_retry_settings() -> dict[str, Any]:
    if not SETTINGS_PATH.exists():
        return _merge_with_defaults(None)
    try:
        data = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
    except Exception:
        return _merge_with_defaults(None)
    return _merge_with_defaults(data)


def save_retry_settings(data: dict[str, Any]) -> dict[str, Any]:
    normalized = _merge_with_defaults(data)
    SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS_PATH.write_text(json.dumps(normalized, ensure_ascii=False, indent=2), encoding="utf-8")
    return normalized


def retry_minutes_for_status(status: str) -> int | None:
    settings = get_retry_settings()
    rule = (settings.get("rules") or {}).get(status)
    if not rule or not rule.get("enabled", True):
        return None
    return int(rule.get("retry_after_minutes", 120))
