# Voice CRM API — документация

## 1. Назначение системы

Voice CRM управляет очередью звонков, лидами, компаниями, промптами и результатами разговоров.

CRM не совершает звонок сама. Она отправляет команду внешнему сервису звонилки, а после завершения звонка принимает от него результат.

Основной поток:

```text
CRM → создаёт задачу звонка
CRM worker → отправляет start_call в звонилку
Звонилка → получает prompt по ID
Звонилка → звонит клиенту
Звонилка → отправляет результат в CRM
CRM → сохраняет статус, chat, транскрипт, длительность и планирует повтор
```

---

## 2. Авторизация

Пользовательские страницы и API защищены авторизацией по логину и паролю.

Страница входа:

```http
GET /login
```

Выход:

```http
GET /logout
```

Настройки в `.env`:

```env
AUTH_ENABLED=true
AUTH_LOGIN=admin
AUTH_PASSWORD=change-me
AUTH_SESSION_SECRET=change-this-to-long-random-string
AUTH_SESSION_MAX_AGE_SECONDS=86400
AUTH_COOKIE_SECURE=false
```

Без авторизации доступны только endpoint-ы для звонилки:

```text
GET  /api/dialer/prompts/{prompt_id}
POST /api/dialer/conversation-result
POST /api/dialer/result
```

---

## 3. Создание задачи звонка

Endpoint:

```http
POST /api/call-tasks/add-to-queue
Content-Type: application/json
```

### Быстрый звонок

```json
{
  "mode": "simple",
  "phone": "79130900490",
  "scheduled_at": "2026-05-13T15:30",
  "priority": "normal",
  "objective": "Предложить оборудование и выяснить интерес"
}
```

### Звонок по компании из declarers

```json
{
  "mode": "campaign",
  "declarer_id": 123,
  "phone": "79130900490",
  "scheduled_at": "2026-05-13T15:30",
  "priority": "normal",
  "objective": "Позвонить по компании из базы declarers"
}
```

Ответ:

```json
{
  "ok": true,
  "task_id": 15,
  "lead_id": 8,
  "campaign_id": 1,
  "status": "scheduled"
}
```

---

## 4. Управление задачей звонка

### Запустить сейчас

```http
POST /api/call-tasks/{task_id}/run-now
```

### Перенести звонок

```http
POST /api/call-tasks/{task_id}/reschedule
Content-Type: application/json
```

```json
{
  "scheduled_at": "2026-05-13T16:00"
}
```

### Отменить задачу

```http
POST /api/call-tasks/{task_id}/cancel
```

### Удалить задачу

```http
DELETE /api/call-tasks/{task_id}
```

---

## 5. Получение промпта звонилкой

CRM может не отправлять полный текст промпта в `start_call`. Вместо этого звонилка получает `prompt_id` и `prompt_url`.

Payload старта звонка со стороны CRM:

```json
{
  "phone": "79130900490",
  "prompt_id": "123",
  "prompt_url": "https://csort-news.ru/crm_call/api/dialer/prompts/123"
}
```

Звонилка перед разговором делает запрос:

```http
GET /api/dialer/prompts/{prompt_id}
```

Ответ:

```json
{
  "ok": true,
  "prompt_id": "123",
  "phone": "79130900490",
  "prompt": "Текст промпта..."
}
```

---

## 6. Передача результата звонка от звонилки

Endpoint:

```http
POST /api/dialer/conversation-result
Content-Type: application/json
```

Alias:

```http
POST /api/dialer/result
```

### Недозвон

```json
{
  "phone": "+79130900490",
  "uuid": "",
  "status": "no_answer"
}
```

### Успешный разговор с chat

```json
{
  "phone": "+79130900490",
  "uuid": "call-id",
  "status": "answered",
  "time_call": 62.53,
  "chat": [
    {
      "role": "assistant",
      "content": "Здравствуйте, вас беспокоит Алиса из C-Sort..."
    },
    {
      "role": "user",
      "content": "Добрый день."
    }
  ]
}
```

`time_call` можно передавать как:

```text
62
62.53
"62.53"
"00:01:02"
```

CRM округляет дробное значение до секунд.

---

## 7. Статусы результата звонка

```text
answered      — клиент ответил, разговор состоялся
no_answer     — клиент не взял трубку
busy          — линия занята
rejected      — клиент сбросил звонок
failed        — техническая ошибка звонка
voicemail     — автоответчик
short_call    — соединение было, но звонок слишком короткий
do_not_call   — клиент попросил больше не звонить
```

Логика повторов:

```text
answered    → задача завершена
do_not_call → номер добавляется в стоп-лист
no_answer   → повтор по настройкам
busy        → повтор по настройкам
failed      → повтор по настройкам
voicemail   → повтор по настройкам
rejected    → повтор по настройкам
short_call  → повтор по настройкам
```

---

## 8. Поиск компаний declarers

Endpoint:

```http
GET /api/declarers/search?q=агро&limit=100
```

Поиск работает по:

```text
названию
ИНН
ОГРН
региону
телефону
адресу
ОКВЭД
```

Ответ:

```json
{
  "ok": true,
  "items": [
    {
      "id": 123,
      "name": "ООО АгроТехника",
      "inn": "1234567890",
      "ogrn": "1234567890123",
      "region": "Краснодарский край",
      "phone": "79130900490",
      "address": "..."
    }
  ],
  "error": null
}
```

Полная карточка компании:

```http
GET /api/declarers/{id}
```

---

## 9. Настройки внешней БД declarers

В `.env`:

```env
DECLARERS_DB_ENABLED=true
DECLARERS_DATABASE_URL=
DECLARERS_DB_HOST=v2210764.hosted-by-vdsina.ru
DECLARERS_DB_PORT=5432
DECLARERS_DB_NAME=...
DECLARERS_DB_USER=...
DECLARERS_DB_PASSWORD=...
DECLARERS_TABLE_NAME=declarers
```

---

## 10. Настройки звонилки

В `.env`:

```env
DIALER_BASE_URL=https://csort-superset.ru
DIALER_START_CALL_PATH=/routing/voice_bot/start_call
DIALER_CHECK_STATUS_BEFORE_CALL=false
DIALER_SEND_PROMPT_TEXT=false
DIALER_PROMPT_ID_FIELD=prompt_id
DIALER_PROMPT_URL_FIELD=prompt_url
```

Рабочий endpoint звонилки:

```http
POST https://csort-superset.ru/routing/voice_bot/start_call
```

Пример payload:

```json
{
  "phone": "79130900490",
  "prompt_id": "123",
  "prompt_url": "https://csort-news.ru/crm_call/api/dialer/prompts/123"
}
```

---

## 11. Swagger/OpenAPI

Swagger доступен после входа:

```text
https://csort-news.ru/crm_call/docs
```

Схема OpenAPI:

```text
https://csort-news.ru/crm_call/openapi.json
```

Если Swagger показывает `Failed to load API definition`, проверь, что в `main.py` FastAPI создаётся с root_path:

```python
app = FastAPI(..., root_path=settings.APP_ROOT_PATH)
```
