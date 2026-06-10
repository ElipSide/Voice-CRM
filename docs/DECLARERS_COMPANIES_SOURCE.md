# Подключение внешней таблицы declarers

CRM умеет читать компании из внешней PostgreSQL БД и таблицы `public.declarers`.

Настройки в `.env`:

```env
DECLARERS_DB_ENABLED=true
DECLARERS_DATABASE_URL=
DECLARERS_DB_HOST=v2210764.hosted-by-vdsina.ru
DECLARERS_DB_PORT=5432
DECLARERS_DB_NAME=<имя_базы>
DECLARERS_DB_USER=<пользователь>
DECLARERS_DB_PASSWORD=<пароль>
DECLARERS_TABLE_NAME=declarers
```

Можно использовать полный URL вместо отдельных полей:

```env
DECLARERS_DATABASE_URL=postgresql+psycopg2://user:password@v2210764.hosted-by-vdsina.ru:5432/dbname
```

После настройки перезапустить контейнеры:

```bash
docker compose down
docker compose up -d --build
```

Где используется:

- `/companies-page` — отдельная вкладка “Компании” с поиском по `name`, `inn`, `ogrn`, `contacts`, `address`.
- `/api/declarers/search?q=...` — API поиска.
- модальное окно “Добавить в очередь” — поиск компании и автозаполнение названия, телефона и адреса.

Если `uuid`/данные компании не нужны в таблицах CRM, связь хранится в поле `Lead.source`, например:

```text
declarers:123 | inn:1234567890 | ogrn:1234567890123
```
