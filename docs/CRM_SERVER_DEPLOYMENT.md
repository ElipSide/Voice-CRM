# Развёртывание CRM на отдельном сервере

CRM и сервис звонилки находятся на разных серверах.

- CRM-сервер: nginx уже слушает `80/443`, заняты также `8000`, `8100`, `8080`, `8600`, `5432`, `5433`, `6379` и другие порты.
- Поэтому CRM публикуется только локально на свободном порту `127.0.0.1:8750`.
- Внутри Docker FastAPI всё равно работает на `8000`.
- PostgreSQL и Redis из docker-compose не публикуются на хост и не конфликтуют с уже занятыми портами сервера.

## 1. Настройка `.env`

```bash
cp .env.example .env
nano .env
```

Минимально должно быть так:

```env
APP_BASE_URL=https://csort-news.ru/crm_call
APP_ROOT_PATH=/crm_call

DATABASE_URL=postgresql+psycopg2://voicecrm:voicecrm@postgres:5432/voicecrm
REDIS_URL=redis://redis:6379/0

DIALER_BASE_URL=https://csort-superset.ru
DIALER_STATUS_PATH=/routing/icall/status
DIALER_START_CALL_PATH=/routing/icall/make_call
DIALER_FREE_STATUSES=idle,offline
DIALER_BUSY_STATUSES=busy
DIALER_BUSY_RETRY_SECONDS=60

DEFAULT_TIMEZONE=Asia/Barnaul
```

Если публичный домен CRM отличается от `csort-news.ru`, заменить `APP_BASE_URL` на фактический домен.

## 2. Запуск

```bash
docker compose up -d --build
```

Проверка локально на сервере:

```bash
curl http://127.0.0.1:8750/
```

## 3. Nginx

В `dom.conf` добавить location из файла:

```text
docs/NGINX_CRM_CALL_SNIPPET.conf
```

Добавлять внутрь блока:

```nginx
server {
    listen 443 ssl;
    server_name _;
    ...
}
```

`location /crm_call/` должен стоять выше общего `location / { ... }`.

После изменения:

```bash
nginx -t
systemctl reload nginx
```

CRM будет доступна по адресу:

```text
https://csort-news.ru/crm_call/
```

## 4. Проверка связи со звонилкой

Проверить из worker-контейнера:

```bash
docker compose exec worker python - <<'PY'
from services.dialer_service import get_dialer_status
print(get_dialer_status())
PY
```

Ожидаемый пример:

```python
{'state': 'offline', 'availability': 'free', ...}
```

Если получаете `Connection refused`, значит в `.env` неверный `DIALER_BASE_URL` или CRM-сервер не может достучаться до сервера звонилки по HTTPS.


## Если страница открылась без стилей

Это значит, что браузер не смог загрузить `/crm_call/static/css/app.css`.

Проверить:

```bash
curl -I https://csort-news.ru/crm_call/static/css/app.css
curl -I http://127.0.0.1:8750/crm_call/static/css/app.css
curl -I http://127.0.0.1:8750/static/css/app.css
```

Нормальный ответ — `200 OK` и `content-type: text/css`.

В nginx блок `location /crm_call/` должен быть выше общего `location /`.
Для проекта допустимы оба варианта обращения:
- через nginx: `https://csort-news.ru/crm_call/`
- напрямую на сервере: `http://127.0.0.1:8750/crm_call/`


## Проверка статики

После запуска контейнера обе команды должны вернуть `200 OK`:

```bash
curl -I http://127.0.0.1:8750/static/css/app.css
curl -I http://127.0.0.1:8750/crm_call/static/css/app.css
```

Если первая команда возвращает `404`, значит контейнер собран из старой версии. Выполните:

```bash
docker compose down
docker compose build --no-cache api worker beat
docker compose up -d
```

