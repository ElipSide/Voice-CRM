# Задание для разработчика сервиса «звонилки»

## Контекст

CRM и звонилка находятся на разных серверах.

CRM:

```text
https://csort-news.ru/crm_call/
```

Звонилка:

```text
https://csort-superset.ru
```

CRM управляет очередью, расписанием, попытками и правилами перезвона. Звонилка должна:

1. принять команду на звонок;
2. проверить/запустить звонок через Asterisk или свой механизм;
3. определить итог звонка;
4. отправить результат обратно в CRM через webhook.

## 1. Endpoint статуса звонилки

Перед каждым звонком CRM будет проверять состояние звонилки:

```http
GET /routing/icall/status
```

Полный URL для CRM:

```text
https://csort-superset.ru/routing/icall/status
```

Текущий рабочий пример ответа:

```json
{"state":"offline"}
```

CRM умеет читать статус из поля `state` или `status`.

Ожидаемые статусы:

```text
idle     — свободна, можно звонить
busy     — занята, CRM отложит задачу на 1 минуту
offline  — свободна, если так согласовано текущей логикой
```

Сейчас в CRM настроено:

```env
DIALER_FREE_STATUSES=idle,offline
DIALER_BUSY_STATUSES=busy
DIALER_BUSY_RETRY_SECONDS=60
```

Если `offline` на стороне звонилки должен означать «сервис недоступен», нужно изменить контракт и убрать `offline` из свободных статусов.

## 2. Endpoint запуска звонка

CRM отправляет звонок только если статус звонилки свободный.

```http
POST /routing/icall/make_call
Content-Type: application/json
```

Полный URL:

```text
https://csort-superset.ru/routing/icall/make_call
```

Payload от CRM:

```json
{
  "external_task_id": "6",
  "campaign_id": "1",
  "lead_id": "4",
  "phone": "79130900490",
  "contact_name": "Иван",
  "company_name": "ООО АгроТехника",
  "objective": "Предложить оборудование и выяснить интерес к покупке",
  "callback_url": "https://csort-news.ru/crm_call/api/dialer/webhook",
  "script": {
    "script_id": "script_1",
    "prompt_text": "...",
    "variables": {
      "equipment_type": "зерносушилка",
      "company_name": "ООО АгроТехника",
      "contact_name": "Иван",
      "region": "Алтайский край"
    }
  }
}
```

Минимально обязательные поля для звонилки:

```text
phone
external_task_id
callback_url
```

Ответ на принятие задачи:

```json
{
  "status": "success",
  "phone": "79130900490",
  "dialer_call_id": "unique-call-id"
}
```

Важно: `status=success` означает только «команда принята», а не «клиент ответил».

## 3. Webhook результата звонка

После завершения звонка звонилка должна отправить результат в CRM:

```http
POST https://csort-news.ru/crm_call/api/dialer/webhook
Content-Type: application/json
```

Минимальный payload:

```json
{
  "event": "call.finished",
  "external_task_id": "6",
  "dialer_call_id": "unique-call-id",
  "phone": "79130900490",
  "status": "no_answer",
  "duration_sec": 0
}
```

Расширенный payload:

```json
{
  "event": "call.finished",
  "external_task_id": "6",
  "dialer_call_id": "unique-call-id",
  "phone": "79130900490",
  "status": "answered",
  "duration_sec": 85,
  "started_at": "2026-04-29T12:05:00+07:00",
  "ended_at": "2026-04-29T12:06:25+07:00",
  "recording_url": "https://csort-superset.ru/records/unique-call-id.mp3",
  "transcript": "...",
  "summary": "Клиент заинтересован...",
  "extracted": {
    "interest_level": "warm",
    "next_action": "manager_call"
  }
}
```

## 4. Обязательные статусы результата звонка

```text
answered      — человек ответил, разговор состоялся
no_answer     — не взял трубку
busy          — линия занята
rejected      — сбросил
failed        — техническая ошибка / оператор недоступен / ошибка Asterisk
voicemail     — автоответчик
short_call    — соединение было, но слишком короткое
do_not_call   — человек попросил больше не звонить
```

CRM по этим статусам сама решит, ставить ли перезвон и через сколько минут.

## 5. Идентификаторы

- CRM передаёт `external_task_id`.
- Его обязательно вернуть в webhook.
- Звонилка генерирует `dialer_call_id`.
- Если webhook отправляется повторно, payload должен быть тем же.

## 6. Проверка

Проверка статуса:

```bash
curl -X GET "https://csort-superset.ru/routing/icall/status"
```

Проверка запуска:

```bash
curl -X POST "https://csort-superset.ru/routing/icall/make_call" \
  -H "Content-Type: application/json" \
  -d '{"phone":"79130900490","external_task_id":"test_1","callback_url":"https://csort-news.ru/crm_call/api/dialer/webhook"}'
```

Проверка webhook вручную:

```bash
curl -X POST "https://csort-news.ru/crm_call/api/dialer/webhook" \
  -H "Content-Type: application/json" \
  -d '{"event":"call.finished","external_task_id":"6","dialer_call_id":"manual_test_1","phone":"79130900490","status":"no_answer","duration_sec":0}'
```


## Актуальный endpoint запуска

CRM вызывает:

```http
POST /routing/voice_bot/start_call
Content-Type: application/json
```

Payload:

```json
{
  "phone": "79130900490",
  "prompt": "Текст сценария звонка"
}
```

Ожидаемый ответ:

```json
{
  "status": "calling",
  "uuid": "79130900490"
}
```

CRM считает `status=calling` успешным стартом звонка. Поле `uuid` сохраняется как идентификатор звонка.

## Endpoint статуса

Перед каждым звонком CRM вызывает:

```http
GET /routing/icall/status
```

Текущая договорённость:

```text
offline — свободно, можно звонить
idle    — занято
busy    — занято
```
