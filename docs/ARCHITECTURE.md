# Архитектура Voice CRM

## Назначение

CRM управляет очередью обзвона и жизненным циклом лида. Внешняя звонилка отвечает только за выполнение звонка.

## Компоненты

- FastAPI — HTTP API и HTML-интерфейс.
- PostgreSQL — постоянное хранилище кампаний, лидов, задач, звонков, результатов.
- Redis — брокер очереди.
- Celery — фоновые задачи: запуск звонков, retry, обработка результатов, скачивание записей.
- Dialer Server — внешний сервер звонилки.

## Основной поток

1. Кампания создана в CRM.
2. Лиды загружены в CRM.
3. Для каждого лида создан `call_task`.
4. Кампания запущена.
5. CRM кладёт задачи в Celery queue.
6. Worker берёт задачу и отправляет `POST /api/calls/start` на звонилку.
7. Звонилка звонит.
8. Звонилка отправляет `POST /api/dialer/webhook` в CRM.
9. CRM обновляет `call_attempts`, `call_results`, `leads`, `call_tasks`.
10. При недозвоне CRM планирует retry.
11. При горячем лиде CRM создаёт уведомление менеджеру.

## Таблицы

- `campaigns`
- `leads`
- `call_tasks`
- `call_attempts`
- `call_results`
- `scripts`
- `stop_list`
- `dialer_numbers`
- `campaign_events`
