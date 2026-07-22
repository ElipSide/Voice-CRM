from sqlalchemy import inspect, text

from db.session import engine
from db.models import Base


MIGRATION_COLUMNS = {
    "campaigns": [
        ("archived_at", "TIMESTAMP"),
    ],
    "call_tasks": [
        ("script_id", "INTEGER"),
        ("info", "TEXT"),
        ("info_vars", "JSON"),
        ("prompt_snapshot_text", "TEXT"),
        ("prompt_requested_at", "TIMESTAMP"),
    ],
    "call_attempts": [
        ("chat_json", "JSON"),
        ("time_call_raw", "VARCHAR(100)"),
        ("prompt_snapshot_text", "TEXT"),
    ],
    "leads": [
        ("total_calls_count", "INTEGER DEFAULT 0"),
        ("answered_calls_count", "INTEGER DEFAULT 0"),
        ("no_answer_calls_count", "INTEGER DEFAULT 0"),
        ("busy_calls_count", "INTEGER DEFAULT 0"),
        ("failed_calls_count", "INTEGER DEFAULT 0"),
        ("voicemail_calls_count", "INTEGER DEFAULT 0"),
        ("rejected_calls_count", "INTEGER DEFAULT 0"),
        ("short_calls_count", "INTEGER DEFAULT 0"),
        ("total_call_duration_sec", "INTEGER DEFAULT 0"),
        ("last_call_status", "VARCHAR(50)"),
        ("last_call_duration_sec", "INTEGER"),
        ("last_result_at", "TIMESTAMP"),
        ("last_dialog_text", "TEXT"),
        ("last_dialog_chat_json", "JSON"),
        ("last_call_summary", "TEXT"),
        ("call_stats_json", "JSON"),
    ],
}


def add_missing_columns() -> None:
    """Small safe auto-migration for existing installations.

    Base.metadata.create_all() does not alter existing tables, so we add new
    columns manually. This keeps upgrades simple until Alembic is introduced.
    """
    with engine.begin() as conn:
        inspector = inspect(conn)
        existing_tables = set(inspector.get_table_names())
        for table_name, columns in MIGRATION_COLUMNS.items():
            if table_name not in existing_tables:
                continue
            existing_columns = {column["name"] for column in inspector.get_columns(table_name)}
            for column_name, column_type in columns:
                if column_name not in existing_columns:
                    conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_type}"))
                    print(f"Added column {table_name}.{column_name}")


def relax_history_task_links() -> None:
    """Allow call history to survive queue task deletion.

    Existing PostgreSQL installations may have call_attempts.task_id and
    call_results.task_id as NOT NULL. We relax them because attempts/results are
    now attached to leads and should not be deleted with queue tasks.
    """
    with engine.begin() as conn:
        if conn.dialect.name != "postgresql":
            return
        inspector = inspect(conn)
        existing_tables = set(inspector.get_table_names())

        if "call_attempts" in existing_tables:
            conn.execute(text("ALTER TABLE call_attempts ALTER COLUMN task_id DROP NOT NULL"))

        if "call_results" in existing_tables:
            conn.execute(text("ALTER TABLE call_results ALTER COLUMN task_id DROP NOT NULL"))


def init_db() -> None:
    Base.metadata.create_all(bind=engine)
    add_missing_columns()
    relax_history_task_links()
    print("Database initialized")


if __name__ == "__main__":
    init_db()
