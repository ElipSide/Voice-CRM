# Проверка статуса звонилки перед звонком

Перед каждым звонком CRM делает запрос:

```http
GET {DIALER_BASE_URL}{DIALER_STATUS_PATH}
```

По умолчанию:

```http
GET https://csort-superset.ru/routing/icall/status
```

Ожидаемые статусы:

```text
idle     — свободна
offline  — свободна, если так настроено на стороне звонилки
busy     — занята
```

Настройки в `.env`:

```env
DIALER_STATUS_PATH=/routing/icall/status
DIALER_FREE_STATUSES=idle,offline
DIALER_BUSY_STATUSES=busy
DIALER_BUSY_RETRY_SECONDS=60
```

Логика CRM:

```text
1. Worker взял задачу звонка.
2. CRM запрашивает статус звонилки.
3. Если статус входит в DIALER_FREE_STATUSES — CRM отправляет звонок.
4. Если статус входит в DIALER_BUSY_STATUSES или неизвестен — CRM не звонит и повторяет задачу через DIALER_BUSY_RETRY_SECONDS.
```

Важно: если `offline` на вашей звонилке означает “недоступна”, уберите его из `DIALER_FREE_STATUSES`.


Поддерживается ответ звонилки вида `{"state":"offline"}`. CRM берёт статус из поля `state`, если поля `status` нет.


## Временное отключение проверки статуса

Проверка статуса звонилки перед звонком отключается переменной:

```env
DIALER_CHECK_STATUS_BEFORE_CALL=false
```

При этом CRM сразу отправляет `POST DIALER_START_CALL_PATH` и не делает `GET DIALER_STATUS_PATH`.

Чтобы снова включить проверку:

```env
DIALER_CHECK_STATUS_BEFORE_CALL=true
```
