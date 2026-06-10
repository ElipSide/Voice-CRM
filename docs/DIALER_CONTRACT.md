# Контракт интеграции со звонилкой

## Start call

CRM вызывает:

```http
POST {DIALER_BASE_URL}/api/calls/start
Authorization: Bearer {DIALER_API_KEY}
Content-Type: application/json
```

```json
{
  "external_task_id": "123",
  "campaign_id": "1",
  "lead_id": "15",
  "phone": "79130900490"
  "contact_name": "Иван",
  "company_name": "ООО АгроТехника",
  "objective": "Предложить оборудование и выяснить интерес",
  "script": {
    "script_id": "script_1",
    "prompt_text": "...",
    "variables": {
      "equipment_type": "зерносушилка",
      "company_name": "ООО АгроТехника"
    }
  },
  "callback_url": "https://crm.example.com/api/dialer/webhook"
}
```

Ожидаемый ответ:

```json
{
  "success": true,
  "dialer_call_id": "call_abc_789",
  "status": "accepted"
}
```

## Webhook result

Звонилка вызывает:

```http
POST https://crm.example.com/api/dialer/webhook
Content-Type: application/json
```

```json
{
  "event": "call.finished",
  "external_task_id": "123",
  "dialer_call_id": "call_abc_789",
  "lead_id": "15",
  "phone": "79130900490"
  "status": "answered",
  "duration_sec": 184,
  "started_at": "2026-04-27T10:00:12",
  "ended_at": "2026-04-27T10:03:16",
  "recording_url": "https://dialer.example.com/records/call_abc_789.mp3",
  "transcript": "...",
  "summary": "Клиент заинтересован, просит КП.",
  "extracted": {
    "interest_level": "hot",
    "equipment_type": "зерносушилка",
    "budget": "3-5 млн",
    "purchase_timeline": "лето",
    "decision_maker_name": "Александр",
    "decision_maker_role": "директор",
    "objections": ["дорого", "нужен лизинг"],
    "next_action": "manager_call",
    "qualification_score": 86
  }
}
```

## Статусы звонка

- `answered`
- `no_answer`
- `busy`
- `failed`
- `rejected`
- `voicemail`
- `do_not_call`

## Текущий production endpoint звонилки

CRM отправляет команду на звонок так:

```bash
curl -X POST "https://csort-superset.ru/routing/icall/make_call" \
  -H "Content-Type: application/json" \
  -d "{\"phone\":\"79130900490\"}"
```

Ожидаемый ответ:

```json
{"status":"success","phone":"79130900490"}
```

В текущей реализации `services/dialer_service.py` отправляет в звонилку только поле `phone`. Вся CRM-информация: лид, кампания, цель звонка, скрипт, расписание — хранится в CRM и используется для управления очередью.
