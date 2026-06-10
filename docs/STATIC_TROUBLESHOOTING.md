# Проверка статики CRM

После запуска контейнеров обе команды должны вернуть `200 OK`:

```bash
curl -I http://127.0.0.1:8750/static/css/app.css
curl -I http://127.0.0.1:8750/crm_call/static/css/app.css
```

Если одна из них возвращает `404`, значит запущена старая сборка контейнера. Пересоберите без кэша:

```bash
docker compose down
docker compose build --no-cache api worker beat
docker compose up -d
```

Если локально `200 OK`, но через домен `404`, проблема в nginx. Блок `location /crm_call/` должен быть выше общего `location /`.
