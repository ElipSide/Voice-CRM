# Voice CRM — FastAPI + PostgreSQL + Redis + Celery

Готовая стартовая CRM для управления очередями ИИ-обзвона.

CRM хранит кампании, лидов, задачи на звонок, попытки, результаты разговоров, стоп-лист и управляет очередью звонков. Фактический звонок выполняет внешний сервер звонилки: CRM отправляет ему команду `start_call`, а звонилка после окончания разговора возвращает webhook с результатом, записью, транскриптом и извлечёнными данными.

## Стек

- Python 3.11+
- FastAPI
- SQLAlchemy
- PostgreSQL
- Redis
- Celery
- Jinja2 templates
- Docker Compose

## Быстрый запуск через Docker

1. Скопируйте `.env.example` в `.env`:

```bash
cp .env.example .env
```

2. Отредактируйте `.env`, особенно `DIALER_BASE_URL` и `DIALER_API_KEY`.

3. Запустите контейнеры:

```bash
docker compose up --build
```

4. Откройте:

```text
http://localhost:8000
```

5. Инициализация БД выполняется автоматически при старте приложения. Для продакшена лучше заменить это на Alembic migrations.

## Запуск без Docker

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Запустите Redis и PostgreSQL локально, затем:

```bash
python init_db.py
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

В отдельном окне:

```bash
celery -A celery_app.celery_app worker --loglevel=info -Q calls,retries,results,recordings,notifications
```

Опционально для периодической проверки зависших звонков:

```bash
celery -A celery_app.celery_app beat --loglevel=info
```

## Основные URL

### UI

- `GET /` — дашборд
- `GET /queue` — очередь звонков
- `GET /campaigns-page` — кампании
- `GET /leads-page` — лиды
- `GET /calls-page` — история звонков
- `GET /scripts-page` — скрипты
- `GET /stop-list-page` — стоп-лист

### API

- `POST /api/campaigns` — создать кампанию
- `POST /api/campaigns/{id}/start` — запустить кампанию
- `POST /api/campaigns/{id}/pause` — поставить кампанию на паузу
- `POST /api/campaigns/{id}/resume` — продолжить кампанию
- `POST /api/campaigns/{id}/stop` — остановить кампанию
- `POST /api/leads` — создать лида
- `POST /api/leads/import` — импортировать лидов JSON-массивом
- `GET /api/call-tasks` — очередь задач
- `POST /api/call-tasks/{id}/run-now` — поставить задачу на звонок сейчас
- `POST /api/call-tasks/{id}/reschedule` — перенести звонок
- `POST /api/dialer/webhook` — webhook от звонилки
- `GET /api/dashboard/stats` — статистика

## Как работает система

1. Пользователь создаёт кампанию.
2. Пользователь загружает лидов.
3. CRM создаёт `call_tasks`.
4. При запуске кампании CRM кладёт задачи в Celery queue.
5. Celery worker проверяет лимиты, стоп-лист, рабочее время и отправляет команду звонилке.
6. Звонилка звонит клиенту.
7. После звонка звонилка отправляет webhook в CRM.
8. CRM сохраняет попытку, запись, транскрипт, summary и извлечённые поля.
9. CRM решает следующее действие: закрыть, перезвонить, передать менеджеру или добавить в стоп-лист.

## Формат команды звонилке

CRM отправляет:

```json
{
  "external_task_id": "123",
  "campaign_id": "1",
  "lead_id": "15",
  "phone": "+79990000000",
  "contact_name": "Иван",
  "company_name": "ООО АгроТехника",
  "objective": "Предложить оборудование и выяснить интерес",
  "script": {
    "script_id": "cold_equipment_offer_v1",
    "variables": {
      "equipment_type": "зерносушилка",
      "company_name": "ООО АгроТехника"
    }
  },
  "callback_url": "http://localhost:8000/api/dialer/webhook"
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

## Формат webhook от звонилки

```json
{
  "event": "call.finished",
  "external_task_id": "123",
  "dialer_call_id": "call_abc_789",
  "lead_id": "15",
  "phone": "+79990000000",
  "status": "answered",
  "duration_sec": 184,
  "started_at": "2026-04-27T10:00:12",
  "ended_at": "2026-04-27T10:03:16",
  "recording_url": "https://dialer.example.com/records/call_abc_789.mp3",
  "transcript": "Здравствуйте...",
  "summary": "Клиент заинтересован, просит КП и условия лизинга.",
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

## Важно для продакшена

- Добавить нормальную авторизацию и роли.
- Подключить Alembic migrations.
- Настроить HTTPS и подпись webhook-ов.
- Добавить rate limit на webhook.
- Добавить мониторинг Celery/Redis/PostgreSQL.
- Решить, где хранить записи: ссылка звонилки или своё S3/MinIO.

## Локальный тест полного цикла через mock-звонилку

В `docker-compose.yml` включена mock-звонилка на `http://localhost:9000`. Она принимает команду старта звонка и через 3 секунды отправляет webhook обратно в CRM.

После запуска Docker Compose можно создать демо-данные:

```bash
docker compose exec api python seed_demo.py
```

Затем откройте `/campaigns-page`, запустите демо-кампанию и через несколько секунд проверьте `/calls-page`.

Правила mock-звонилки:

- телефон оканчивается на `1` → `answered`;
- телефон оканчивается на `2` → `no_answer`;
- телефон оканчивается на `3` → `busy`;
- телефон оканчивается на `4` → `do_not_call`.

## Web-интерфейс управления

В этой версии страницы CRM переделаны под структуру демо-админки:

- `/` — живой дашборд: метрики, активный звонок, очередь, лента событий, номера.
- `/campaigns-page` — создание и запуск кампаний.
- `/campaigns/{id}/control` — пульт конкретной кампании: старт/пауза/стоп, очередь, лиды, звонки, результаты.
- `/queue` — управление задачами звонков: запустить сейчас, перенести, отменить.
- `/leads-page` — добавление лидов и создание задач звонков.
- `/leads/{id}/card` — карточка лида: задачи, попытки, записи, транскрипты и результаты.
- `/calls-page` — история звонков.
- `/numbers-page` — управление исходящими номерами.
- `/scripts-page` — сценарии/промпты для звонилки.
- `/stop-list-page` — номера, которым нельзя звонить.
- `/settings-page` — операционные настройки и справка по правилам очереди.

Для быстрого заполнения интерфейса демо-данными:

```bash
docker compose exec api python seed_demo.py
```

После этого откройте `http://localhost:8000`.

## Обновления текущей версии

### Реальный endpoint звонилки

В этой сборке CRM отправляет команду на звонок на production endpoint:

```bash
curl -X POST "https://csort-superset.ru/routing/icall/make_call" \
  -H "Content-Type: application/json" \
  -d "{\"phone\":\"79130900490\"}"
```

Ожидаемый ответ:

```json
{"status":"success","phone":"79130900490"}
```

Поэтому `services/dialer_service.py` отправляет в звонилку только JSON вида:

```json
{"phone":"79130900490"}
```

Остальные данные — кампания, лид, цель звонка, расписание, приоритет — остаются в CRM и используются для управления очередью.

### Очередь

На странице `/queue` добавлены:

- кнопка **Добавить в очередь**;
- модальное окно с режимами **Просто номер** и **В кампанию**;
- выбор кампании, компании/контакта, даты и времени звонка;
- кнопка **Удалить** для физического удаления объекта из очереди;
- модальное окно **Настройки очереди** с пояснением правил.

### Настройки как модальные окна

Отдельный блок настроек вынесен туда, где он реально нужен:

- кампании — модалка настроек лимитов, попыток и рабочего окна;
- пульт кампании — та же модалка настроек конкретной кампании;
- очередь — модалка правил очереди и добавления задачи;
- номера — модалка добавления номера и правил линии;
- скрипты — модалка создания скрипта;
- стоп-лист — модалка добавления номера и правила стоп-листа.


## Время и часовые пояса

CRM хранит расписание звонков в базе как UTC, а в интерфейсе показывает и принимает время в часовом поясе `DEFAULT_TIMEZONE` из `.env`.

Пример:
- `DEFAULT_TIMEZONE=Europe/Moscow` — в формах нужно указывать московское время.
- Если вы физически в Барнауле, но CRM настроена на `Europe/Moscow`, то звонок на 12:00 по Барнаулу нужно поставить как 08:00 по Москве.
- Если удобнее работать по Барнаулу, укажите `DEFAULT_TIMEZONE=Asia/Barnaul` и перезапустите сервис.

Фронтенд и backend не дают выбрать время, которое уже прошло.


## Проверка статуса звонилки

Перед звонком CRM проверяет:

```bash
curl -X GET "$DIALER_BASE_URL/routing/icall/status"
```

Если статус свободный (`DIALER_FREE_STATUSES`), CRM запускает звонок.  
Если статус занят (`DIALER_BUSY_STATUSES`), задача откладывается на `DIALER_BUSY_RETRY_SECONDS`, по умолчанию на 60 секунд.

## Продакшен на CRM-сервере `/crm_call`

Актуальная схема развёртывания:

- CRM и звонилка находятся на разных серверах.
- CRM публикуется через nginx по пути `/crm_call/`.
- FastAPI в Docker слушает внутренний порт `8000`.
- На хосте CRM доступна только локально: `127.0.0.1:8750`.
- Nginx проксирует `https://csort-news.ru/crm_call/` на `http://127.0.0.1:8750/`.
- PostgreSQL и Redis внутри docker-compose не публикуются на хост, поэтому не конфликтуют с занятыми портами `5432/5433/6379`.

Основные настройки `.env`:

```env
APP_BASE_URL=https://csort-news.ru/crm_call
APP_ROOT_PATH=/crm_call
DIALER_BASE_URL=https://csort-superset.ru
DIALER_STATUS_PATH=/routing/icall/status
DIALER_START_CALL_PATH=/routing/icall/make_call
DIALER_FREE_STATUSES=idle,offline
DIALER_BUSY_STATUSES=busy
DIALER_BUSY_RETRY_SECONDS=60
DEFAULT_TIMEZONE=Asia/Barnaul
```

Nginx snippet лежит в:

```text
docs/NGINX_CRM_CALL_SNIPPET.conf
```

Инструкция по серверу:

```text
docs/CRM_SERVER_DEPLOYMENT.md
```

ТЗ для разработчика звонилки:

```text
docs/DIALER_TASK_FOR_DEV.md
```


## Запуск звонка с prompt

CRM отправляет в звонилку:

```json
{
  "phone": "79520099801",
  "prompt": "Промпт из скрипта кампании или цели задачи"
}
```

Настройки в `.env`:

```env
DIALER_BASE_URL=http://host.docker.internal:16387
DIALER_START_CALL_PATH=/start_call
DIALER_SEND_EXTENDED_PAYLOAD=false
DIALER_PROMPT_FIELD=prompt
```

Если сервис звонилки находится не на этом же сервере, вместо `host.docker.internal` укажи IP/домен сервера звонилки.


## Актуальная интеграция со звонилкой

Рабочий старт звонка:

```http
POST https://csort-superset.ru/routing/voice_bot/start_call
```

CRM отправляет:

```json
{
  "phone": "79130900490",
  "prompt": "Текст сценария звонка"
}
```

Ответ звонилки:

```json
{
  "status": "calling",
  "uuid": "79130900490"
}
```

Рекомендуемые настройки `.env`:

```env
DIALER_BASE_URL=https://csort-superset.ru
DIALER_START_CALL_PATH=/routing/voice_bot/start_call
DIALER_SEND_EXTENDED_PAYLOAD=false
DIALER_PROMPT_FIELD=prompt
DIALER_STATUS_BASE_URL=https://csort-superset.ru
DIALER_STATUS_PATH=/routing/icall/status
DIALER_FREE_STATUSES=offline
DIALER_BUSY_STATUSES=idle,busy
```


## Быстрая очередь

"Быстрая очередь" — это простой список одиночных номеров. После успешной отправки команды в звонилку задача удаляется из очереди CRM.

Если статус звонилки случайно настроен на `/routing/voice_bot/status` и этот путь отдаёт 404, CRM автоматически пробует fallback `/routing/icall/status`.

Рекомендуемые настройки `.env`:

```env
DIALER_START_CALL_PATH=/routing/voice_bot/start_call
DIALER_STATUS_PATH=/routing/icall/status
DIALER_STATUS_FALLBACK_PATH=/routing/icall/status
DELETE_QUICK_QUEUE_TASK_AFTER_DISPATCH=true
```



## Временное отключение проверки статуса звонилки

Сейчас проверка статуса перед звонком отключена:

```env
DIALER_CHECK_STATUS_BEFORE_CALL=false
```

CRM не делает `GET /status`, а сразу отправляет звонок на `DIALER_START_CALL_PATH`.
Если позже появится рабочий endpoint статуса, поставьте:

```env
DIALER_CHECK_STATUS_BEFORE_CALL=true
```


## Быстрая очередь и повторы

Быстрая очередь использует те же retry-настройки, что и обычные кампании.
После отправки звонка задача не удаляется и не закрывается: она ждёт результат от звонилки.
Если пришёл `no_answer`, `busy`, `failed`, `voicemail`, `short_call` или `rejected`, CRM планирует повтор по правилам очереди.

## Внешний справочник компаний declarers

CRM может показывать компании из внешней PostgreSQL таблицы `public.declarers` на вкладке **Компании** и использовать их при добавлении звонка в очередь.

Заполните в `.env`:

```env
DECLARERS_DB_ENABLED=true
DECLARERS_DB_HOST=v2210764.hosted-by-vdsina.ru
DECLARERS_DB_PORT=5432
DECLARERS_DB_NAME=<имя_базы>
DECLARERS_DB_USER=<пользователь>
DECLARERS_DB_PASSWORD=<пароль>
DECLARERS_TABLE_NAME=declarers
```

Подробно: `docs/DECLARERS_COMPANIES_SOURCE.md`.
