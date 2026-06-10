# Результат звонка от звонилки

Endpoint CRM:

```http
POST https://csort-news.ru/crm_call/api/dialer/conversation-result
Content-Type: application/json
```

Alias:

```http
POST https://csort-news.ru/crm_call/api/dialer/result
```

## Минимальный payload

```json
{
  "phone": "+79130900490",
  "uuid": "",
  "status": "no_answer"
}
```

Если `uuid` пустой, CRM использует `phone` как идентификатор звонка.

## Payload с текстовой записью

```json
{
  "phone": "+79130900490",
  "uuid": "79130900490",
  "status": "answered",
  "text": "Текст разговора..."
}
```

Текст можно передавать в одном из полей:

```text
text
transcript
conversation_text
record_text
dialog_text
```

## Статусы

```text
answered
no_answer
busy
rejected
failed
voicemail
short_call
do_not_call
```

## Быстрая очередь

Быстрая очередь — одноразовый список номеров.  
После отправки звонка номер скрывается из очереди.  
Если позже приходит `no_answer`, CRM сохраняет статус, но не возвращает номер обратно в очередь.
