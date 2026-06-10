# Совместимость со старой структурой проекта.
# Основное подключение находится в db/session.py.

from db.session import engine, SessionLocal, get_db, new_session
from db.models import Base
