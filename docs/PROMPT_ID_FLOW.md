# Получение промпта по ID

CRM больше не обязана отправлять полный prompt в `start_call`.

Payload запуска звонка:

```json
{
  "phone": "79130900490",
  "prompt_id": "123",
  "prompt_url": "https://csort-news.ru/crm_call/api/dialer/prompts/123"
}
```

Перед звонком звонилка должна запросить:

```http
GET https://csort-news.ru/crm_call/api/dialer/prompts/123
```

Ответ:

```json
{
  "ok": true,
  "prompt_id": "123",
  "phone": "79130900490",
  "prompt": "..."
}
```

Так промпты хранятся только в CRM.
