# Диалоги и статистика закреплены за лидами

История звонков больше не зависит только от задач очереди.

## Что изменено

- `call_attempts.lead_id` и `call_results.lead_id` остаются главной связью истории с лидом.
- `call_attempts.task_id` и `call_results.task_id` теперь могут быть `NULL`.
- При удалении задачи очереди CRM отвязывает историю от задачи, но не удаляет попытки/результаты.
- В таблицу `leads` добавлен rollup:
  - `total_calls_count`
  - `answered_calls_count`
  - `no_answer_calls_count`
  - `busy_calls_count`
  - `failed_calls_count`
  - `voicemail_calls_count`
  - `rejected_calls_count`
  - `short_calls_count`
  - `total_call_duration_sec`
  - `last_call_status`
  - `last_call_duration_sec`
  - `last_result_at`
  - `last_dialog_text`
  - `last_dialog_chat_json`
  - `last_call_summary`
  - `call_stats_json`

## Логика

Когда приходит результат от звонилки, CRM:

1. Находит задачу по `uuid/phone`.
2. Находит или создаёт лид.
3. Создаёт/обновляет `CallAttempt` с `lead_id`.
4. Создаёт/обновляет `CallResult` с `lead_id`.
5. Обновляет статистику на самом `Lead`.
6. Сохраняет последний диалог в `Lead.last_dialog_text` / `Lead.last_dialog_chat_json`.

Если задача очереди будет удалена, карточка лида всё равно сохранит диалоги и статистику.
