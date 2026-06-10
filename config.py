from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "Voice CRM"
    APP_ENV: str = "local"
    APP_DEBUG: bool = True
    APP_BASE_URL: str = "https://csort-news.ru/crm_call"
    APP_ROOT_PATH: str = "/crm_call"

    AUTH_ENABLED: bool = True
    AUTH_LOGIN: str = "admin"
    AUTH_PASSWORD: str = "change-me"
    AUTH_SESSION_SECRET: str = "change-this-secret"
    AUTH_SESSION_COOKIE: str = "voice_crm_session"
    AUTH_SESSION_MAX_AGE_SECONDS: int = 86400
    AUTH_COOKIE_SECURE: bool = False

    DATABASE_URL: str = "sqlite:///./voicecrm.db"
    REDIS_URL: str = "redis://localhost:6379/0"

    DIALER_BASE_URL: str = "https://csort-superset.ru"
    DIALER_START_CALL_PATH: str = "/routing/voice_bot/start_call"
    DIALER_STATUS_BASE_URL: str = "https://csort-superset.ru"
    DIALER_CANCEL_CALL_PATH: str = "/api/calls/{call_id}/cancel"
    DIALER_STATUS_PATH: str = "/routing/icall/status"
    DIALER_STATUS_FALLBACK_PATH: str = "/routing/icall/status"
    DIALER_API_KEY: str = ""
    DIALER_TIMEOUT_SECONDS: int = 20
    DIALER_FREE_STATUSES: str = "offline"
    DIALER_BUSY_STATUSES: str = "idle,busy"
    DIALER_BUSY_RETRY_SECONDS: int = 60
    DIALER_CHECK_STATUS_BEFORE_CALL: bool = False
    DIALER_SEND_EXTENDED_PAYLOAD: bool = False
    DIALER_PROMPT_FIELD: str = "prompt"
    DIALER_SEND_PROMPT_TEXT: bool = False
    DIALER_PROMPT_ID_FIELD: str = "prompt_id"
    DIALER_PROMPT_URL_FIELD: str = "prompt_url"
    DIALER_DEFAULT_PROMPT: str = "Вежливо поздоровайся, представь компанию, предложи оборудование и выясни интерес к покупке, бюджет, сроки и лицо, принимающее решение."

    DELETE_QUICK_QUEUE_TASK_AFTER_DISPATCH: bool = False

    DEFAULT_TIMEZONE: str = "Asia/Barnaul"
    DEFAULT_CALL_WINDOW_START: str = "09:00"
    DEFAULT_CALL_WINDOW_END: str = "18:00"
    DEFAULT_MAX_ATTEMPTS: int = 5
    DEFAULT_CALLS_PER_HOUR: int = 60
    DEFAULT_MAX_CONCURRENT_CALLS: int = 3
    WEBHOOK_SECRET: str = "change-me-too"

    STORE_RECORDINGS_LOCALLY: bool = False
    RECORDINGS_DIR: str = "storage/recordings"

    # Внешняя БД с компаниями/декларантами, таблица public.declarers
    DECLARERS_DB_ENABLED: bool = False
    DECLARERS_DATABASE_URL: str = ""
    DECLARERS_DB_HOST: str = "v2210764.hosted-by-vdsina.ru"
    DECLARERS_DB_PORT: int = 5432
    DECLARERS_DB_NAME: str = ""
    DECLARERS_DB_USER: str = ""
    DECLARERS_DB_PASSWORD: str = ""
    DECLARERS_TABLE_NAME: str = "declarers"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
