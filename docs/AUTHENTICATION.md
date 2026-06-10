# Аутентификация CRM

CRM защищена страницей входа:

```text
https://csort-news.ru/crm_call/login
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

Для продакшена обязательно заменить:

```env
AUTH_PASSWORD=сложный_пароль
AUTH_SESSION_SECRET=длинная_случайная_строка
```

После изменения `.env`:

```bash
docker compose down
docker compose build --no-cache api worker beat
docker compose up -d
```

Открытые без авторизации endpoint-ы оставлены только для звонилки:

```text
/api/dialer/conversation-result
/api/dialer/result
/api/dialer/webhook
/api/dialer/prompts/{id}
```

Остальные страницы и API требуют cookie-сессию после входа.


Пароль может содержать кириллицу и спецсимволы. Сравнение выполняется по UTF-8 байтам.
