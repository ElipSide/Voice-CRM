from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.openapi.docs import get_swagger_ui_html, get_redoc_html
from sqlalchemy import inspect, text
from starlette.types import ASGIApp, Scope, Receive, Send
from config import settings
from services.auth_service import AuthMiddleware
from db.models import Base
from db.session import engine
from routers import admin, campaigns, leads, call_tasks, call_attempts, call_results, dialer, stop_list, scripts, dashboard, pages, numbers, retry_settings, declarers, prompts


class RootPathPrefixMiddleware:
    """Allow the app to work both behind nginx /crm_call/ and directly on :8750.

    Normal nginx config strips /crm_call before proxying:
      /crm_call/static/app.css -> upstream /static/app.css

    If a request reaches uvicorn with the prefix still attached, this middleware
    strips it before FastAPI routing, so static/assets/API still work.
    """

    def __init__(self, app: ASGIApp, root_path: str):
        self.app = app
        self.root_path = (root_path or "").rstrip("/")

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if self.root_path and scope.get("type") == "http":
            path = scope.get("path") or ""

            # Always strip the public prefix before FastAPI routing.
            # Do not set scope["root_path"] here: mounted StaticFiles can return
            # 404 when path is already stripped but root_path still contains /crm_call.
            #   /crm_call/static/css/app.css -> /static/css/app.css
            if path == self.root_path:
                scope = dict(scope)
                scope["path"] = "/"
            elif path.startswith(self.root_path + "/"):
                scope = dict(scope)
                scope["path"] = path[len(self.root_path):] or "/"
        await self.app(scope, receive, send)

OPENAPI_TAGS = [
    {
        "name": "pages",
        "description": "HTML-страницы CRM: дашборд, очередь, компании, лиды, звонки, скрипты и настройки.",
    },
    {
        "name": "call_tasks",
        "description": "Очередь звонков: добавление задач, ручной запуск, перенос, отмена и удаление.",
    },
    {
        "name": "dialer",
        "description": "Интеграция со звонилкой: webhook результатов, получение промптов по ID, приём транскриптов и статусов.",
    },
    {
        "name": "declarers",
        "description": "Поиск и выбор компаний из внешней PostgreSQL-таблицы public.declarers.",
    },
    {
        "name": "campaigns",
        "description": "Кампании обзвона: создание, запуск, пауза, продолжение, остановка и настройки лимитов.",
    },
    {
        "name": "leads",
        "description": "Лиды и карточки контрагентов: данные клиента, статус, интерес, регион, история звонков.",
    },
    {
        "name": "call_attempts",
        "description": "Попытки звонков: статусы, длительность, запись, транскрипт, chat и технические данные.",
    },
    {
        "name": "call_results",
        "description": "Итоги квалификации: интерес, бюджет, сроки, ЛПР, summary и структурированные результаты.",
    },
    {
        "name": "scripts",
        "description": "Скрипты и промпты звонков. CRM может отдавать промпт звонилке по prompt_id.",
    },
    {
        "name": "prompts",
        "description": "Промпты, использованные в запросах: снапшоты текста промптов по задачам и попыткам, уникальные тексты и статистика использования.",
    },
    {
        "name": "stop_list",
        "description": "Стоп-лист номеров, по которым нельзя запускать звонки.",
    },
    {
        "name": "retry_settings",
        "description": "Правила повторных звонков для статусов no_answer, busy, failed, voicemail, rejected и short_call.",
    },
    {
        "name": "numbers",
        "description": "Управление номерами/линиями звонилки и лимитами.",
    },
    {
        "name": "dashboard",
        "description": "Агрегированная статистика для дашборда.",
    },
    {
        "name": "admin",
        "description": "Служебные административные endpoint-ы.",
    },
]

app = FastAPI(
    title="Voice CRM API",
    version="1.0.0",
    debug=settings.APP_DEBUG,
    docs_url=None,
    redoc_url=None,
    description="""
## Voice CRM

API для управления CRM обзвонами, очередью звонков, компаниями из `declarers`, промптами и результатами разговоров.

### Основной сценарий

1. CRM создаёт задачу звонка в очереди.
2. Worker отправляет команду в сервис звонилки.
3. Звонилка получает промпт по `prompt_id` или `prompt_url`.
4. После завершения звонка звонилка отправляет финальный результат в CRM.
5. CRM сохраняет статус, длительность, диалог `chat`, текстовую расшифровку и планирует повтор при необходимости.

### Публичные endpoint-ы для звонилки

Эти endpoint-ы доступны без браузерной авторизации, чтобы внешний сервис звонилки мог взаимодействовать с CRM:

- `GET /api/dialer/prompts/{prompt_id}` — получить промпт по ID.
- `POST /api/dialer/conversation-result` — передать финальный результат звонка.
- `POST /api/dialer/result` — alias для финального результата.

### Авторизация

HTML-страницы и пользовательские API защищены cookie-сессией после входа через `/login`.

### Формат времени

`scheduled_at` в пользовательских запросах передаётся в локальном времени CRM, например `2026-05-13T15:30`.
Часовой пояс задаётся настройкой `DEFAULT_TIMEZONE`.
""",
    openapi_tags=OPENAPI_TAGS,
)

app.add_middleware(RootPathPrefixMiddleware, root_path=settings.APP_ROOT_PATH)
app.add_middleware(AuthMiddleware)


STATIC_DIR = Path(__file__).resolve().parent / "Front" / "static"

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# Fallback for cases where nginx passes the /crm_call prefix to uvicorn.
# This makes both URLs valid:
#   /static/css/app.css
#   /crm_call/static/css/app.css
if settings.APP_ROOT_PATH and settings.APP_ROOT_PATH.rstrip("/"):
    app.mount(f"{settings.APP_ROOT_PATH.rstrip('/')}/static", StaticFiles(directory=str(STATIC_DIR)), name="static_prefixed")


def public_openapi_url() -> str:
    base = (settings.APP_ROOT_PATH or "").rstrip("/")
    return f"{base}/openapi.json" if base else "/openapi.json"


@app.get("/docs", include_in_schema=False)
def custom_swagger_ui_html():
    return get_swagger_ui_html(
        openapi_url=public_openapi_url(),
        title=f"{settings.APP_NAME} — API Docs",
        swagger_favicon_url="",
    )


@app.get("/redoc", include_in_schema=False)
def custom_redoc_html():
    return get_redoc_html(
        openapi_url=public_openapi_url(),
        title=f"{settings.APP_NAME} — ReDoc",
    )


app.include_router(pages.router)
app.include_router(admin.router, prefix="/api", tags=["admin"])
app.include_router(campaigns.router, prefix="/api/campaigns", tags=["campaigns"])
app.include_router(leads.router, prefix="/api/leads", tags=["leads"])
app.include_router(call_tasks.router, prefix="/api/call-tasks", tags=["call_tasks"])
app.include_router(call_attempts.router, prefix="/api/call-attempts", tags=["call_attempts"])
app.include_router(call_results.router, prefix="/api/call-results", tags=["call_results"])
app.include_router(dialer.router, prefix="/api/dialer", tags=["dialer"])
app.include_router(stop_list.router, prefix="/api/stop-list", tags=["stop_list"])
app.include_router(scripts.router, prefix="/api/scripts", tags=["scripts"])
app.include_router(prompts.router, prefix="/api/prompts", tags=["prompts"])
app.include_router(dashboard.router, prefix="/api/dashboard", tags=["dashboard"] )
app.include_router(numbers.router, prefix="/api/numbers", tags=["numbers"])
app.include_router(retry_settings.router, prefix="/api/retry-settings", tags=["retry_settings"])
app.include_router(declarers.router, prefix="/api/declarers", tags=["declarers"])


def ensure_schema():
    """Lightweight idempotent migrations for create_all-managed schema.

    create_all() does not add new columns to existing tables, so add them by
    hand here. Works for both SQLite and PostgreSQL.
    """
    inspector = inspect(engine)
    if "call_tasks" not in inspector.get_table_names():
        return
    columns = {col["name"] for col in inspector.get_columns("call_tasks")}
    if "info" not in columns:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE call_tasks ADD COLUMN info TEXT"))


@app.on_event("startup")
def on_startup():
    # Для MVP удобно. Для продакшена заменить на Alembic migrations.
    Base.metadata.create_all(bind=engine)
    ensure_schema()
