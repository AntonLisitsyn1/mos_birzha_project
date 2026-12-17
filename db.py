import sqlite3
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).parent
DATABASE = ROOT / "exchange.db"


@contextmanager
def database():
    """Обращение к базе данных"""
    db = sqlite3.connect(DATABASE)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    try:
        with db:
            yield db
    finally:
        db.close()


def init_db():
    """Создание таблиц базы данных"""
    with database() as db:
        db.executescript((ROOT / "schema.sql").read_text(encoding="utf-8"))
