# Контракт запуска звонка с prompt

Текущий рабочий endpoint звонилки:

```http
POST https://csort-superset.ru/routing/voice_bot/start_call
Content-Type: application/json
```

Payload, который отправляет CRM:

```json
{
  "phone": "79130900490",
  "prompt": "Текст сценария звонка"
}
```

Пример ручной проверки из Windows CMD:

```cmd
curl -X POST "https://csort-superset.ru/routing/voice_bot/start_call" -H "Content-Type: application/json" -d "{\"phone\":\"79130900490\",\"prompt\":\"Тестовый безопасный промпт\"}"
```

Ожидаемый ответ:

```json
{
  "status": "calling",
  "uuid": "79130900490"
}
```

CRM принимает `status=calling` как успешный старт звонка и сохраняет `uuid` как `dialer_call_id`.

## Настройки `.env`

```env
DIALER_BASE_URL=https://csort-superset.ru
DIALER_START_CALL_PATH=/routing/voice_bot/start_call
DIALER_SEND_EXTENDED_PAYLOAD=false
DIALER_PROMPT_FIELD=prompt
```

Перед стартом CRM также проверяет статус звонилки:

```http
GET https://csort-superset.ru/routing/icall/status
```

Текущая логика статусов:

```env
DIALER_FREE_STATUSES=offline
DIALER_BUSY_STATUSES=idle,busy
```
