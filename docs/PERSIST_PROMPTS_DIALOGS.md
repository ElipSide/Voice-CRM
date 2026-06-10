# Сохранение промптов и диалогов

Добавлены поля в БД:

```text
call_tasks.prompt_snapshot_text
call_tasks.prompt_requested_at
call_attempts.chat_json
call_attempts.time_call_raw
call_attempts.prompt_snapshot_text
```

Логика:
- перед отправкой звонка CRM формирует промпт и сохраняет точный snapshot в `call_tasks.prompt_snapshot_text`;
- когда звонилка запрашивает `/api/dialer/prompts/{id}`, CRM сохраняет `prompt_requested_at`;
- при финальном результате `chat` сохраняется в `call_attempts.chat_json`;
- текстовая версия диалога сохраняется в `call_attempts.transcript_text`;
- промпт попытки сохраняется в `call_attempts.prompt_snapshot_text` и показывается в карточке лида.

`init_db.py` автоматически добавляет недостающие колонки при запуске.
